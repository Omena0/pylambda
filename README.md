# PyLambda

PyLambda compiles a supported subset of Python into one nested tuple expression.
Assignments use the walrus operator, functions become lambdas, and suites that
need control flow are represented by callbacks plus a small runtime. Generated
source is intended to remain readable; it is not bytecode and it does not
execute Python source strings to emulate statements.

## Usage

Run the module directly:

    python -m pylambda in.py [out.py] [--minify] [--obfuscate]

Or install the project and use the console command:

    python -m pip install .
    pylambda in.py out.py

When no output path is supplied, generated code is written to standard output.
The minify option strips comments and compresses the expression using Python's
AST unparser. Obfuscate implies minify and renames compiler-generated
helper/temporary identifiers; it deliberately leaves user identifiers intact.

Generated files import only the helpers they use from pylambda.runtime. Install
PyLambda in the environment where the generated file will run.

## Compiler layout

- compiler/core.py coordinates parsing, validation, feature tracking, and the outer-tuple layout.
- compiler/statements.py lowers statement nodes directly into expressions.
- compiler/expressions.py handles expression rendering and boxed-name loads.
- compiler/analysis.py performs callback-scope and conservative type analysis.
- pylambda/runtime.py contains non-local control-flow and context helpers.
- pocs/ contains standalone runtime proofs of concept.

The compiler uses ordinary closure cells for read-only lexical captures. A
mutable one-element list is introduced only when a binding must be shared
between a generated callback and its enclosing block (for example, a variable
written in a loop and read afterward). Global and nonlocal declarations are
handled explicitly; a nonlocal declaration without an enclosing binding is a
compile-time error.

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
