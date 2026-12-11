from compiler import Compiler

source = "import math, sys\nfrom math import sqrt, floor\n"
output = Compiler("format.py").compile(source)

assert "#!" not in output
assert "math := __import__('math')" in output
assert "sqrt := getattr(__import__('math', fromlist=['sqrt', 'floor']), 'sqrt')" in output
assert "floor := getattr(__import__('math', fromlist=['sqrt', 'floor']), 'floor')" in output
assert "sys := __import__('sys')" in output
assert "__pl_module_" not in output
assert "\n        (" not in output

source = "def handle(manager):\n    with manager:\n        print('inside')\n"
output = Compiler("with.py").compile(source)

assert "With(manager)(\n" in output
assert "lambda _:" in output
assert "__pl_entered_" not in output
assert "#!" not in output
