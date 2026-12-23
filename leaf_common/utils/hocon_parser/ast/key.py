from __future__ import annotations

from typing import Any
from typing import Dict
from typing import Self
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from leaf_common.utils.hocon_parser.diagnostics.span import Span


class Key:
    """Store a literal field name, its quoting flag, and its source location."""

    def __init__(self: Self, name: str, quoted: bool, span: Span) -> None:
        """
        Constructor.

        :param name: Decoded literal key name.
        :param quoted: Whether the key uses quotes.
        :param span: Source range of this value.
        """
        self._name: str = name
        self._quoted: bool = quoted
        self._span: Span = span

    def get_name(self: Self) -> str:
        """
        Return decoded literal key name.

        :param self: This immutable record.
        :return: Decoded literal key name.
        """
        return self._name

    def get_quoted(self: Self) -> bool:
        """
        Return whether the key uses quotes.

        :param self: This immutable record.
        :return: Whether the key uses quotes.
        """
        return self._quoted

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
        result: Dict[str, Any] = {"node": "Key"}
        result["name"] = self._name
        result["quoted"] = self._quoted
        result["span"] = self._span.to_data()
        return result
