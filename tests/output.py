from compiler import Compiler

source = "import math, sys\nfrom math import sqrt, floor\n"
output = Compiler("format.py").compile(source)

assert "#!" not in output
assert "compiler.runtime" not in output
assert "math := __import__('math')" in output
assert "sqrt := getattr(__import__('math', fromlist=['sqrt', 'floor']), 'sqrt')" in output
assert "floor := getattr(__import__('math', fromlist=['sqrt', 'floor']), 'floor')" in output
assert "sys := __import__('sys')" in output
assert "__pl_module_" not in output
assert "\n        (" not in output

source = "def handle(manager):\n    with manager:\n        print('inside')\n"
output = Compiler("with.py").compile(source)

assert "With(manager)(\n" in output
assert "Except := (lambda cl: type(" in output
assert "With := lambda manager: lambda fn:" in output
assert "lambda _:" in output
assert "__pl_entered_" not in output
assert "#!" not in output

from pathlib import Path

for source_file in ("tests.py", "poc_tests.py", "in.py"):
    compiled = Compiler(source_file).compile(
        Path(source_file).read_text(encoding="utf-8")
    )
    assert "#!" not in compiled
    assert "compiler.runtime" not in compiled

    if source_file == "in.py":
        assert "__pl_" not in compiled

reference_output = Compiler("in.py").compile(
    Path("in.py").read_text(encoding="utf-8")
)
assert "    socket := __import__('socket')," in reference_output
assert "    threading := __import__('threading')," in reference_output
assert "    handle := lambda client: (" in reference_output
assert "        With(client)(" in reference_output
assert "            lambda _: (" in reference_output
assert "    client := server.accept()[0]," in reference_output

empty_class = Compiler("empty_class.py").compile("class Holder:\n    pass\n")
assert "(__pl_namespace_1,)" in empty_class
assert "compiler.runtime" not in empty_class

reference = Path("out.py").read_text(encoding="utf-8")
assert Compiler("out.py").compile(reference) == reference
assert Path("out4.py").read_text(encoding="utf-8") == reference
assert "exec(compiled, env, env)" in Path("tests.py").read_text(encoding="utf-8")

namespace = {}
scope_source = Compiler("scope.py").compile(
    "import math\n"
    "def root():\n"
    "    return math.sqrt(81)\n"
    "assert root() == 9\n"
)
exec(scope_source, namespace, namespace)

poc_runner = Compiler("poc_tests.py").compile(
    Path("poc_tests.py").read_text(encoding="utf-8")
)
assert "((Continue(),) if" not in poc_runner
assert "(Continue() if not file.endswith('.py') else None)" in poc_runner

try_output = Compiler("format_try.py").compile(
    "try:\n    work()\nexcept:\n    recover()\n"
)
assert any(
    line.lstrip().startswith("if isinstance(")
    for line in try_output.splitlines()
)
assert max(map(len, try_output.splitlines())) < 140
