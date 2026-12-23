import json

from cassandra_audit.evals.benchmark import Case, Gold
from cassandra_audit.schema import BugClass
from finetune.build_data import build_data, normalized


def make_case(folder, name, source, *gold):
    path = folder / f"{name}.sol"
    path.write_text(source, encoding="utf-8", newline="\n")
    return Case(id=name, path=path, gold=list(gold))


def read_split(folder, split):
    return [json.loads(line)["messages"] for line in
            (folder / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()]


def test_split_excludes_holdout_and_renamed_repeats(tmp_path):
    holdout = make_case(tmp_path, "holdout", "contract A { uint value; function f() public { value = 1; } }")
    clone = make_case(tmp_path, "clone", "contract B { uint count; function g() public { count = 0xAB; } }")
    unique = make_case(tmp_path, "unique", "contract C { function x() external returns (uint) { return 1; } }")
    repeated = make_case(tmp_path, "repeat", "contract D { function y() external returns (uint) { return 2e3; } }")
    output = tmp_path / "output"

    build_data([holdout, clone, unique, repeated], [holdout], output)

    train, = read_split(output, "train")
    evaluation, = read_split(output, "eval")
    assert "function x()" in train[1]["content"]
    assert "function f()" in evaluation[1]["content"]
    assert normalized(train[1]["content"].split("\nFunction:\n")[1]) != normalized(
        evaluation[1]["content"].split("\nFunction:\n")[1]
    )
    assert normalized("function f() public { value = 1; }") == normalized(
        "function g() public { /* comment */ count = 0xAB; }"
    )


def test_only_clean_contracts_supply_none(tmp_path):
    buggy = make_case(tmp_path, "buggy", """contract A {
    uint public count;
    event Changed(uint value);
    function update(uint value) public {
        count += value;
    }
    function unlabelled() external { count = 0; }
}
contract Other { address unrelated; }
""", Gold(bug_class=BugClass.ARITHMETIC, lines=[5]),
        Gold(bug_class=BugClass.ACCESS_CONTROL, lines=[4]))
    clean = make_case(tmp_path, "clean", "contract B { function get() public returns (uint) { return 7; } }")
    output = tmp_path / "output"

    build_data([buggy, clean], [], output)

    labelled, control = read_split(output, "train")
    assert labelled[-1]["content"] == "access_control, arithmetic"
    assert "uint public count;" in labelled[1]["content"]
    assert "function update(uint value)" in labelled[1]["content"]
    assert all(word not in labelled[1]["content"] for word in ("Changed", "unrelated", "unlabelled"))
    assert control[-1]["content"] == "none"
