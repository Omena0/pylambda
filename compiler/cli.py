"""Command-line interface for PyLambda."""

from __future__ import annotations

import argparse
import ast
import builtins
from keyword import iskeyword
from pathlib import Path
import sys

from . import Compiler


class _GeneratedNameObfuscator(ast.NodeTransformer):
    """Rename compiler-generated identifiers without touching user names."""

    def __init__(self, tree: ast.AST) -> None:
        self.mapping: dict[str, str] = {}
        reserved = set(dir(builtins)) | set(dir(__builtins__))
        reserved.update(
            node.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Name) and not node.id.startswith("__pl_")
        )
        index = 0
        for node in ast.walk(tree):
            name = (
                node.id if isinstance(node, ast.Name)
                else node.arg if isinstance(node, ast.arg)
                else None
            )
            # Generated names are renamed consistently; source-level names
            # are kept intact so the output's public bindings remain readable.
            if name and name.startswith("__pl_") and name not in self.mapping:
                while True:
                    candidate = f"v{index:x}"
                    index += 1
                    if candidate not in reserved and not iskeyword(candidate):
                        break
                self.mapping[name] = candidate
                reserved.add(candidate)

    def visit_Name(self, node: ast.Name) -> ast.AST:
        node.id = self.mapping.get(node.id, node.id)
        return node

    def visit_arg(self, node: ast.arg) -> ast.AST:
        node.arg = self.mapping.get(node.arg, node.arg)
        return node


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="pylambda",
        description="Compile Python into a nested lambda/tuple expression.",
    )
    parser.add_argument("source", help="Python source file")
    parser.add_argument("output", nargs="?", help="output file (defaults to stdout)")
    parser.add_argument(
        "--minify",
        action="store_true",
        help="remove comments and unnecessary whitespace",
    )
    parser.add_argument(
        "--obfuscate",
        action="store_true",
        help="implies --minify and renames compiler-generated temporary/helper identifiers",
    )
    args = parser.parse_args(argv)

    source_path = Path(args.source)
    source = source_path.read_text(encoding="utf-8")
    result = Compiler(str(source_path)).compile(source)
    if args.minify or args.obfuscate:
        tree = ast.parse(result)
        if args.obfuscate:
            tree = _GeneratedNameObfuscator(tree).visit(tree)
            ast.fix_missing_locations(tree)
        result = ast.unparse(tree) + "\n"
    if args.output:
        Path(args.output).write_text(result, encoding="utf-8")
    else:
        sys.stdout.write(result)
    return 0
