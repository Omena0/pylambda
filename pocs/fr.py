"""Function definitions and return values represented by lambdas."""
(
    # Implementation:
    Except := __import__("pocs.tew").tew.Except,
    _Return := type("ReturnSignal", (BaseException,), {
        "__init__": lambda self, value: setattr(self, "value", value)
    }),
    Return := lambda value=None: (_ for _ in ()).throw(_Return(value)),
    Function := lambda fn: lambda *args, **kwargs: (
        (result := [None]),
        Except(lambda e: (result.__setitem__(0, e.value), True)[1], _Return)(
            lambda: fn(*args, **kwargs)
        )(),
        result[0]
    )[-1],

    # Usage:
    """
    factorial := Function(lambda n: (
        Return(1) if n < 2 else None,
        Return(n * factorial(n - 1))
    )),
    print("factorial:", factorial(5)),

    identity := Function(lambda value: Return(value)),
    print("identity:", identity("lambda"))
    """,

    # Output:
    """
    factorial: 120
    identity: lambda
    """
)
