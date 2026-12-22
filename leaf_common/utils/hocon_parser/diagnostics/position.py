from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Self


@dataclass(frozen=True, slots=True)
class Position:
    """Store a character offset and one-based line and column coordinates."""

    offset: int
    line: int
    column: int

    def get_offset(self: Self) -> int:
        """
        Return zero-based Unicode character offset.

        :param self: This immutable record.
        :return: Zero-based Unicode character offset.
        """
        return self.offset

    def get_line(self: Self) -> int:
        """
        Return one-based line number.

        :param self: This immutable record.
        :return: One-based line number.
        """
        return self.line

    def get_column(self: Self) -> int:
        """
        Return one-based character column.

        :param self: This immutable record.
        :return: One-based character column.
        """
        return self.column

    def to_data(self: Self) -> dict[str, Any]:
        """
        Serialize this record into JSON-compatible data.

        :param self: This immutable record.
        :return: Field values with an explicit node type tag.
        """
        result: dict[str, Any] = {"node": "Position"}
        result["offset"] = self.offset
        result["line"] = self.line
        result["column"] = self.column
        return result
