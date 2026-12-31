"""The command line for a Cassandra checkout."""

import argparse
import sys
from importlib import import_module


def main(argv: list[str] | None = None) -> int | None:
    argv = sys.argv[1:] if argv is None else argv
    parser = argparse.ArgumentParser(prog="cassandra")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="install the compiler, search index and web page")
    commands.add_parser("audit", help="audit a Solidity file or project folder", add_help=False)
    commands.add_parser("serve", help="start the local web server")
    commands.add_parser("doctor", help="check the installation")
    commands.add_parser("check", help="verify quotes in another tool's report", add_help=False)
    command = parser.parse_args(argv[:1]).command

    modules = {"audit": "agents.__main__", "check": "claims", "serve": "server",
               "doctor": "doctor", "setup": "setup"}
    if command in ("audit", "check"):
        return import_module(f"cassandra_audit.{modules[command]}").main(argv[1:], prog=f"cassandra {command}")
    parser.parse_args(argv)
    return import_module(f"cassandra_audit.{modules[command]}").main()
