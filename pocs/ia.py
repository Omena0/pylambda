"""Conditional suites as expressions."""
(
    # Implementation:
    If := lambda condition: lambda yes: lambda no: yes() if condition else no(),

    # Usage:
    """
    print("If:"),
    If(True)(lambda: print("true"))(lambda: print("false")),
    If(False)(lambda: print("wrong"))(lambda: print("false branch"))
    """,

    # Output:
    """
    If:
    true
    false branch
    """
)
