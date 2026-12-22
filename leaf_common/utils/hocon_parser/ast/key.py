from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Self

if TYPE_CHECKING:
    from leaf_common.utils.hocon_parser.diagnostics.span import Span


@dataclass(frozen=True, slots=True)
class Key:
    """Store a literal field name, its quoting flag, and its source location."""

    name: str
    quoted: bool
    span: Span

    def get_name(self: Self) -> str:
        """
        Return decoded literal key name.

        :param self: This immutable record.
        :return: Decoded literal key name.
        """
        return self.name

    def get_quoted(self: Self) -> bool:
        """
        Return whether the key uses quotes.

        :param self: This immutable record.
        :return: Whether the key uses quotes.
        """
        return self.quoted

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
        result: dict[str, Any] = {"node": "Key"}
        result["name"] = self.name
        result["quoted"] = self.quoted
        result["span"] = self.span.to_data()
        return result
