"""Statement lowering. Every method returns one Python expression."""

from __future__ import annotations

import ast

from .expressions import render_expr


class StatementCompiler:
    def __init__(self, compiler: "Compiler") -> None:
        self.compiler = compiler

    def block(self, statements: list[ast.stmt], indent: int = 4,
              arguments: set[str] | None = None, tuple_result: bool = True,
              flatten: bool = False, bare_single: bool = False) -> str:

        from .analysis import boxed_names

        previous_boxed = self.compiler.boxed

        # Only names crossing callback boundaries need mutable cells. Other
        # locals can stay as direct walrus assignments.
        current_boxed = boxed_names(statements, arguments)
        current_boxed.difference_update(self.compiler.global_names | self.compiler.nonlocal_names)

        self.compiler.boxed = previous_boxed | current_boxed

        pad = " " * (indent + 4)
        expressions: list[str] = []

        for name in sorted(current_boxed):
            initial = name if arguments and name in arguments else "None"
            expressions.append(f"{name} := [{initial}]")

        for statement in statements:
            expression = self.statement(statement, indent)

            if isinstance(expression, list):
                expressions.extend(expression)

            elif expression:
                expressions.append(expression)

        self.compiler.boxed = previous_boxed

        if flatten:
            return ",\n".join(pad + line for line in expressions) + ("," if expressions else "")

        if not expressions:
            return "()"

        if len(expressions) == 1:
            if tuple_result:
                return f"({expressions[0]},)"

            if bare_single:
                return expressions[0]

            return "(\n" + pad + expressions[0] + "\n" + " " * indent + ")"

        return "(\n" + ",\n".join(pad + line for line in expressions) + ",\n" + " " * indent + ")"

    @staticmethod
    def _target_names(target: ast.expr) -> set[str]:
        if isinstance(target, ast.Name):
            return {target.id}

        if isinstance(target, (ast.Tuple, ast.List)):
            result: set[str] = set()

            for item in target.elts:
                result.update(StatementCompiler._target_names(item))

            return result

        if isinstance(target, ast.Starred):
            return StatementCompiler._target_names(target.value)

        return set()

    def _assign_name(self, name: str, value: str) -> str:
        if name in self.compiler.global_names:
            return f"globals().__setitem__({name!r}, {value})"

        if name in self.compiler.boxed:
            return f"{name}.__setitem__(0, {value})"

        return f"{name} := {value}"

    def _target(self, target: ast.expr, value: str, indent: int) -> list[str]:
        """Emit assignment after the RHS has been evaluated exactly once."""
        temp = self.compiler.temp("value")

        result = [f"{temp} := {value}"]
        result.extend(self._unpack(target, temp, indent))

        return result

    def _unpack(self, target: ast.expr, value: str, indent: int) -> list[str]:
        if isinstance(target, ast.Name):
            return [self._assign_name(target.id, value)]

        if isinstance(target, (ast.Tuple, ast.List)):
            temp = self.compiler.temp("unpack")
            star_index = next(
                (
                    index
                    for index, item in enumerate(target.elts)
                    if isinstance(item, ast.Starred)
                ),
                -1,
            )

            unpack = self.compiler.helper("Unpack")
            result = [f"{temp} := {unpack}({value}, {len(target.elts)}, {star_index})"]

            for index, item in enumerate(target.elts):
                slot = f"{temp}[{index}]"

                if isinstance(item, ast.Starred):
                    result.extend(self._unpack(item.value, slot, indent))

                else:
                    result.extend(self._unpack(item, slot, indent))

            return result

        if isinstance(target, ast.Starred):
            return self._unpack(target.value, value, indent)

        if isinstance(target, ast.Attribute):
            obj = self.compiler.temp("object")

            return [f"{obj} := {render_expr(target.value, self.compiler.boxed)}",
                    f"setattr({obj}, {target.attr!r}, {value})"]

        if isinstance(target, ast.Subscript):
            obj = self.compiler.temp("object")
            key = self.compiler.temp("index")

            return [f"{obj} := {render_expr(target.value, self.compiler.boxed)}",
                    f"{key} := {render_expr(target.slice, self.compiler.boxed)}",
                    f"{obj}.__setitem__({key}, {value})"]

        raise self.compiler.error(target, f"unsupported assignment target: {type(target).__name__}")

    def statement(self, node: ast.stmt, indent: int) -> str | list[str]:
        c = self.compiler

        if isinstance(node, ast.Expr):
            return render_expr(node.value, c.boxed, indent)

        if isinstance(node, ast.Assign):
            # Keep ordinary name assignments as a single readable expression.
            value = render_expr(node.value, c.boxed, indent)

            for target in node.targets:
                try:
                    c.types.assign_target(target, node.value)

                except TypeError as error:
                    raise c.error(node, str(error)) from error

            # Simple-name assignment is already an expression.
            if len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                return self._assign_name(node.targets[0].id, value)

            # Keep common attribute/subscript assignments readable without
            # introducing temporary object, index, and value variables.
            if len(node.targets) == 1:
                target = node.targets[0]

                if (
                    isinstance(target, ast.Attribute)
                    and isinstance(target.value, ast.Name)
                    and isinstance(node.value, (ast.Name, ast.Constant))
                ):
                    return f"setattr({target.value.id}, {target.attr!r}, {value})"

                if (
                    isinstance(target, ast.Subscript)
                    and isinstance(target.value, ast.Name)
                    and isinstance(target.slice, (ast.Name, ast.Constant))
                    and isinstance(node.value, (ast.Name, ast.Constant))
                ):
                    key = render_expr(target.slice, c.boxed, indent)
                    return f"{target.value.id}.__setitem__({key}, {value})"

            # Ignore dead names only for fixed-size, indexable RHS values.
            target = node.targets[0] if len(node.targets) == 1 else None
            value_is_fixed_pair = (
                isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Attribute)
                and node.value.func.attr == "accept"
                and isinstance(target, (ast.Tuple, ast.List))
                and len(target.elts) == 2
            )

            value_is_fixed_literal = (
                isinstance(node.value, (ast.Tuple, ast.List))
                and isinstance(target, (ast.Tuple, ast.List))
                and len(node.value.elts) == len(target.elts)
            )

            if (
                    isinstance(target, (ast.Tuple, ast.List))
                    and all(isinstance(item, ast.Name) for item in target.elts)
                    and target.elts
                    and (value_is_fixed_pair or value_is_fixed_literal)
                    and any(item.id not in c.loaded_names for item in target.elts)
                ):
                live = [
                    (index, item) for index, item in enumerate(target.elts)
                    if item.id in c.loaded_names
                ]

                if not live:
                    return value

                if len(live) == 1:
                    index, item = live[0]
                    return self._assign_name(item.id, f"{value}[{index}]")

            temp = c.temp("value")
            parts = [f"{temp} := {value}"]

            for target in node.targets:
                parts.extend(self._unpack(target, temp, indent))

            return "(" + ", ".join(parts) + ")"

        if isinstance(node, ast.AnnAssign):
            annotation = (
                repr(ast.unparse(node.annotation))
                if c.future_annotations
                else ast.unparse(node.annotation)
            )

            if node.value is None:
                if node.simple and isinstance(node.target, ast.Name):
                    c.types.annotations[node.target.id] = node.annotation

                    if c.function_depth == 0:
                        return (
                            "globals().setdefault('__annotations__', {})."
                            f"setdefault({node.target.id!r}, {annotation})"
                        )

                return "None"

            value = render_expr(node.value, c.boxed, indent)
            inferred = c.types.infer(node.value)

            if not c.types.annotation_matches(inferred, node.annotation):
                raise c.error(
                    node,
                    f"incompatible assignment: inferred {c.type_name(inferred)}, "
                    f"expected {annotation}",
                )

            if isinstance(node.target, ast.Name):
                c.types.annotations[node.target.id] = node.annotation

                try:
                    c.types.assign(node.target.id, inferred, node)

                except TypeError as error:
                    raise c.error(node, str(error)) from error

            parts = (
                [self._assign_name(node.target.id, value)]
                if isinstance(node.target, ast.Name)
                else self._target(node.target, value, indent)
            )

            if node.simple and isinstance(node.target, ast.Name) and c.function_depth == 0:
                parts.append(
                    "globals().setdefault('__annotations__', {}).__setitem__("
                    f"{node.target.id!r}, {annotation})"
                )

            return "(" + ", ".join(parts) + ")"

        if isinstance(node, ast.AugAssign):
            op = c.inplace_operator(node.op)
            right = render_expr(node.value, c.boxed, indent)

            if isinstance(node.target, ast.Name):
                name = node.target.id
                current = f"{name}[0]" if name in c.boxed else name

                value_ast = ast.BinOp(
                    left=ast.Name(id=name, ctx=ast.Load()),
                    op=node.op,
                    right=node.value,
                )
                inferred = c.types.infer(value_ast)

                try:
                    c.types.assign(name, inferred, node)

                except TypeError as error:
                    raise c.error(node, str(error)) from error

                return self._assign_name(name, f"__import__('operator').{op}({current}, {right})")

            obj = c.temp("object")

            if isinstance(node.target, ast.Attribute):
                return (f"({obj} := {render_expr(node.target.value, c.boxed)}, "
                        f"setattr({obj}, {node.target.attr!r}, __import__('operator').{op}"
                        f"(getattr({obj}, {node.target.attr!r}), {right})))")

            if isinstance(node.target, ast.Subscript):
                key = c.temp("index")

                return (
                    f"({obj} := {render_expr(node.target.value, c.boxed)}, "
                    f"{key} := {render_expr(node.target.slice, c.boxed)}, "
                    f"{obj}.__setitem__({key}, "
                    f"__import__('operator').{op}({obj}[{key}], {right})))"
                )

            raise c.error(node, "unsupported augmented assignment target")

        if isinstance(node, ast.If):
            test = render_expr(node.test, c.boxed, indent)

            # A single branch expression does not need a one-item tuple.
            yes = self.block(
                node.body, indent + 4, tuple_result=False, bare_single=True
            )
            no = (
                self.block(
                    node.orelse, indent + 4, tuple_result=False, bare_single=True
                )
                if node.orelse else "None"
            )

            return f"({yes} if {test} else {no})"

        if isinstance(node, (ast.For, ast.AsyncFor)):
            if isinstance(node, ast.AsyncFor):
                raise c.error(node, "async for is not supported")

            helper = c.helper("For")
            iterable = render_expr(node.iter, c.boxed, indent)

            # Loop targets that are local to the callback become the callback
            # parameter itself; this avoids synthetic item variables.
            if isinstance(node.target, ast.Name) and node.target.id not in c.boxed:
                param = node.target.id
                callback_body = self.block(node.body, indent + 8)

            else:
                param = c.temp("item")

                if isinstance(node.target, ast.Name):
                    assignment = self._assign_name(node.target.id, param)

                else:
                    assignment = ", ".join(self._unpack(node.target, param, indent + 8))

                body = self.block(node.body, indent + 8)
                callback_body = f"({assignment}, {body})"

            callback = f"lambda {param}: {callback_body}"
            loop = f"{helper}({iterable})({callback})"

            if node.orelse:
                loop = f"({loop} and {self.block(node.orelse, indent + 4)})"

            return loop

        if isinstance(node, ast.While):
            helper = c.helper("While")
            condition = render_expr(node.test, c.boxed, indent)

            body = self.block(node.body, indent + 8)
            loop = f"{helper}(lambda: {condition})(lambda: {body})"

            if node.orelse:
                loop = f"({loop} and {self.block(node.orelse, indent + 4)})"
            return loop

        if isinstance(node, ast.FunctionDef):
            if getattr(node, "type_params", ()):
                raise c.error(node, "generic function definitions are not supported yet")
            return self._function(node, indent)

        if isinstance(node, ast.AsyncFunctionDef):
            raise c.error(node, "async functions are not supported")

        if isinstance(node, ast.Return):
            helper = c.helper("Return")
            value = render_expr(node.value, c.boxed, indent) if node.value else "None"
            return f"{helper}({value})"

        if isinstance(node, ast.Break):
            return f"{c.helper('Break')}()"

        if isinstance(node, ast.Continue):
            return f"{c.helper('Continue')}()"

        if isinstance(node, ast.With):
            return self._with(node.items, node.body, indent)

        if isinstance(node, ast.AsyncWith):
            raise c.error(node, "async with is not supported")

        if isinstance(node, ast.Try):
            return self._try(node, indent)

        if isinstance(node, ast.Raise):
            helper = c.helper("Raise")
            if node.exc is None:
                raise c.error(
                    node,
                    "bare raise is only supported inside an exception handler "
                    "in a future release",
                )
            exc = render_expr(node.exc, c.boxed, indent)
            cause = render_expr(node.cause, c.boxed, indent) if node.cause else "None"
            return f"{helper}({exc}, {cause})"

        if isinstance(node, ast.Assert):
            helper = c.helper("Assert")
            test = render_expr(node.test, c.boxed, indent)
            message = render_expr(node.msg, c.boxed, indent) if node.msg else "None"

            return f"{helper}(lambda: {test}, {message})"

        if isinstance(node, ast.Import):
            parts = []

            for alias in node.names:
                name = alias.asname or alias.name.split(".", 1)[0]
                module = alias.name

                import_expr = (f"__import__({module!r}, fromlist=['*'])" if alias.asname
                               else f"__import__({module!r})")

                parts.append(self._assign_name(name, import_expr))
            return parts[0] if len(parts) == 1 else parts

        if isinstance(node, ast.ImportFrom):
            if node.module == "__future__":
                if any(alias.name == "annotations" for alias in node.names):
                    c.future_annotations = True
                    return "None"

                raise c.error(node, "unsupported __future__ feature")

            if node.level:
                raise c.error(
                    node,
                    "relative imports are not supported in generated standalone files",
                )

            if any(alias.name == "*" for alias in node.names):
                raise c.error(node, "star imports are not supported")

            module = node.module or ""
            imported_names = [alias.name for alias in node.names]
            parts = []

            for alias in node.names:
                name = alias.asname or alias.name
                imported = (
                    f"getattr(__import__({module!r}, "
                    f"fromlist={imported_names!r}), {alias.name!r})"
                )
                parts.append(self._assign_name(name, imported))

            return parts[0] if len(parts) == 1 else parts

        if isinstance(node, ast.ClassDef):
            return self._class(node, indent)

        if isinstance(node, ast.Pass):
            return "None"

        if isinstance(node, (ast.Global, ast.Nonlocal)):
            return "None"

        if isinstance(node, ast.Delete):
            raise c.error(node, "del statements are not supported yet")

        if isinstance(node, ast.Match):
            raise c.error(node, "match statements are not supported yet")

        raise c.error(node, f"unsupported statement: {type(node).__name__}")
    def _function(self, node: ast.FunctionDef, indent: int, bind: bool = True) -> str:
        c = self.compiler

        has_explicit_return = bool(self._returns(node.body))
        helper = c.helper("Function") if has_explicit_return else None

        args = node.args
        positional = [arg.arg for arg in args.posonlyargs + args.args]

        defaults = list(args.defaults)
        default_offset = len(positional) - len(defaults)

        rendered: list[str] = []

        for index, arg in enumerate(args.posonlyargs + args.args):
            entry = arg.arg

            if index >= default_offset:
                entry += f"={render_expr(defaults[index - default_offset], c.boxed, indent)}"

            rendered.append(entry)
            if index + 1 == len(args.posonlyargs) and args.posonlyargs:
                rendered.append("/")

        if args.vararg:
            rendered.append(f"*{args.vararg.arg}")

        elif args.kwonlyargs:
            rendered.append("*")

        for arg, default in zip(args.kwonlyargs, args.kw_defaults):
            entry = arg.arg
            if default is not None:
                entry += f"={render_expr(default, c.boxed, indent)}"
            rendered.append(entry)

        if args.kwarg:
            rendered.append(f"**{args.kwarg.arg}")

        arg_names = set(positional)
        arg_names.update(arg.arg for arg in args.kwonlyargs)

        if args.vararg:
            arg_names.add(args.vararg.arg)

        if args.kwarg:
            arg_names.add(args.kwarg.arg)

        previous_types = c.types

        from .analysis import TypeAnalyzer
        c.types = TypeAnalyzer()

        for argument in args.posonlyargs + args.args + args.kwonlyargs:
            if argument.annotation is not None:
                c.types.annotations[argument.arg] = argument.annotation

                if isinstance(argument.annotation, ast.Name):
                    inferred_type = {
                        "int": int,
                        "float": float,
                        "str": str,
                        "bytes": bytes,
                        "bool": bool,
                        "list": list,
                        "dict": dict,
                        "tuple": tuple,
                        "set": set,
                    }.get(argument.annotation.id)

                    if inferred_type is not None:
                        c.types.types[argument.arg] = inferred_type

        for argument, default in zip(args.args[::-1], args.defaults[::-1]):
            if argument.annotation is not None:
                inferred = c.types.infer(default)

                if not c.types.annotation_matches(inferred, argument.annotation):
                    raise c.error(
                        node,
                        f"default for '{argument.arg}' has type "
                        f"{c.type_name(inferred)}, expected "
                        f"{ast.unparse(argument.annotation)}",
                    )

        previous = c.boxed
        previous_globals = c.global_names
        previous_nonlocals = c.nonlocal_names

        c.boxed = previous - arg_names
        c.global_names = self._declarations(node.body, ast.Global)
        c.nonlocal_names = self._declarations(node.body, ast.Nonlocal)

        if missing_nonlocals := c.nonlocal_names - previous:
            name = sorted(missing_nonlocals)[0]
            raise c.error(node, f"no binding for nonlocal '{name}' found")

        c.function_depth += 1

        try:
            body = self.block(node.body, indent + 4, arguments=arg_names, tuple_result=False)
            if not has_explicit_return and not (
                len(node.body) == 1 and isinstance(node.body[0], (ast.With, ast.Pass))
            ):
                body = f"({body}, None)[-1]"
        finally:
            c.function_depth -= 1

        c.boxed = previous
        c.global_names = previous_globals
        c.nonlocal_names = previous_nonlocals

        if node.returns is not None:
            for returned in self._returns(node.body):
                inferred = (
                    c.types.infer(returned.value)
                    if returned.value is not None
                    else type(None)
                )

                if not c.types.annotation_matches(inferred, node.returns):
                    raise c.error(
                        returned,
                        f"return has type {c.type_name(inferred)}, expected "
                        f"{ast.unparse(node.returns)}",
                    )

        c.types = previous_types
        function_lambda = f"lambda {', '.join(rendered)}: {body}"

        # The inline Function helper follows pocs/fr.py and accepts only fn.
        expression = f"{helper}({function_lambda})" if helper is not None else function_lambda

        if node.decorator_list:
            for decorator in reversed(node.decorator_list):
                expression = f"{render_expr(decorator, c.boxed, indent)}({expression})"

        annotations = {
            argument.arg: ast.unparse(argument.annotation)
            for argument in args.posonlyargs + args.args + args.kwonlyargs
            if argument.annotation is not None
        }

        if args.vararg and args.vararg.annotation is not None:
            annotations[args.vararg.arg] = ast.unparse(args.vararg.annotation)

        if args.kwarg and args.kwarg.annotation is not None:
            annotations[args.kwarg.arg] = ast.unparse(args.kwarg.annotation)

        if node.returns is not None:
            annotations["return"] = ast.unparse(node.returns)

        if annotations:
            temp = c.temp("function")
            values = {
                key: (repr(value) if c.future_annotations else value)
                for key, value in annotations.items()
            }

            rendered_annotations = (
                "{"
                + ", ".join(
                    f"{key!r}: {value}"
                    for key, value in values.items()
                )
                + "}"
            )
            expression = (
                f"({temp} := {expression}, "
                f"setattr({temp}, '__annotations__', {rendered_annotations}), "
                f"{temp})[-1]"
            )

        return self._assign_name(node.name, expression) if bind else expression

    @staticmethod
    def _returns(statements: list[ast.stmt]) -> list[ast.Return]:
        result: list[ast.Return] = []

        class Visitor(ast.NodeVisitor):
            def visit_Return(self, node: ast.Return) -> None:
                result.append(node)

            def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
                return

            visit_AsyncFunctionDef = visit_FunctionDef

            def visit_Lambda(self, node: ast.Lambda) -> None:
                return

            def visit_ClassDef(self, node: ast.ClassDef) -> None:
                return

        visitor = Visitor()

        for statement in statements:
            visitor.visit(statement)

        return result

    @staticmethod
    def _declarations(statements: list[ast.stmt], kind: type[ast.stmt]) -> set[str]:
        names: set[str] = set()

        class Visitor(ast.NodeVisitor):
            def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
                return

            visit_AsyncFunctionDef = visit_FunctionDef

            def visit_Lambda(self, node: ast.Lambda) -> None:
                return

            def visit_ClassDef(self, node: ast.ClassDef) -> None:
                return

            def visit_Global(self, node: ast.Global) -> None:
                if kind is ast.Global:
                    names.update(node.names)

            def visit_Nonlocal(self, node: ast.Nonlocal) -> None:
                if kind is ast.Nonlocal:
                    names.update(node.names)

        visitor = Visitor()
        for statement in statements:
            visitor.visit(statement)

        return names

    def _with(self, items: list[ast.withitem], body: list[ast.stmt], indent: int) -> str:
        c = self.compiler
        helper = c.helper("With")

        if not items:
            return self.block(body, indent)

        item, *rest = items
        manager = render_expr(item.context_expr, c.boxed, indent)
        target = item.optional_vars

        # A context manager's entered value is ignored unless the source uses
        # an "as" target. Bind the callback argument as "_" in the common case.
        if target is None:
            parameter = "_" if "_" not in c.loaded_names else c.temp("entered")
            prefix = None

        # Reuse a simple source target as the lambda parameter. Only create a
        # separate binding when scope analysis says the target must escape.
        elif isinstance(target, ast.Name) and target.id not in c.boxed:
            parameter = target.id
            prefix = None

        else:
            parameter = "_" if "_" not in c.loaded_names else c.temp("entered")

            if isinstance(target, ast.Name):
                prefix = self._assign_name(target.id, parameter)

            else:
                prefix = ", ".join(self._unpack(target, parameter, indent + 8))

        rest_body = (
            self._with(rest, body, indent + 4)
            if rest else self.block(body, indent + 8)
        )

        callback_body = (
            f"({prefix}, {rest_body})" if prefix is not None else rest_body
        )
        callback_indent = " " * (indent + 8)
        closing_indent = " " * (indent + 4)

        return (
            f"{helper}({manager})(\n{callback_indent}"
            + f"lambda {parameter}: {callback_body}\n"
            + closing_indent
            + ")"
        )

    def _try(self, node: ast.Try, indent: int) -> str:
        c = self.compiler
        except_helper = c.helper("Except") if node.handlers else None

        # A normal typed except is just the POC ContextDecorator applied to a
        # body lambda. This is both readable and avoids needless state cells.
        if len(node.handlers) == 1 and not node.orelse and not node.finalbody:
            handler = node.handlers[0]
            is_bare_or_base = (
                handler.type is None
                or isinstance(handler.type, ast.Name) and handler.type.id == "BaseException"
            )

            if not is_bare_or_base:
                exception = render_expr(handler.type, c.boxed, indent)
                parameter = handler.name or (
                    "exc" if "exc" not in c._reserved else c.temp("exception")
                )
                handler_body = self.block(handler.body, indent + 8)
                body = self.block(node.body, indent + 8, tuple_result=False)

                return (
                    f"{except_helper}(\n"
                    + " " * (indent + 8) + f"lambda {parameter}: {handler_body}, {exception}\n"
                    + " " * (indent + 4) + ")(\n"
                    + " " * (indent + 8) + f"lambda: {body}\n"
                    + " " * (indent + 4) + ")()"
                )

        body = self.block(node.body, indent + 8, tuple_result=False)

        # Except executes the handler from ContextDecorator.__exit__, outside
        # the protected callback. This prevents a handler's own exceptions
        # from matching another handler belonging to the same try statement.
        result_name = c.temp("try_succeeded")
        protected_body = f"({body}, {result_name}.__setitem__(0, True))[-1]"
        protected_call = f"lambda: {protected_body}"

        if node.handlers:
            error_name = c.temp("exception")

            def indent_expression(expression: str, amount: int) -> str:
                prefix = " " * amount
                return "\n".join(prefix + line for line in expression.splitlines())

            def conditional(yes: str, condition: str, no: str) -> str:
                return (
                    "(\n"
                    + indent_expression(yes, 4) + "\n"
                    + "    if " + condition + "\n"
                    + "    else\n"
                    + indent_expression(no, 4) + "\n"
                    + ")"
                )

            dispatch = f"(_ for _ in ()).throw({error_name})"

            for handler in reversed(node.handlers):
                exception = (
                    "BaseException"
                    if handler.type is None
                    else render_expr(handler.type, c.boxed, indent)
                )
                parameter = handler.name or c.temp("exception")
                handler_body = self.block(handler.body, indent=0)
                handler_call = (
                    f"(lambda {parameter}: (\n"
                    + indent_expression(f"({handler_body}, True)[-1]", 8)
                    + "\n    ))(" + error_name + ")"
                )
                dispatch = conditional(
                    handler_call,
                    f"isinstance({error_name}, {exception})",
                    dispatch,
                )

            # Return/break/continue are implementation signals, not Python
            # exceptions. Even except BaseException must let them propagate.
            signals = []

            if "Return" in c.used or "Function" in c.used:
                signals.append(c.runtime_name("_Return"))

            if "Break" in c.used or "For" in c.used or "While" in c.used:
                signals.append(c.runtime_name("_Break"))

            if "Continue" in c.used or "For" in c.used:
                signals.append(c.runtime_name("_Continue"))

            if signals:
                signal_tuple = "(" + ", ".join(signals) + ("," if len(signals) == 1 else "") + ")"
                dispatch = conditional(
                    f"(_ for _ in ()).throw({error_name})",
                    f"isinstance({error_name}, {signal_tuple})",
                    dispatch,
                )

            handler_callback = (
                f"lambda {error_name}: (\n"
                + indent_expression(dispatch, indent + 12) + "\n"
                + " " * (indent + 8) + ")"
            )
            protected_call = (
                f"{except_helper}(\n"
                + " " * (indent + 8) + handler_callback + ",\n"
                + " " * (indent + 8) + "BaseException\n"
                + " " * (indent + 4) + ")(\n"
                + " " * (indent + 8) + protected_call + "\n"
                + " " * (indent + 4) + ")"
            )

        otherwise_block = self.block(node.orelse, indent + 8) if node.orelse else None
        otherwise = (
            f"({otherwise_block} if {result_name}[0] else None)"
            if otherwise_block is not None else "None"
        )
        result = f"({result_name} := [False], {protected_call}(), {otherwise})"

        if node.finalbody:
            c.helper("With")
            final_body = self.block(node.finalbody, indent + 8)
            finalizer = (
                "type('Finally', (), {"
                "'__enter__': lambda self: None, "
                f"'__exit__': lambda self, typ, exc, tb: ({final_body}, False)[1]"
                "})()"
            )
            result = f"{c.helper('With')}({finalizer})(lambda _: {result})"

        return result

    def _class(self, node: ast.ClassDef, indent: int) -> str:
        c = self.compiler
        helper = c.helper("Class")

        if getattr(node, "type_params", ()):
            raise c.error(node, "generic class definitions are not supported yet")

        if node.keywords:
            raise c.error(
                node,
                "class keyword arguments (including metaclass=) are not supported yet",
            )

        namespace = c.temp("namespace")
        bases = ", ".join(render_expr(base, c.boxed, indent) for base in node.bases)

        if not bases:
            bases = "object,"

        elif len(node.bases) == 1:
            bases += ","

        entries: list[str] = []
        for statement in node.body:
            if isinstance(statement, ast.FunctionDef):
                value = self._function(statement, indent + 8, bind=False)
                entries.append(f"{namespace}.__setitem__({statement.name!r}, {value})")

            elif (
                isinstance(statement, ast.Assign)
                and all(isinstance(target, ast.Name) for target in statement.targets)
            ):
                value = render_expr(statement.value, c.boxed, indent)

                tmp = c.temp("class_value")
                entries.append(f"{tmp} := {value}")

                entries.extend(
                    f"{namespace}.__setitem__({target.id!r}, {tmp})"
                    for target in statement.targets
                )

            elif isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
                if statement.value is not None:
                    entries.append(
                        f"{namespace}.__setitem__({statement.target.id!r}, "
                        f"{render_expr(statement.value, c.boxed, indent)})"
                    )

                annotation = (
                    repr(ast.unparse(statement.annotation))
                    if c.future_annotations
                    else ast.unparse(statement.annotation)
                )
                entries.append(
                    f"{namespace}.setdefault('__annotations__', {{}})"
                    f".__setitem__({statement.target.id!r}, {annotation})"
                )

            elif (
                isinstance(statement, ast.Expr)
                and isinstance(statement.value, ast.Constant)
                and isinstance(statement.value.value, str)
            ):
                entries.append(f"{namespace}.__setitem__('__doc__', {statement.value.value!r})")

            elif isinstance(statement, ast.Pass):
                continue

            else:
                raise c.error(
                    statement,
                    "class bodies currently support methods and simple assignments",
                )

        # The namespace is the final tuple element passed to type(). This
        # remains a real tuple even when an empty class has no other entries.
        class_expressions = entries + [namespace]
        class_tuple = ", ".join(class_expressions)

        # An empty class has only its namespace expression. Keep the comma so
        # Python evaluates a one-element tuple, not the namespace dictionary.
        if len(class_expressions) == 1:
            class_tuple += ","

        body = f"({class_tuple})[-1]"
        expression = f"{helper}({node.name!r}, ({bases}), (lambda {namespace}: {body})({{}}))"

        if node.decorator_list:
            for decorator in reversed(node.decorator_list):
                expression = f"{render_expr(decorator, c.boxed, indent)}({expression})"

        return self._assign_name(node.name, expression)
