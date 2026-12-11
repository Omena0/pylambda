"""Runtime helpers imported by generated PyLambda programs."""

from __future__ import annotations

from functools import wraps
from typing import Any, Callable, Iterable


class _ReturnSignal(BaseException):
    def __init__(self, value: Any) -> None:
        self.value = value


class _BreakSignal(BaseException):
    pass


class _ContinueSignal(BaseException):
    pass


def Return(value: Any = None) -> None:
    raise _ReturnSignal(value)


def Function(function: Callable[..., Any], name: str | None = None) -> Callable[..., Any]:
    @wraps(function)
    def call(*args: Any, **kwargs: Any) -> Any:
        try:
            function(*args, **kwargs)
        except _ReturnSignal as signal:
            return signal.value
        return None

    if name:
        call.__name__ = name
        call.__qualname__ = name
    return call


def Break() -> None:
    raise _BreakSignal()


def Continue() -> None:
    raise _ContinueSignal()


def For(iterable: Iterable[Any]) -> Callable[[Callable[[Any], Any]], bool]:
    def run(function: Callable[[Any], Any]) -> bool:
        for item in iterable:
            try:
                function(item)
            except _ContinueSignal:
                continue
            except _BreakSignal:
                return False
        return True
    return run


def While(condition: Callable[[], Any]) -> Callable[[Callable[[], Any]], bool]:
    def run(function: Callable[[], Any]) -> bool:
        while condition():
            try:
                function()
            except _ContinueSignal:
                continue
            except _BreakSignal:
                return False
        return True
    return run


def With(manager: Any) -> Callable[[Callable[[Any], Any]], None]:
    """Run a with-body callback and preserve Python's statement return value."""
    def run(function: Callable[[Any], Any]) -> None:
        value = manager.__enter__()
        try:
            function(value)
        except (_ReturnSignal, _BreakSignal, _ContinueSignal):
            manager.__exit__(None, None, None)
            raise
        except BaseException as error:
            suppress = manager.__exit__(type(error), error, error.__traceback__)
            if suppress:
                return None
            raise
        else:
            manager.__exit__(None, None, None)
    return run


def Except(
    handler: Callable[[BaseException], Any],
    exception: type[BaseException] = BaseException,
) -> Callable[[Callable[[], Any]], Callable[[], Any]]:
    """Build the compact, single-handler try/except expression."""
    def decorate(function: Callable[[], Any]) -> Callable[[], Any]:
        @wraps(function)
        def run() -> Any:
            try:
                return function()
            except exception as error:
                return handler(error)
        return run
    return decorate


def Try(body: Callable[[], Any],
        handlers: tuple[tuple[type[BaseException], Callable[[BaseException], Any]], ...] = (),
        otherwise: Callable[[], Any] | None = None,
        final: Callable[[], Any] | None = None) -> Any:

    try:
        result = body()
    except (_ReturnSignal, _BreakSignal, _ContinueSignal):
        if final is not None:
            final()
        raise

    except BaseException as error:
        for exception, handler in handlers:
            if isinstance(error, exception):
                try:
                    return handler(error)

                finally:
                    if final is not None:
                        final()

        if final is not None:
            final()
        raise

    else:
        try:
            if otherwise is not None:
                otherwise()
            return result

        finally:
            if final is not None:
                final()


def Raise(exception: BaseException, cause: BaseException | None = None) -> None:
    if cause is not None:
        raise exception from cause

    raise exception


def Assert(condition: Callable[[], Any], message: Any = None) -> None:
    if not condition():
        raise AssertionError(message)


def Class(name: str, bases: tuple[type, ...], namespace: dict[str, Any]) -> type:
    if not bases:
        bases = (object,)

    namespace.setdefault("__module__", "__main__")
    return type(name, bases, namespace)


def Unpack(iterable: Any, count: int, star_index: int = -1) -> tuple[Any, ...]:
    """Materialize and validate an iterable-unpacking operation."""
    values = list(iterable)

    if star_index < 0:
        if len(values) < count:
            raise ValueError(f"not enough values to unpack (expected {count}, got {len(values)})")

        if len(values) > count:
            raise ValueError(f"too many values to unpack (expected {count})")

        return tuple(values)

    before = star_index
    after = count - star_index - 1
    minimum = before + after

    if len(values) < minimum:
        raise ValueError(f"not enough values to unpack (expected at least {minimum}, got {len(values)})")

    end = len(values) - after if after else len(values)
    return tuple(values[:before] + [values[before:end]] + (values[end:] if after else []))
