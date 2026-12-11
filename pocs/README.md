# Runtime POCs

This directory contains small, independently executable proofs of concept for
Python constructs that need runtime machinery after being expressed as lambdas.
Each module is a tuple expression whose final two elements are the usage source
and its expected standard output; tests.py executes those snippets.

- fwbc.py: for, while, break, and continue.
- tew.py: try/except behavior and context managers (with).
- fr.py: lambda-backed functions and non-local return.
- ia.py: conditional suites represented as expressions.
- ar.py: raise and assert expression helpers.
- ua.py: iterable and starred unpacking.
