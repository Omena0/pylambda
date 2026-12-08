"""Try/except and with in lambda"""
(
    # Implementation:
    cl  := __import__("contextlib"),
    ACM := cl.AbstractContextManager,
    CD  := cl.ContextDecorator,

    Except := type(
        "Catch",
        (ACM, CD),
        {
            "__init__": lambda self, handler, exception=BaseException: (
                setattr(self, "handler", handler),
                setattr(self, "exception", exception),
            )[0],
            "__exit__": lambda self, typ, exc, tb: (
                self.handler(exc) if issubclass(typ, self.exception) else False
            ) if typ else False
        }
    ),

    With := lambda manager: lambda fn: (
        (value := manager.__enter__()),
        (state := [False]),
        (result := Except(lambda e: (
            state.__setitem__(0, True),
            manager.__exit__(type(e), e, e.__traceback__)
        )[1])(lambda: fn(value))()),
        manager.__exit__(None, None, None) if not state[0] else None,
        result
    )[-1],

    # Usage:
    """
    Except(#:
        lambda e: (print("Caught:", type(e).__name__ + ":", e), True)[1]
    )(#try:
        lambda: 1 / 0
    )(),

    print(),

    Manager := type("Manager", (), {
        "__enter__": lambda self: (print("Enter"), "resource")[1],
        "__exit__": lambda self, typ, exc, tb: (
            print("Exit:", typ.__name__ if typ else "normal"),
            True
        )[1]
    }),

    print("Normal with:"),
    result := With(Manager())(
        lambda resource: (print("Body:", resource), 42)[1]
    ),
    print("Result:", result),

    print(),

    print("Exceptional with:"),
    With(Manager())(
        lambda resource: (
            print("Body:", resource),
            1 / 0
        )[1]
    ),

    print(),

    print("With return value:"),
    print(With(Manager())(lambda resource: 123))
    """,

    # Output:
    """
    Caught: ZeroDivisionError: division by zero

    Normal with:
    Enter
    Body: resource
    Exit: normal
    Result: 42

    Exceptional with:
    Enter
    Body: resource
    Exit: ZeroDivisionError

    With return value:
    Enter
    Exit: normal
    123
    """
)