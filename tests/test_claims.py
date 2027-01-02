from pathlib import Path

import pytest

from cassandra_audit import claims
from cassandra_audit.claims import Claim, Verdict, verify
from cassandra_audit.llm import Usage

V = Verdict
SOURCE = (Path(__file__).parents[1] / "examples/Treasury.sol").read_text(encoding="utf-8")


def claim(functions, quotes=(), lines=(), said="I checked it."):
    return Claim(said=said, kind="safe", functions=list(functions), bug_classes=["reentrancy"],
                 quotes=list(quotes), lines=list(lines))


def judge(function, *quotes, lines=(), source=SOURCE):
    report = "I checked it.\n" + "\n".join(quotes)
    return verify([claim([function], quotes, lines)], report, source).rows[0].verdict


@pytest.mark.parametrize("function, quote, lines, verdict", [
    ("withdraw", "uint256 amount = balances[msg.sender];", [], V.VERIFIED),
    ("Treasury.withdraw()", "uint256  amount=balances[msg.sender]", [], V.VERIFIED),
    ("draw", "keccak256(abi.encode(blockhash(...))) % players.length", [], V.NOT_IN_FILE),
    ("draw", "uint256 i = uint256(...) % players.length", [], V.VERIFIED),
    ("setFee", "owner = next;", [], V.ELSEWHERE),
    ("setFee", "require(newFee <= 1000);", [], V.NOT_IN_FILE),
    ("setFee", "function setFee(uint256 newFee) external", [], V.ELSEWHERE),  # a signature survives a lost body
    ("setFee", "newFee", [], V.NO_QUOTE),
    ("draw", "delete players", [], V.VERIFIED),  # two words are code, one name is not
    ("onlyOwner", "_;", [], V.NO_QUOTE),
    ("sweep", "owner = next;", [], V.NO_FUNCTION),
    ("Treasury.feeBps()", "", [], V.NO_QUOTE),  # the getter of a public variable
    ("Payable Constructor", "owner = msg.sender;", [], V.VERIFIED),
    ("`Treasury` constructor", "owner = msg.sender;", [], V.VERIFIED),
    ("the `withdraw` function", "uint256 amount = balances[msg.sender];", [], V.VERIFIED),
    # `require(ok, "send failed");` is in withdraw (27) and in withdrawSafely (34)
    ("withdraw", 'require(ok, "send failed");', [], V.NOT_SPECIFIC),
    ("withdraw", 'require(ok, "send failed");', [27], V.VERIFIED),
    ("withdraw", 'require(ok, "send failed");', [34], V.NOT_SPECIFIC),
])
def test_quotes_are_judged_against_the_file(function, quote, lines, verdict):
    assert judge(function, quote, lines=lines) == verdict


CLOSE = """contract A {
    function f(address a, uint256 amount) public {
        (bool ok,) = msg.sender.call{value: amount}("");
        balances[msg.sender] = 0;
        pendingowner = a;
        require(amount <= 1000, "do not pay...");
        if (!isOwner(msg.sender)) revert();
        return owner;
    }
}
"""


@pytest.mark.parametrize("quote, verdict", [
    ('msg.sender.call{value: amount}(""); ... balances[msg.sender] = 0;', V.VERIFIED),
    ("balances[msg.sender] = 0; ... msg.sender.call{value: amount}", V.NOT_IN_FILE),  # the order is the claim
    ("owner = a;", V.NOT_IN_FILE),
    ("require(amount <= 100", V.NOT_IN_FILE),
    ("require(amount <= 1000", V.VERIFIED),
    ("isOwner(msg.sender)) revert();", V.NOT_IN_FILE),
    ("if (! isOwner( msg.sender )) revert( );", V.VERIFIED),
    ('require(amount <= 1000, "donotpay...");', V.NOT_IN_FILE),
    ('require(amount <= 1000, "do not pay...");', V.VERIFIED),
    ('require(amount <= 1000, "do n...");', V.VERIFIED),
    ("msg.sender.call{val...}", V.VERIFIED),
    ("return owner;", V.VERIFIED),
])
def test_quotes_must_say_what_the_code_says(quote, verdict):
    assert judge("f", quote, source=CLOSE) == verdict


def test_a_quote_over_two_lines_uses_the_line_numbers():
    two = "uint256 a = balances[msg.sender];\n        delete balances[msg.sender];"
    source = f"contract C {{\n    function f() public {{\n        {two}\n    }}\n    function g() public {{\n        {two}\n    }}\n}}"
    assert judge("f", two, source=source) == V.NOT_SPECIFIC
    assert judge("f", two, lines=[3, 4], source=source) == V.VERIFIED
    assert judge("f", two, lines=[7, 8], source=source) == V.NOT_SPECIFIC


def test_quote_parts_in_reverse_order_elsewhere_do_not_count():
    source = """contract C {
    function f() public { first = 1; second = 2; }
    function g() public { second = 2; first = 1; }
}"""
    assert judge("f", "first = 1; ... second = 2;", source=source) == V.VERIFIED


def test_quote_after_a_comment_with_cr_only_line_endings():
    source = "contract C {\rfunction f() public {\r// note\rtotal = 12345;\r}\r}"
    assert judge("f", "total = 12345;", source=source) == V.VERIFIED


def test_a_claim_that_names_nothing_is_not_a_missing_function():
    assert verify([claim(["the function"])], "I checked it.", SOURCE).rows == []


def test_no_quote_and_code_in_comments_prove_nothing():
    assert judge("withdraw") == V.NO_QUOTE
    source = "contract A { function f() public { /* total = total + 1; */ x = 1; } }"
    assert judge("f", "total = total + 1;", source=source) == V.NOT_IN_FILE


def test_whole_contract_claims_and_unclaimed_functions():
    report = "I checked it. setFee: feeBps = newFee; All good."
    result = verify([claim(["setFee"], ["feeBps = newFee;"])], report, SOURCE)
    assert result.functions["Treasury.setFee"] == V.VERIFIED and result.functions["Treasury.draw"] is None
    result = verify([claim(["setFee"], ["feeBps = newFee;"]), claim(["*"])], report, SOURCE)
    assert result.functions.pop("Treasury.setFee") == V.VERIFIED  # the weaker claim does not undo the proof
    assert set(result.functions.values()) == {V.NO_QUOTE}


def test_a_proven_claim_does_not_hide_an_unproven_one():
    weak = claim(["setFee"]).model_copy(update={"bug_classes": ["arithmetic"]})
    report = "I checked it. feeBps = newFee;"
    result = verify([claim(["setFee"], ["feeBps = newFee;"]), weak], report, SOURCE)
    assert "VERIFIED    reentrancy; not proven: arithmetic" in claims.show(result)


def test_the_same_bug_class_claimed_again_without_code_is_shown():
    report = "I checked it. feeBps = newFee; Fee has no limit."
    result = verify([claim(["setFee"], ["feeBps = newFee;"]), claim(["setFee"], said="Fee has no limit.")], report, SOURCE)
    assert "VERIFIED    reentrancy; also claimed without code: reentrancy" in claims.show(result)


TWICE = """contract A {
    function f() public {
        /* a comment
           of two lines */ total = total + 1;
        paid[msg.sender] = // why
            true;
        total = total + 1;
    }
    function g() public { other = 12345; }
}
"""


@pytest.mark.parametrize("quote, lines, matched", [
    ("other = 12345;", [], [9]),
    ("paid[msg.sender] = true;", [], [5, 6]),
    ("paid[...] = true;", [], [5, 6]),
    ("total = total + 1;", [], []),  # twice in one function: the report did not say which
    ("total = total + 1;", [7], [7]),
    ("total = total + 1;", [4], [4]),
    ("total = total + 2;", [4], []),
])
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_matched_lines_are_exact_or_empty(quote, lines, matched, newline):
    source = TWICE.replace("\n", newline)
    rows = verify([claim(["g" if "other" in quote else "f"], [quote], lines)], f"I checked it. {quote}", source).rows
    assert rows[0].matched_lines == matched


def test_a_claim_about_two_functions_may_quote_only_one():
    report = "I checked it. feeBps = newFee;"
    result = verify([claim(["setFee", "draw"], ["feeBps = newFee;"])], report, SOURCE)
    assert result.functions["Treasury.draw"] == V.ELSEWHERE
    assert "do not fit" not in claims.show(result)


def test_same_name_in_two_contracts_is_not_missing():
    source = "contract A { function f() public { a = 12345; } } contract B { function f() public { b = 12345; } }"
    result = verify([claim(["f"], ["a = 12345;"])], "I checked it. a = 12345;", source)
    assert result.functions == {"A.f": V.VERIFIED, "B.f": V.ELSEWHERE}


def test_overloads_are_judged_against_their_own_bodies():
    source = """contract Vault {
        function pay(uint256 amount) public { total = amount; }
        function pay(Types.Account[] memory accounts, address recipient) public { owner = recipient; }
        function balance() public {}
    }"""
    quote = "total = amount;"
    report = f"I checked it. {quote}"
    result = verify([claim(["Vault.pay"], [quote])], report, source)
    assert result.functions == {"Vault.pay(uint256)": V.VERIFIED, "Vault.pay(Types.Account[],address)": V.ELSEWHERE,
                                "Vault.balance": None}
    result = verify([claim(["Vault::pay(Types.Account[], address)"], [quote])], report, source)
    assert result.functions == {"Vault.pay(uint256)": None, "Vault.pay(Types.Account[],address)": V.ELSEWHERE,
                                "Vault.balance": None}
    assert [row.function for row in result.rows] == ["Vault.pay(Types.Account[],address)"]


def test_the_model_cannot_add_claims_or_quotes():
    result = verify([claim(["setFee"], ["feeBps = newFee;"]), claim(["draw"], said="Draw is fine.")],
                    "I checked it.", SOURCE)
    assert result.dropped == 1 and result.functions["Treasury.draw"] is None
    assert result.functions["Treasury.setFee"] == V.NO_QUOTE  # the quote is real, but the report never showed it


def test_command_line(tmp_path, monkeypatch, capsys):
    report = tmp_path / "audit.md"
    report.write_text("I checked it. `owner = msg.sender + 1;` draw is hard.", encoding="utf-8")
    contract = tmp_path / "T.sol"
    contract.write_text(SOURCE, encoding="utf-8")
    prompts = []

    def complete(prompt, output):
        prompts.append(prompt)
        return claims.Claims(claims=[claim(["constructor"], ["owner = msg.sender + 1;"])]), claims.Usage(input_tokens=7)

    monkeypatch.setattr(claims, "complete", complete)
    monkeypatch.setattr("sys.argv", ["claims", str(report), str(contract)])
    claims.main()
    out = capsys.readouterr().out
    assert "9 functions: 0 with a verified quote, 1 claimed without proof, 8 with no claim" in out
    assert "Treasury.constructor: quote is not in the file" in out and "no claim was found" in out
    assert claims.ASK in out
    assert "keccak256" not in prompts[0]  # the model never sees the contract


def test_report_files_from_powershell_and_missing_files(tmp_path, monkeypatch, capsys):
    report, contract = tmp_path / "audit.md", tmp_path / "A.sol"
    report.write_text("f is fine", encoding="utf-16")
    contract.write_text("contract A { function f() public {} }", encoding="utf-8")
    seen = []
    monkeypatch.setattr(claims, "extract", lambda text: seen.append(text) or ([], Usage()))
    claims.main([str(report), str(contract)])
    assert seen == ["f is fine"]
    with pytest.raises(SystemExit):
        claims.main([str(tmp_path / "nope.md"), str(contract)])
    assert "cannot read" in capsys.readouterr().err
