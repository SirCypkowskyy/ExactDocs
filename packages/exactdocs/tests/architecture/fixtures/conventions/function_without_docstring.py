"""Functions and methods without a docstring, public or private."""

from typing import overload


def public() -> None:
    pass


def _private() -> None:
    pass


def outer() -> None:
    """Has one, but its nested function does not."""

    def inner() -> None:
        pass

    if True:

        def in_a_block() -> None:
            pass


class Thing:
    """A class."""

    def method(self) -> None:
        pass

    async def _helper(self) -> None:
        pass

    def __eq__(self, other: object) -> bool:
        return self is other


@overload
def parse(value: int) -> int: ...
@overload
def parse(value: str) -> str: ...
def parse(value: int | str) -> int | str:
    return value
