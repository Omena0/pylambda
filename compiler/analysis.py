"""Small, conservative analyses used by the code generator."""

from __future__ import annotations

import ast


class _Names(ast.NodeVisitor):
    def __init__(self) -> None:
        self.stores: set[str] = set()
        self.loads: set[str] = set()

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Store):
            self.stores.add(node.id)
        elif isinstance(node.ctx, ast.Load):
            self.loads.add(node.id)

    def visit_Nonlocal(self, node: ast.Nonlocal) -> None:
        self.loads.update(node.names)

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.stores.add(alias.asname or alias.name.split(".", 1)[0])

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            if alias.name != "*":
                self.stores.add(alias.asname or alias.name)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.stores.add(node.name)
        for child in node.decorator_list + node.args.defaults + node.args.kw_defaults:
            if child is not None:
                self.visit(child)
        nested = _Names()
        for statement in node.body:
            nested.visit(statement)
        self.loads.update(nested.loads)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node: ast.Lambda) -> None:
        for child in node.args.defaults + node.args.kw_defaults:
            if child is not None:
                self.visit(child)
        nested = _Names()
        nested.visit(node.body)
        self.loads.update(nested.loads)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.stores.add(node.name)
        for child in node.bases + node.decorator_list:
            self.visit(child)
        nested = _Names()
        for statement in node.body:
            nested.visit(statement)
        self.loads.update(nested.loads)


def names_in(node: ast.AST) -> tuple[set[str], set[str]]:
    visitor = _Names()
    visitor.visit(node)
    return visitor.stores, visitor.loads


def _callback_suites(statement: ast.stmt) -> list[list[ast.stmt]]:
    """Return suites emitted as separate lambda callbacks."""
    if isinstance(statement, (ast.For, ast.AsyncFor, ast.While)):
        return [statement.body, statement.orelse]
    if isinstance(statement, (ast.With, ast.AsyncWith)):
        return [statement.body]
    if isinstance(statement, ast.Try):
        suites = [statement.body, statement.orelse, statement.finalbody]
        suites.extend(handler.body for handler in statement.handlers)
        return suites
    if isinstance(statement, ast.Match):
        return [case.body for case in statement.cases]
    return []


def boxed_names(statements: list[ast.stmt], arguments: set[str] | None = None) -> set[str]:
    """Find names whose values cross a generated callback boundary."""
    result: set[str] = set()
    arguments = arguments or set()

    for index, statement in enumerate(statements):
        suites = _callback_suites(statement)
        for suite_index, suite in enumerate(suites):
            if not suite:
                continue
            stores, _ = names_in(ast.Module(body=suite, type_ignores=[]))
            if isinstance(statement, (ast.With, ast.AsyncWith)):
                for item in statement.items:
                    if item.optional_vars is not None:
                        target_stores, _ = names_in(item.optional_vars)
                        stores.update(target_stores)
            if isinstance(statement, (ast.For, ast.AsyncFor)) and suite_index == 0:
                target_stores, _ = names_in(statement.target)
                stores.update(target_stores)

            # Values written inside a generated callback need a shared
            # cell only when a later suite or statement reads that binding.
            crossing_loads: set[str] = set()
            for other_index, other_suite in enumerate(suites):
                if other_index != suite_index:
                    _, loads = names_in(ast.Module(body=other_suite, type_ignores=[]))
                    crossing_loads.update(loads)
            for later in statements[index + 1:]:
                _, loads = names_in(later)
                crossing_loads.update(loads)
            if isinstance(statement, ast.While) and suite_index == 0:
                _, condition_loads = names_in(statement.test)
                crossing_loads.update(condition_loads)
            result.update(stores & crossing_loads)

    all_stores, _ = names_in(ast.Module(body=statements, type_ignores=[]))
    nested_nonlocals: set[str] = set()
    for statement in statements:
        for child in ast.walk(statement):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                for nested in ast.walk(child):
                    if isinstance(nested, ast.Nonlocal):
                        nested_nonlocals.update(nested.names)
    result.update(nested_nonlocals & (all_stores | arguments))
    return result


class TypeAnalyzer:
    """Conservative literal/container inference for annotation diagnostics."""

    def __init__(self) -> None:
        self.types: dict[str, object] = {}
        self.annotations: dict[str, ast.AST] = {}

    def assign(self, name: str, inferred: object | None, node: ast.AST) -> None:
        annotation = self.annotations.get(name)
        if annotation is not None and not self.annotation_matches(inferred, annotation):
            raise TypeError(
                f"incompatible assignment to '{name}': inferred {self.describe(inferred)}, "
                f"expected {ast.unparse(annotation)}"
            )
        if inferred is not None:
            self.types[name] = inferred

    @staticmethod
    def describe(inferred: object | None) -> str:
        if inferred is None:
            return "unknown"

        if isinstance(inferred, tuple):
            element = inferred[1]
            element_name = (
                " | ".join(t.__name__ for t in sorted(element, key=lambda x: x.__name__))
                if isinstance(element, frozenset)
                else getattr(element, "__name__", repr(element))
            )
            return f"{inferred[0].__name__}[{element_name}]"

        return inferred.__name__ if isinstance(inferred, type) else repr(inferred)

    def infer(self, node: ast.AST) -> object | None:
        """Infer only types supported by syntax, leaving dynamic calls unknown."""
        if isinstance(node, ast.Constant):
            return type(node.value)

        if isinstance(node, (ast.List, ast.ListComp)):
            if isinstance(node, ast.List) and node.elts:
                items = {self.infer(item) for item in node.elts}
                return (list, items.pop()) if len(items) == 1 else (list, frozenset(items))
            return (list, object)

        if isinstance(node, ast.Tuple):
            return tuple

        if isinstance(node, ast.Set):
            return set

        if isinstance(node, ast.Dict):
            return dict

        if isinstance(node, ast.Name):
            return self.types.get(node.id)

        if isinstance(node, ast.UnaryOp):
            value = self.infer(node.operand)
            return bool if isinstance(node.op, ast.Not) else value

        if isinstance(node, (ast.Compare, ast.BoolOp)):
            return bool

        if isinstance(node, ast.IfExp):
            left, right = self.infer(node.body), self.infer(node.orelse)
            return left if left == right else object

        if isinstance(node, ast.BinOp):
            left, right = self.infer(node.left), self.infer(node.right)

            if left == right and left in (int, float, complex, str, bytes):
                return float if isinstance(node.op, ast.Div) else left

            if left in (int, float) and right in (int, float):
                return float if float in (left, right) or isinstance(node.op, ast.Div) else int
            return object

        return None

    def assign_target(self, target: ast.AST, value: ast.AST) -> None:
        if isinstance(target, ast.Name):
            self.assign(target.id, self.infer(value), target)
            return

        if (
            isinstance(target, (ast.Tuple, ast.List))
            and isinstance(value, (ast.Tuple, ast.List))
            and len(target.elts) == len(value.elts)
        ):
            if any(isinstance(item, ast.Starred) for item in target.elts):
                return

            for child_target, child_value in zip(target.elts, value.elts):
                self.assign_target(child_target, child_value)

    def annotation_matches(self, inferred: object | None, annotation: ast.AST) -> bool:
        if inferred is None or inferred is object:
            return True

        if isinstance(annotation, ast.Name):
            expected = {
                "int": int, "float": float, "str": str, "bytes": bytes,
                "bool": bool, "list": list, "tuple": tuple, "dict": dict,
                "set": set, "object": object,
            }.get(annotation.id)

            if expected is None:
                return True

            if isinstance(inferred, tuple):
                return inferred[0] is expected

            return isinstance(inferred, type) and issubclass(inferred, expected)

        if isinstance(annotation, ast.Subscript) and isinstance(annotation.value, ast.Name):
            base = {"list": list, "tuple": tuple, "dict": dict, "set": set}.get(annotation.value.id)

            if base is None:
                return True

            if isinstance(inferred, tuple) and inferred[0] is base:
                element_type = inferred[1]
                sub = annotation.slice

                if isinstance(sub, ast.Name):
                    expected = {"int": int, "float": float, "str": str, "bool": bool}.get(sub.id)

                    if expected is None or element_type is object:
                        return True

                    members = (
                        element_type
                        if isinstance(element_type, frozenset)
                        else {element_type}
                    )
                    return all(item == expected for item in members)

                if isinstance(sub, ast.BinOp) and isinstance(sub.op, ast.BitOr):
                    members = (
                        element_type
                        if isinstance(element_type, frozenset)
                        else {element_type}
                    )
                    return all(self.annotation_matches(item, sub) for item in members)

            return inferred is base

        if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
            return (
                self.annotation_matches(inferred, annotation.left)
                or self.annotation_matches(inferred, annotation.right)
            )

        return True
