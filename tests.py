"""POC and compiler regression tests (run with python tests.py)."""

from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
import ast
import os
from pathlib import Path
import sys
import unittest

from compiler import CompileError, Compiler


class POCs(unittest.TestCase):
    def test_pocs(self) -> None:
        for file in sorted(os.listdir("pocs")):
            if not file.endswith(".py") or file == "__init__.py":
                continue
            with self.subTest(poc=file):
                path = Path("pocs") / file
                source = path.read_text(encoding="utf-8").split("\n", 1)[1]
                env = {} | globals()
                poc = eval(source, env, env)
                code = f"({poc[-2]})"
                expected = "\n".join(line.lstrip(" ") for line in poc[-1].strip().splitlines())
                stream = StringIO()
                with redirect_stdout(stream):
                    exec(code, env, env)
                self.assertEqual(stream.getvalue().strip(), expected)


class CompilerTests(unittest.TestCase):
    def execute(self, source: str) -> str:
        output = Compiler("test.py").compile(source)
        ast.parse(output)
        namespace: dict[str, object] = {}
        stream = StringIO()
        with redirect_stdout(stream):
            exec(output, namespace, namespace)
        return stream.getvalue()

    def test_iterable_unpacking(self) -> None:
        self.assertEqual(self.execute("""
first, *middle, last = (value for value in range(5))
print(first, middle, last)
"""), "0 [1, 2, 3] 4\n")

    def test_generated_names_stay_readable(self) -> None:
        source = """
import socket

def handle(client):
    with client:
        request = client.recv(4096).decode()
        path = request.split(" ")[1] if request else "/"
        body = f"Hello from {path}!".encode()
        client.sendall(body)

try:
    while True:
        client, address = server.accept()
        handle(client)
except KeyboardInterrupt:
    print("Exiting")
"""
        output = Compiler("in.py").compile(source)
        self.assertIn("socket := __import__('socket')", output)
        self.assertIn("handle := lambda client:", output)
        self.assertIn("With := runtime.With", output)
        self.assertIn("While := runtime.While", output)
        self.assertIn("Except := runtime.Except", output)
        self.assertIn("client := server.accept()[0]", output)
        self.assertNotIn("address :=", output)
        self.assertNotIn("__pl_value_", output)
        self.assertNotIn("__pl_function_", output)
        self.assertNotIn("__pl_with_", output)
        self.assertNotIn("__pl_while_", output)

    def test_assignments_conditionals_and_functions(self) -> None:
        self.assertEqual(self.execute("""
x = 2
y = 3 if x > 1 else 4
def add(a, b=1):
    return a + b
print(add(y))
"""), "4\n")

    def test_loop_cells_and_else(self) -> None:
        self.assertEqual(self.execute("""
def total():
    result = 0
    for value in range(5):
        if value == 4:
            break
        result += value
    else:
        result = -1
    return result
print(total())
"""), "6\n")

    def test_loop_else_natural_completion(self) -> None:
        self.assertEqual(self.execute("""
for value in range(2):
    pass
else:
    print("finished")
"""), "finished\n")

    def test_while_break_and_continue(self) -> None:
        self.assertEqual(self.execute("""
index = 0
result = []
while index < 6:
    index += 1
    if index % 2:
        continue
    if index == 6:
        break
    result.append(index)
else:
    result.append(99)
print(result)
"""), "[2, 4]\n")

    def test_try_except_else_finally(self) -> None:
        self.assertEqual(self.execute("""
try:
    value = int("x")
except ValueError as error:
    result = type(error).__name__
else:
    result = "ok"
finally:
    print("finally")
print(result)
"""), "finally\nValueError\n")

    def test_return_runs_finally_and_with_exit(self) -> None:
        self.assertEqual(self.execute("""
class Manager:
    def __enter__(self):
        print("enter")
        return 2
    def __exit__(self, kind, value, trace):
        print("exit", kind.__name__ if kind else "normal")
def value():
    with Manager() as item:
        return item + 3
print(value())
"""), "enter\nexit normal\n5\n")

    def test_global_and_nonlocal(self) -> None:
        self.assertEqual(self.execute("""
value = 1
def outer():
    item = 2
    def inner():
        nonlocal item
        item = 7
    inner()
    return item
def update():
    global value
    value = 5
update()
print(value, outer())
"""), "5 7\n")

    def test_with_target_survives(self) -> None:
        self.assertEqual(self.execute("""
class Manager:
    def __enter__(self): return "ok"
    def __exit__(self, *args): return False
with Manager() as value:
    result = value + "!"
print(value, result)
"""), "ok ok!\n")

    def test_class_and_method(self) -> None:
        self.assertEqual(self.execute("""
class Base:
    def value(self): return 4
class Child(Base):
    answer = 2
    def value(self): return self.answer + super(Child, self).value()
print(Child().value())
"""), "6\n")

    def test_annotated_variables_and_function_returns(self) -> None:
        self.assertEqual(self.execute("""
count: int = 2
def next_count(value: int) -> int:
    return value + 1
print(next_count(count))
"""), "3\n")

    def test_type_errors(self) -> None:
        cases = [
            'value: int = "wrong"',
            'value: int = 1\nvalue = "wrong"',
            'value: list[int] = [1, "wrong"]',
            'def value() -> int:\n    return "wrong"',
        ]
        for source in cases:
            with self.subTest(source=source), self.assertRaises(CompileError):
                Compiler("type_error.py").compile(source)

    def test_dead_unpack_target_keeps_iterator_semantics(self) -> None:
        self.assertEqual(self.execute("""
def values():
    return iter((10, 20))
first, ignored = values()
print(first)
"""), "10\\n")

    def test_iterable_unpacking_error_is_preserved(self) -> None:
        source = "first, second = [1]"
        output = Compiler().compile(source)
        namespace: dict[str, object] = {}
        with self.assertRaisesRegex(ValueError, "not enough values to unpack"):
            exec(output, namespace, namespace)

    def test_runtime_imports_are_minimal(self) -> None:
        output = Compiler().compile("value = 1\n")
        self.assertNotIn("pylambda.runtime", output)
        output = Compiler().compile("for _ in range(0):\n    pass\n")
        self.assertIn("fromlist=['For']", output)
        self.assertNotIn("'Try'", output)

    def test_user_names_do_not_collide_with_helpers(self) -> None:
        output = Compiler().compile("For = 3\ndef f():\n    return For\nfor index in range(0):\n    pass\nprint(f())\n")
        self.assertIn("__pl_for_", output)
        self.assertIn("For := 3", output)
        namespace: dict[str, object] = {}
        with redirect_stdout(StringIO()):
            exec(output, namespace, namespace)
        self.assertEqual(namespace["For"], 3)

    def test_reference_example_compiles(self) -> None:
        source = Path("in.py").read_text(encoding="utf-8")
        output = Compiler("in.py").compile(source)
        ast.parse(output)
        self.assertIn("## Generated by PyLambda", output)
        self.assertIn("__pl_with_", output)
        self.assertIn("__pl_try_", output)
        self.assertIn("__pl_while_", output)

    def test_invalid_control_flow_fails_at_compile_time(self) -> None:
        for source in ("break", "continue", "return 1", "def f():\n    break"):
            with self.subTest(source=source), self.assertRaises(CompileError):
                Compiler("invalid.py").compile(source)

    def test_unsupported_syntax_fails_explicitly(self) -> None:
        with self.assertRaises(CompileError):
            Compiler().compile("async def f():\n    pass\n")
        with self.assertRaises(CompileError):
            Compiler().compile("del value\n")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(not result.wasSuccessful())
