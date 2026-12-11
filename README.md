# PyLambda

PyLambda compiles a supported subset of Python into one nested tuple expression.
Assignments use the walrus operator, functions become lambdas, and suites that
need control flow are represented by callbacks plus a small runtime. Generated
source is intended to remain readable; it is not bytecode and it does not
execute Python source strings to emulate statements.

## Usage

Run directly from a checkout:

    python -m pylambda in.py [out.py] [--minify] [--obfuscate]

Or install the project and use the console command:

    python -m pip install .
    pylambda in.py out.py

When no output path is supplied, generated code is written to standard output.
The minify option strips comments and compresses the expression using Python's
AST unparser. Obfuscate implies minify and renames compiler-generated
helper/temporary identifiers; it deliberately leaves user identifiers intact.

When executing compiled source with `exec()` from inside a function, provide
the same dictionary for both namespaces so generated lambdas can resolve module
bindings:

```python
from compiler import Compiler

source = open("input.py").read()
namespace = {}
exec(Compiler("input.py").compile(source), namespace, namespace)
```

Generated files contain inline lambda-based runtime expressions for only the
features they use. They do not import a PyLambda runtime module.

## Compiler layout

All compiler implementation lives in the single compiler/ package:

- core.py coordinates parsing, validation, feature tracking, and outer-tuple layout.
- statements.py lowers statement nodes directly into expressions.
- expressions.py handles expression rendering and boxed-name loads.
- analysis.py performs callback-scope and conservative type analysis.
- core.py also renders the inline runtime expressions, following the POCs in pocs/.
- cli.py implements the command line interface.

The small top-level pylambda.py file only delegates python -m pylambda to
compiler.cli; it contains no compiler implementation.

The compiler uses ordinary closure cells for read-only lexical captures. A
mutable one-element list is introduced only when a binding must be shared
between a generated callback and its enclosing block. Global and nonlocal
declarations are handled explicitly; a nonlocal declaration without an
enclosing binding is a compile-time error.

## Supported syntax

The compiler currently lowers assignments (including iterable and starred
unpacking), annotated and augmented assignments, expression statements,
if/else, function definitions and return, for/while with else, break/continue,
try/except/else/finally, with, imports, simple class bodies, raise, assert,
global, and nonlocal.

Basic static type analysis checks annotated variable assignments, function
argument defaults, and explicit return expressions when their types can be
inferred from literals and simple operators/containers. It is intentionally
conservative around dynamic calls and values whose types cannot be inferred.

Async functions/loops/context managers, await, generators, yield, match, del,
relative imports, star imports, class metaclass keywords, complex class body
statements, and bare raise are not supported yet. Unsupported constructs raise
CompileError instead of silently emitting a different program.

## Tests

Run the POC suite and compiler regressions with:

    python tests.py

Every file in pocs/ is an executable tuple expression. Its final two entries
contain the usage snippet and expected standard output; the test runner
executes that snippet and checks the output.
