"""Iterable unpacking, including a starred target."""
(
    # Implementation:
    Unpack := lambda iterable, count, star=-1: (
        (values := list(iterable)),
        (before := star if star >= 0 else count),
        (after := count - star - 1 if star >= 0 else 0),
        (_ for _ in ()).throw(ValueError("not enough values to unpack")) if len(values) < before + after else None,
        (_ for _ in ()).throw(ValueError("too many values to unpack")) if star < 0 and len(values) > count else None,
        tuple(values[:before] + ([values[before:len(values)-after if after else len(values)]] if star >= 0 else []) + (values[len(values)-after:] if after else []))
    )[-1],

    # Usage:
    """
    values := Unpack((value for value in range(5)), 3, 1),
    print((values[0], values[1], values[2]))
    """,

    # Output:
    """
    (0, [1, 2, 3], 4)
    """
)
