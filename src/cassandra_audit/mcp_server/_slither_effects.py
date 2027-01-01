"""Run Slither's CLI and collect effects from its already analysed contracts."""

import json
import sys
from functools import cache
from pathlib import Path


def _effects(instances, target):
    from slither.core.cfg.node import NodeType
    from slither.core.declarations.modifier import Modifier
    from slither.core.variables.local_variable import LocalVariable
    from slither.core.variables.state_variable import StateVariable
    from slither.slithir.operations import (
        Delete, HighLevelCall, Index, InternalCall, InternalDynamicCall, Length, LibraryCall,
        LowLevelCall, Member, NewContract,
        OperationWithLValue, Send, SolidityCall, Transfer,
    )
    from slither.slithir.variables.reference import ReferenceVariable

    def writes(node):
        repoints = False
        for ir in node.irs:
            if not isinstance(ir, OperationWithLValue) or isinstance(ir, (Index, Length, Member)):
                continue
            reference = ir.variable if isinstance(ir, Delete) else ir.lvalue
            through = isinstance(reference, ReferenceVariable)
            variable = reference.points_to_origin if through else reference
            if isinstance(variable, StateVariable):
                return True
            if isinstance(variable, LocalVariable) and variable.is_storage:
                if through:
                    return True
                repoints = True
        # Slither's SSA counts re-pointing as a write to the aliased state variable.
        return bool(node.state_variables_written) and not repoints

    def calls_out(ir):
        if isinstance(ir, SolidityCall):
            return ir.function.name in ("selfdestruct(address)", "suicide(address)")
        return isinstance(ir, (HighLevelCall, LowLevelCall, Send, Transfer, NewContract)) and not isinstance(ir, LibraryCall)

    def guards_at(node):
        return node.type == NodeType.IF or any(
            isinstance(ir, SolidityCall) and ir.function.name.startswith(("require(", "assert(", "revert(", "revert "))
            for ir in node.irs
        )

    # Slither keeps the short Windows form (RUNNER~1) of a temporary folder.
    in_target = cache(lambda name: Path(name).resolve() == target)
    contracts = [contract for slither in instances for contract in slither.contracts]
    if not any(in_target(contract.source_mapping.filename.absolute) for contract in contracts):
        raise ValueError("no contract of the target file")  # an empty list would mean nothing to quote
    effects = set()
    for contract in contracts:
        for function in contract.functions_and_modifiers_declared:
            actions, returns, guards = [], [], []
            for node in function.nodes:
                if writes(node):
                    actions.append((node, "write"))
                elif any(calls_out(ir) for ir in node.irs):
                    actions.append((node, "call"))
                elif node.type == NodeType.RETURN:
                    returns.append((node, "return"))
                if guards_at(node):
                    guards.append((node, "guard"))
            if not actions and returns and any(
                isinstance(ir, (InternalDynamicCall, LibraryCall))
                or (isinstance(ir, InternalCall) and not isinstance(ir.function, Modifier))
                for node in function.nodes
                for ir in node.irs
            ):
                if not guards:
                    continue
                returns = []
            for node, kind in actions or returns or guards or [
                (node, "guard") for node in function.nodes
                if node.expression is not None and node.type != NodeType.PLACEHOLDER
            ]:
                mapping = node.source_mapping
                if mapping.lines and in_target(mapping.filename.absolute):
                    effects.add((tuple(sorted(set(mapping.lines))), kind))
    return [{"kind": kind, "lines": list(lines)} for lines, kind in sorted(effects)]


def main():
    from slither import __main__ as cli

    output = Path(sys.argv.pop(1))
    target = Path(sys.argv[1]).resolve()
    instances = []
    run_detectors = cli.Slither.run_detectors

    def collect(slither):
        results = run_detectors(slither)
        instances.append(slither)
        return results

    cli.Slither.run_detectors = collect
    try:
        cli.main()
    except SystemExit as exc:
        if exc.code:
            raise
    # Write separately so extraction and serialization failures cannot spoil the findings.
    sys.stdout.flush()
    try:
        if instances:
            output.write_text(json.dumps(_effects(instances, target)), encoding="utf-8")
    except Exception:
        pass


if __name__ == "__main__":
    main()
