"""Raise and assert as expression helpers."""
(
    # Implementation:
    Except := __import__("pocs.tew").tew.Except,
    Raise := lambda exception, cause=None: (_ for _ in ()).throw(exception),
    Assert := lambda condition, message=None: None if condition() else Raise(AssertionError(message)),

    # Usage:
    """
    Assert(lambda: 2 + 2 == 4),
    print("assert passed"),
    Except(lambda error: (print(type(error).__name__ + ":", error), True)[1], AssertionError)(
        lambda: Assert(lambda: False, "expected failure")
    )()
    """,

    # Output:
    """
    assert passed
    AssertionError: expected failure
    """
)
