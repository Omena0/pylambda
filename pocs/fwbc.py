"""For/while break/continue with lambda"""

(
    # Implementation:
    Except    := __import__("pocs.tew").tew.Except,
    _Break    := type("BreakSignal", (BaseException,), {}),
    _Continue := type("ContinueSignal", (BaseException,), {}),

    Break    := lambda: (_ for _ in ()).throw(_Break()),
    Continue := lambda: (_ for _ in ()).throw(_Continue()),

    For := lambda iterable: lambda fn: (
        (state := [False], it := iter(iterable), stop := object())
        and all(map(
            lambda item: (
                Except(lambda e: (
                    state.__setitem__(0, isinstance(e, _Break)),
                    isinstance(e, (_Break, _Continue)) or (_ for _ in ()).throw(e)
                )[1])(lambda: fn(item))(),
                not state[0]
            )[1],
            iter(lambda: next(it) if not state[0] else stop, stop)
        ))
    ),

    While := lambda condition: lambda fn: For(iter(lambda: None, 1))(
        lambda _: Break() if not condition() else fn()
    ),

    # Usage:
    """
    print("For:"),
    For(range(100))(
        lambda i: (
            Break() if i == 7 else Continue() if i % 2 else None,
            print(i)
        )
    ),

    print("While:"),
    i := [0],
    While(lambda: i[0] < 10)(
        lambda: (
            print(i[0]),
            i.__setitem__(0, i[0] + 1),
            Continue() if i[0] % 2 else None
        )
    ),
    """,
    # Output:
    """
    For:
    0
    2
    4
    6
    While:
    0
    1
    2
    3
    4
    5
    6
    7
    8
    9
    """
)