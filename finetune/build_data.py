"""Build chat examples from the local Solidity benchmark."""

import json
import re
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

from cassandra_audit.evals.benchmark import ROOT, STRING, Case, load_benchmark
from cassandra_audit.schema import BugClass
from cassandra_audit.solidity import function_spans, state_variables, strip_comments

CLASSES = sorted(["none", *BugClass])
SYSTEM = ("Classify the given Solidity function using the contract's state declarations. "
          "Output only the applicable bug classes, comma-separated, or none if there are no bugs. "
          "Allowed classes: " + ", ".join(CLASSES) + ".")
TOKENS = re.compile(
    rf"{STRING}|(?P<number>0[xX][0-9a-fA-F_]+|(?:\d[\d_]*(?:\.\d[\d_]*)?|\.\d[\d_]*)"
    r"(?:[eE][+-]?\d[\d_]*)?)|(?P<name>[A-Za-z_$][\w$]*)|\S"
)
KEYWORDS = set("""
    address after anonymous assembly bool break bytes calldata case catch constant constructor
    continue default delete do else emit external fallback false fixed for function hex if
    immutable indexed int internal is leave let mapping memory new override payable private
    public pure receive return returns revert selfdestruct storage string switch throw true
    try type ufixed uint unchecked unicode var view virtual wei gwei ether seconds minutes
    hours days weeks years
""".split())
TYPE = re.compile(r"(?:u?int|bytes)\d+|u?fixed\d+x\d+")


def normalized(code: str) -> tuple[str, ...]:
    """Mask names and numeric literals for clone detection."""
    tokens = []
    for token in TOKENS.finditer(strip_comments(code)):
        value = token[0]
        if token["number"]:
            value = "0"
        elif token["name"] and value not in KEYWORDS and not TYPE.fullmatch(value):
            value = "_"
        tokens.append(value)
    return tuple(tokens)


def examples(cases: list[Case]) -> Iterator[tuple[tuple[str, ...], dict]]:
    for case in cases:
        source = case.path.read_text(encoding="utf-8")
        declarations = state_variables(source)
        for body in function_spans(source):
            if re.match(r"modifier\b", body.declaration):
                continue
            labels = sorted({gold.bug_class for gold in case.gold
                             if any(body.first <= line <= body.last for line in gold.lines)})
            if case.gold and not labels:
                continue
            function = strip_comments(f"{body.declaration} {{{body.text}}}")
            state = "\n".join(strip_comments(item).strip() for item in declarations.get(body.contract, []))
            prompt = f"State declarations:\n{state or '(none)'}\n\nFunction:\n{function}"
            yield normalized(function), {"messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": ", ".join(labels) if labels else "none"},
            ]}


def counts(rows: list[dict]) -> dict[str, int]:
    totals = Counter(label for row in rows for label in row["messages"][-1]["content"].split(", "))
    return {label: totals[label] for label in CLASSES}


def build_data(known: list[Case], holdout: list[Case], output: Path) -> None:
    holdout_ids = {case.id for case in holdout}
    evaluation = list(examples(holdout))
    candidates = list(examples([case for case in known if case.id not in holdout_ids]))
    seen = {key for key, _ in evaluation}
    train = []
    for key, row in candidates:
        if key not in seen:
            train.append(row)
            seen.add(key)
    evaluation = [row for _, row in evaluation]

    output.mkdir(parents=True, exist_ok=True)
    for split, before, after in (("train", [row for _, row in candidates], train),
                                 ("eval", evaluation, evaluation)):
        print(f"{split} before deduplication ({len(before)} functions): {json.dumps(counts(before))}")
        totals = counts(after)
        print(f"{split} after deduplication ({len(after)} functions): {json.dumps(totals)}")
        for label, count in totals.items():
            if count < 10:
                print(f"WARNING {split}: {label} has {count} examples (<10)")
        with (output / f"{split}.jsonl").open("w", encoding="utf-8", newline="\n") as file:
            for row in after:
                file.write(json.dumps(row) + "\n")


def main() -> None:
    # `holdout` took every clean contract of `test`, so without `dev` and `fresh` nothing would teach "none".
    known = [case for split in ("test", "dev", "fresh") for case in load_benchmark(split)]
    build_data(known, load_benchmark("holdout"), ROOT / "data/cache/finetune")


if __name__ == "__main__":
    main()
