from __future__ import annotations

from typing import Any
from typing import Dict
from typing import Self
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from leaf_common.utils.hocon_parser.diagnostics.span import Span
    from leaf_common.utils.hocon_parser.tokens.token_kind import TokenKind


class Token:
    """Store a token kind, original spelling, decoded value, and location."""

    def __init__(self: Self, kind: TokenKind, raw: str, value: str, span: Span) -> None:
        """
        Constructor.

        :param kind: Lexical token category.
        :param raw: Original source spelling.
        :param value: Decoded token or primitive value.
        :param span: Source range of this value.
        """
        self._kind: TokenKind = kind
        self._raw: str = raw
        self._value: str = value
        self._span: Span = span

    def get_kind(self: Self) -> TokenKind:
        """
        Return lexical token category.

        :param self: This immutable record.
        :return: Lexical token category.
        """
        return self._kind

    def get_raw(self: Self) -> str:
        """
        Return original source spelling.

        :param self: This immutable record.
        :return: Original source spelling.
        """
        return self._raw

    def get_value(self: Self) -> str:
        """
        Return decoded token or primitive value.

        :param self: This immutable record.
        :return: Decoded token or primitive value.
        """
        return self._value

    def get_span(self: Self) -> Span:
        """
        Return source range of this value.

        :param self: This immutable record.
        :return: Source range of this value.
        """
        return self._span

    def to_data(self: Self) -> Dict[str, Any]:
        """
        Serialize this record into JSON-compatible data.

        :param self: This immutable record.
        :return: Field values with an explicit node type tag.
        """
        result: Dict[str, Any] = {"node": "Token"}
        result["kind"] = str(self._kind)
        result["raw"] = self._raw
        result["value"] = self._value
        result["span"] = self._span.to_data()
        return result
