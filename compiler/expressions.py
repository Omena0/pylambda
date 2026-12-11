"""Expression rendering kept separate from statement lowering."""

from __future__ import annotations

import ast


class _BoxLoads(ast.NodeTransformer):
    def __init__(self, boxed: set[str]) -> None:
        self.boxed = boxed

    def visit_Name(self, node: ast.Name) -> ast.AST:
        if isinstance(node.ctx, ast.Load) and node.id in self.boxed:
            return ast.copy_location(
                ast.Subscript(value=ast.Name(id=node.id, ctx=ast.Load()),
                              slice=ast.Constant(0), ctx=ast.Load()), node
            )
        return node


def transform_box_loads(node: ast.AST, boxed: set[str]) -> ast.AST:
    return ast.fix_missing_locations(_BoxLoads(boxed).visit(ast.fix_missing_locations(node)))


def render_expr(node: ast.expr, boxed: set[str] | None = None, indent: int = 0) -> str:
    """Render an expression with readable wrapping for calls and operators."""
    boxed = boxed or set()
    node = transform_box_loads(node, boxed)
    pad = " " * indent

    if isinstance(node, ast.Call):
        function = render_expr(node.func, set(), indent)
        args = [render_expr(arg, set(), indent + 4) for arg in node.args]
        args.extend(
            f"{kw.arg}={render_expr(kw.value, set(), indent + 4)}" if kw.arg
            else f"**{render_expr(kw.value, set(), indent + 4)}"
            for kw in node.keywords
        )
        inline = f"{function}({', '.join(args)})"
        if len(pad) + len(inline) <= 88 and all("\n" not in arg for arg in args):
            return inline
        inner = " " * (indent + 8)
        closing = " " * (indent + 4)
        return function + "(\n" + ",\n".join(inner + arg for arg in args) + "\n" + closing + ")"

    if isinstance(node, ast.BinOp):
        left = render_expr(node.left, set(), indent)
        right = render_expr(node.right, set(), indent)
        operator = _operator(node.op)
        inline = f"{left} {operator} {right}"
        if len(pad) + len(inline) <= 88 and "\n" not in inline:
            return inline
        continuation = " " * (indent + 4)
        return f"{left}\n{continuation}{operator} " + right.replace(
            "\n", "\n" + continuation
        )

    if isinstance(node, ast.JoinedStr):
        return ast.unparse(node)

    if isinstance(node, ast.Dict) and len(ast.unparse(node)) > 88:
        entries = []
        for key, value in zip(node.keys, node.values):
            key_text = "**" if key is None else f"{render_expr(key, set(), indent + 4)}: "
            entries.append(" " * (indent + 8) + key_text + render_expr(value, set(), indent + 4))
        return "{\n" + ",\n".join(entries) + "\n" + " " * (indent + 4) + "}"

    return ast.unparse(node)


def _operator(node: ast.operator) -> str:
    return {
        ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.MatMult: "@",
        ast.Div: "/", ast.FloorDiv: "//", ast.Mod: "%", ast.Pow: "**",
        ast.LShift: "<<", ast.RShift: ">>", ast.BitOr: "|", ast.BitXor: "^",
        ast.BitAnd: "&",
    }.get(type(node), ast.unparse(node))
