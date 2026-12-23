from typing import Any
from typing import Self


class ResolvedValue:
    """Store scalars and deferred object or array contents, preserving scalar types and number text."""

    def __init__(self: Self, kind: str, payload: Any = None, text: str = "") -> None:
        """
        Constructor.

        :param kind: Scalar, object, array, or missing.
        :param payload: Primitive, object expressions, or array expressions.
        :param text: String content or the original text of a number, boolean, or null.
        """
        self._kind: str = kind
        self._payload: Any = payload
        self._text: str = text

    def get_kind(self: Self) -> str:
        """
        Return the resolved value category.

        :param self: This resolved value.
        :return: Scalar, object, array, or missing.
        """
        return self._kind

    def get_payload(self: Self) -> Any:
        """
        Return the scalar value or the expressions for object fields or array elements.

        :param self: This resolved value.
        :return: Primitive, object expressions, or array expressions.
        """
        return self._payload

    def get_text(self: Self) -> str:
        """
        Return the text to use when joining this scalar with other values.

        :param self: This resolved value.
        :return: String content or the original text of a number, boolean, or null.
        """
        return self._text

    def is_missing(self: Self) -> bool:
        """
        Distinguish absent optional values from explicit null.

        :param self: This resolved value.
        :return: True only for the missing category.
        """
        return self._kind == "missing"
