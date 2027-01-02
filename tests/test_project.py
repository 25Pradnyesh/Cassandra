import codecs
import os
import sys

import pytest

from cassandra_audit import project
from cassandra_audit.agents import graph
from cassandra_audit.mcp_server import tools


def write(root, files):
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")


def names(found):
    return [p.relative_to(found.root).as_posix() for p in found.files]


def link_folder(link, target):
    link.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(target, link, target_is_directory=True)


FOUNDRY = {
    "foundry.toml": '[profile.default]\nremappings = ["@oz/=lib/oz/contracts/"]\n',
    "src/A.sol": 'pragma solidity ^0.8.0;\nimport "./B.sol";\nimport "@oz/Own.sol";\nimport "mate/T.sol";\n'
                 'contract A is B, Own, T { function f() public onlyOwner { x = 1; } }\n',
    "src/B.sol": 'pragma solidity ^0.8.0;\nimport "../src/A.sol";\nimport "@oz/Own.sol";\ncontract B { uint x; }\n',
    "lib/oz/contracts/Own.sol": 'pragma solidity ^0.8.0;\nimport "inner/I.sol";\n'
                                "contract Own is I { /* secret note */ modifier onlyOwner() { require(tx.origin == address(1)); _; } }\n",
    "lib/oz/lib/inner/src/I.sol": "pragma solidity ^0.8.0;\ncontract I {}\n",
    "lib/mate/src/T.sol": "pragma solidity ^0.8.0;\ncontract T {}\n",
}


def test_audit_targets_skip_links(tmp_path):
    source = "contract C { function f() public {} }"
    write(tmp_path, {"project/src/A.sol": source, "outside/B.sol": source})
    folder = tmp_path / "project"
    link_folder(folder / "external", tmp_path / "outside")
    link_folder(folder / "src" / "cycle", folder)

    files, skipped = project.audit_files(folder)
    assert files == [folder / "src/A.sol"]
    assert skipped == {"links": 2}


@pytest.mark.parametrize("data_prefix, encoding, loaded_prefix", [
    (codecs.BOM_UTF16_LE, "utf-16-le", b""),
    (codecs.BOM_UTF16_BE, "utf-16-be", b""),
    (codecs.BOM_UTF8, "utf-8", b""),
    (b"", "utf-8", b""),
    (b"// \xff\n", "utf-8", b"// \xff\n"),
])
def test_contract_source_encoding(tmp_path, data_prefix, encoding, loaded_prefix):
    path = tmp_path / "C.sol"
    source = "contract C { function f() public {} }"
    path.write_bytes(data_prefix + source.encode(encoding))

    assert project.audit_files(tmp_path) == ([path], {})
    assert project.load(path).files[path.resolve()] == loaded_prefix + source.encode("utf-8")


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on Windows")
def test_a_pipe_named_like_a_contract_is_not_read(tmp_path):
    os.mkfifo(tmp_path / "A.sol")
    assert project.audit_files(tmp_path) == ([], {"special files": 1})


def test_a_foundry_project_is_followed_and_compiles(tmp_path):
    write(tmp_path, FOUNDRY)
    found = project.load(tmp_path / "src/A.sol")
    assert found.root == tmp_path.resolve() and not found.missing
    assert names(found) == ["src/A.sol", "src/B.sol", "lib/oz/contracts/Own.sol", "lib/mate/src/T.sol",
                            "lib/oz/lib/inner/src/I.sol"]
    result = tools.slither("src/A.sol", workspace=tmp_path)
    assert result["ok"], result
    # The library's own tx.origin problem is not reported as if it were in the contract.
    assert not any(f["check"] == "tx-origin" for f in result["findings"])


def test_slither_compiles_relative_imports_with_spaces(tmp_path):
    if tools._compiler(["0.8.28"], tmp_path) is None:
        pytest.skip("needs solc 0.8.28")
    write(tmp_path, {
        "my contracts/A.sol": 'pragma solidity 0.8.28;\nimport "./Base Contract.sol";\n'
                              'contract A is Base { function f() public view { require(tx.origin == address(1)); } }',
        "my contracts/Base Contract.sol": "pragma solidity 0.8.28; contract Base {}",
    })
    result = tools.slither("my contracts/A.sol", workspace=tmp_path)
    assert result["ok"] and any(f["check"] == "tx-origin" for f in result["findings"]), result


def test_slither_compiles_remappings_with_spaces(tmp_path):
    if tools._compiler(["0.8.28"], tmp_path) is None:
        pytest.skip("needs solc 0.8.28")
    write(tmp_path, {
        "remappings.txt": "@x y/=my libs/x y/\n",
        "my libs/x y/X.sol": "pragma solidity 0.8.28; contract X {}",
        "A.sol": 'pragma solidity 0.8.28;\nimport "@x y/X.sol";\n'
                 'contract A is X { function f() public view { require(tx.origin == address(1)); } }',
    })
    result = tools.slither("A.sol", workspace=tmp_path)
    assert result["ok"] and any(f["check"] == "tx-origin" for f in result["findings"]), result


def test_a_remapping_without_a_final_slash_is_read_as_foundry_does(tmp_path):
    write(tmp_path, {"remappings.txt": "@x/=code/x\n@/=\n", "code/x/X.sol": "contract X {}", "Y.sol": "contract Y {}",
                     "A.sol": 'import "@x/X.sol"; import "@/Y.sol"; contract A is X, Y {}'})
    assert not project.load(tmp_path / "A.sol").missing


def test_only_the_first_matching_remapping_is_used(tmp_path):
    write(tmp_path, {
        "remappings.txt": "@pkg/=short/\n@pkg/deep/=missing/\n",
        "short/deep/X.sol": "contract X {}",
        "lib/@pkg/deep/X.sol": "contract X {}",
        "lib/@other/Y.sol": "contract Y {}",
        "lib/local/remappings.txt": "@pkg/deep/=code/\n@other/=code/\n",
        "lib/local/code/X.sol": "contract X {}",
        "lib/local/code/Y.sol": "contract Y {}",
        "lib/local/A.sol": 'import "@pkg/deep/X.sol"; import "@other/Y.sol";',
    })
    found = project.load(tmp_path / "lib/local/A.sol", root=tmp_path)
    assert found.missing == ["@pkg/deep/X.sol"]
    assert names(found) == ["lib/local/A.sol", "lib/local/code/Y.sol"]


@pytest.mark.parametrize("filename, settings", [
    ("remappings.txt", "@x/=code/x/\r\n"),
    ("foundry.toml", '[profile.default]\r\nremappings = ["@x/=code/x/"]\r\n'),
])
@pytest.mark.parametrize("encoding, bom", [
    ("utf-8", b""),
    ("utf-8", codecs.BOM_UTF8),
    ("utf-16-le", codecs.BOM_UTF16_LE),
    ("utf-16-be", codecs.BOM_UTF16_BE),
])
def test_foundry_settings_encodings(tmp_path, filename, settings, encoding, bom):
    write(tmp_path, {"A.sol": 'import "@x/X.sol";', "code/x/X.sol": "contract X {}"})
    (tmp_path / filename).write_bytes(bom + settings.encode(encoding))
    found = project.load(tmp_path / "A.sol")
    assert found.remaps == ["@x/X.sol=code/x/X.sol"] and not found.missing


def test_deeply_nested_foundry_toml_is_ignored(tmp_path):
    depth = sys.getrecursionlimit()
    write(tmp_path, {"foundry.toml": "nested = " + "[" * depth + "0" + "]" * depth,
                     "remappings.txt": "@x/=code/x/\n",
                     "A.sol": 'import "@x/X.sol";', "code/x/X.sol": "contract X {}"})
    found = project.load(tmp_path / "A.sol")
    assert found.remaps == ["@x/X.sol=code/x/X.sol"] and not found.missing


def test_two_versions_of_one_library_stay_apart(tmp_path):
    head = "pragma solidity ^0.8.0;\n"
    write(tmp_path, {"foundry.toml": "", "src/A.sol": head + 'import "one/X.sol"; import "two/Y.sol"; contract A is X, Y {}',
                     "lib/one/src/X.sol": head + 'import "dep/D.sol"; contract X { uint a = old(); }',
                     "lib/one/lib/dep/src/D.sol": head + "function old() pure returns (uint) { return 1; }",
                     "lib/two/src/Y.sol": head + 'import {young} from "dep/D.sol"; contract Y { uint b = young(); }',
                     "lib/two/lib/dep/src/D.sol": head + "function young() pure returns (uint) { return 2; }"})
    found = project.load(tmp_path / "src/A.sol")
    assert len(found.files) == 5 and sum(":dep/D.sol=" in r for r in found.remaps) == 2
    result = tools.slither("src/A.sol", workspace=tmp_path)
    assert result["ok"], result


@pytest.fixture
def pnpm(tmp_path):
    pkg = "node_modules/.pnpm/@scope+pkg@1.0.0/node_modules"
    dep = "node_modules/.pnpm/@scope+dep@2.0.0/node_modules/@scope/dep"
    head = "pragma solidity ^0.8.0;\n"
    write(tmp_path, {
        "package.json": "{}",
        "src/A.sol": head + 'import "@scope/pkg/X.sol";\n'
                     'import {X as SameX} from "../node_modules/@scope/pkg/X.sol";\n'
                     'import {D as RootD} from "@scope/dep/D.sol";\n'
                     'import "./B.sol";\n'
                     'contract A is X, B, RootD { function same(X x) internal pure returns (SameX) { return x; } }',
        "src/B.sol": head + "contract B {}",
        f"{pkg}/@scope/pkg/X.sol": head + 'import "@scope/dep/D.sol"; contract X is D { uint x = version; }',
        f"{dep}/D.sol": head + "contract D { uint constant version = 2; }",
        "node_modules/@scope/dep/D.sol": head + "contract D {}",
    })
    link_folder(tmp_path / "node_modules/@scope/pkg", tmp_path / pkg / "@scope/pkg")
    link_folder(tmp_path / pkg / "@scope/dep", tmp_path / dep)
    return f"{pkg}/@scope/pkg/X.sol", f"{dep}/D.sol"


def test_pnpm_links_are_followed_once_with_their_siblings(tmp_path, pnpm):
    pkg, dep = pnpm
    top_dep = "node_modules/@scope/dep/D.sol"
    found = project.load(tmp_path / "src/A.sol")
    assert not found.missing
    assert names(found) == ["src/A.sol", pkg, top_dep, "src/B.sol", dep]
    assert found.remaps == [f"@scope/pkg/X.sol={pkg}", f"node_modules/@scope/pkg/X.sol={pkg}",
                            f"src/A.sol:@scope/dep/D.sol={top_dep}", f"{pkg}:@scope/dep/D.sol={dep}"]
    assert project.background(found)[1] == ["src/B.sol", pkg, top_dep, dep]


def test_pnpm_project_compiles_through_slither(tmp_path, pnpm):
    if tools._compiler(["^0.8.0"], tmp_path) is None:
        pytest.skip("needs solc 0.8.x")
    result = tools.slither("src/A.sol", workspace=tmp_path)
    assert result["ok"], result


@pytest.mark.parametrize("value", ["../../outside/Key.sol", "./notes.txt", "/etc/passwd.sol", "C:/x.sol", "https://a.example/x.sol",
                                   "gone/X.sol", "", "./linked/Key.sol", "./chain/Key.sol"])
def test_only_solidity_files_inside_the_project_are_read(tmp_path, value):
    root = tmp_path / "root"
    write(tmp_path, {"outside/Key.sol": "contract Key {}", "root/foundry.toml": "not [valid toml", "root/src/notes.txt": "private",
                     "root/src/A.sol": f'import "{value}"; contract A {{}}'})
    link_folder(root / "src/linked", tmp_path / "outside")
    link_folder(root / "src/chain", root / "src/linked")
    found = project.load(root / "src/A.sol")
    assert found.missing == [value] and names(found) == ["src/A.sol"]


def test_a_linked_settings_file_is_not_read(tmp_path):
    root = tmp_path / "root"
    write(tmp_path, {"outside.txt": "@x/=lib/\n", "root/foundry.toml": "", "root/lib/X.sol": "", "root/A.sol": 'import "@x/X.sol";'})
    try:
        (root / "remappings.txt").symlink_to(tmp_path / "outside.txt")
    except OSError:
        pytest.skip("this system does not allow links")
    assert project.load(root / "A.sol").missing == ["@x/X.sol"]


def test_background_puts_the_projects_own_files_first_and_names_what_did_not_fit(tmp_path):
    write(tmp_path, FOUNDRY)
    found = project.load(tmp_path / "src/A.sol")
    text, shown, left_out = project.background(found)
    assert shown[0] == "src/B.sol" and not left_out and "modifier onlyOwner" in text and "secret note" not in text
    text, shown, left_out = project.background(found, budget=100)
    assert shown[0] == "src/B.sol" and "lib/oz/contracts/Own.sol" in left_out


def test_background_shortens_unused_bodies_before_leaving_out_files(tmp_path):
    large = "emit Event(); " * 3000
    write(tmp_path, {
        "foundry.toml": "",
        "src/A.sol": 'import "../lib/L.sol"; import {B as Base} from "./B.sol"; '
                     "contract A is Base { function f() public { L.used(); } }",
        "src/B.sol": 'import "./Parent.sol"; contract B is Parent { function inherited() public { uint x = 1; } }',
        "src/Parent.sol": "contract Parent { function parent() public { uint x = 2; } }",
        "lib/L.sol": 'import "../src/H.sol"; import "./Huge.sol"; library L { '
                     f"function unused() internal {{ {large} }} "
                     "function used() internal guarded { H.helper(); } modifier guarded() { _; } }",
        "src/H.sol": "library H { function helper() internal { uint x = 3; } }",
        "lib/Huge.sol": "contract Huge { " + "uint value; " * 4000 + "}",
    })
    text, shown, left_out = project.background(project.load(tmp_path / "src/A.sol"))
    assert shown == ["lib/L.sol (unused functions left out)", "src/B.sol", "src/H.sol", "src/Parent.sol"]
    assert left_out == ["lib/Huge.sol"]
    assert "function unused() internal { /* body left out */ }" in text
    assert "emit Event()" not in text
    for kept in ("H.helper();", "guarded() { _; }", "uint x = 1;", "uint x = 2;", "uint x = 3;"):
        assert kept in text


def test_agents_and_judge_see_imports_but_audit_only_the_contract(tmp_path, monkeypatch):
    write(tmp_path, FOUNDRY)
    prompts = []

    def complete(prompt, output):
        prompts.append((output, prompt))
        bug = graph.RawFinding(function="A.f", lines=[5], bug_class="access_control", severity="high", title="t",
                               explanation="e", confidence=1)
        answer = {graph.Plan: {"assignments": []}, graph.WorkerResult: {"findings": [bug], "checks": []},
                  graph.QuoteChecks: {"checks": []}, graph.Judgement: {"verdicts": []}}[output]
        return output(**answer), graph.Usage(model="m")

    async def slither(path, root):
        assert path.relative_to(root).as_posix() == "src/A.sol"
        return {"ok": True, "findings": []}

    monkeypatch.setattr(graph, "complete", complete)
    monkeypatch.setattr(graph, "_slither_over_mcp", slither)
    monkeypatch.setattr("cassandra_audit.rag.search", lambda *a, **k: [])
    report = graph.audit(tmp_path / "src/A.sol")
    assert report.models == ["m"]
    assert all(("tx.origin" in p) == (o in (graph.WorkerResult, graph.Judgement)) for o, p in prompts)
    assert len(prompts) == 14  # plan, judge, and each worker twice because it quoted nothing
    assert {f for c in report.coverage for f in c.functions} == {"A.f", "A.state and inheritance"}
    row, = [c for c in report.coverage if c.surface == "imported files"]
    assert not row.checked and row.reason.startswith("read as background, not audited: src/B.sol, ")


def test_libraries_of_a_repository_with_several_packages(tmp_path):
    write(tmp_path, {"outside/node_modules/@x/Z.sol": "contract Z {}",
                     "outside/repo/node_modules/@x/X.sol": "contract X {}",
                     "outside/repo/node_modules/@x/Y.sol": "contract OldY {}",
                     "outside/repo/packages/core/package.json": "{}", "outside/repo/packages/own/package.json": "{}",
                     "outside/repo/packages/own/node_modules/@x/Y.sol": "contract Y {}",
                     "outside/repo/packages/core/A.sol": 'import "@x/X.sol"; import "@x/Z.sol"; contract A {}',
                     "outside/repo/packages/own/B.sol": 'import "@x/Y.sol"; contract B {}'})
    repo = tmp_path / "outside/repo"
    (tmp_path / "outside/package.json").touch()
    core = project.load(repo / "packages/core/A.sol")
    assert core.root == repo / "packages/core" and core.missing == ["@x/X.sol", "@x/Z.sol"]  # no repository, no search
    (repo / ".git").mkdir()
    core = project.load(repo / "packages/core/A.sol")
    assert core.root == repo and core.missing == ["@x/Z.sol"]
    own = project.load(repo / "packages/own/B.sol")
    assert names(own) == ["B.sol", "node_modules/@x/Y.sol"]


def test_import_with_a_leading_slash_needs_a_remapping_into_the_project(tmp_path):
    write(tmp_path, {"foundry.toml": '[profile.default]\nremappings = ["/=src"]\n',
                     "src/A.sol": 'import "/lib/B.sol"; import "//host/share/C.sol"; import "/../../Key.sol"; contract A {}',
                     "src/lib/B.sol": "contract B {}"})
    found = project.load(tmp_path / "src/A.sol")
    assert found.remaps == ["/lib/B.sol=src/lib/B.sol"] and found.missing == ["//host/share/C.sol", "/../../Key.sol"]
