
# PyLambda

Compile any python into a nested lambda that can be on a single line.

## Features

- Scopes via list element mutation
- Local vars via `:=` operator
- Loops via comprehensions
- Functions via `f := lambda:` statements
- Return values via `[-1]`
- Break/continue via generators
- Context managers via `__enter__` and `__exit__` + try/except
- Try/except via bytecode execution

## Usage

```sh
py -m pylambda in.py [out.py] [--minify] [--obfuscate]

--minify: Minifies the code, removing all extra whitespace and shortens variable names
--obfuscate: Implies --minify, makes code hard to read by aliasing everything to different names

```
