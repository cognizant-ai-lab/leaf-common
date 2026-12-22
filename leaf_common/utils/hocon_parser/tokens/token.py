from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Self

if TYPE_CHECKING:
    from leaf_common.utils.hocon_parser.diagnostics.span import Span
    from leaf_common.utils.hocon_parser.tokens.token_kind import TokenKind


@dataclass(frozen=True, slots=True)
class Token:
    """Store a token kind, original spelling, decoded value, and location."""

    kind: TokenKind
    raw: str
    value: str
    span: Span

    def get_kind(self: Self) -> TokenKind:
        """
        Return lexical token category.

        :param self: This immutable record.
        :return: Lexical token category.
        """
        return self.kind

    def get_raw(self: Self) -> str:
        """
        Return original source spelling.

        :param self: This immutable record.
        :return: Original source spelling.
        """
        return self.raw

    def get_value(self: Self) -> str:
        """
        Return decoded token or primitive value.

        :param self: This immutable record.
        :return: Decoded token or primitive value.
        """
        return self.value

    def get_span(self: Self) -> Span:
        """
        Return source range of this value.

        :param self: This immutable record.
        :return: Source range of this value.
        """
        return self.span

    def to_data(self: Self) -> dict[str, Any]:
        """
        Serialize this record into JSON-compatible data.

        :param self: This immutable record.
        :return: Field values with an explicit node type tag.
        """
        result: dict[str, Any] = {"node": "Token"}
        result["kind"] = str(self.kind)
        result["raw"] = self.raw
        result["value"] = self.value
        result["span"] = self.span.to_data()
        return result
