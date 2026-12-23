from __future__ import annotations

from typing import Any
from typing import Dict
from typing import Self


class Position:
    """Store a character offset and one-based line and column coordinates."""

    def __init__(self: Self, offset: int, line: int, column: int) -> None:
        """
        Constructor.

        :param offset: Zero-based Unicode character offset.
        :param line: One-based line number.
        :param column: One-based character column.
        """
        self._offset: int = offset
        self._line: int = line
        self._column: int = column

    def get_offset(self: Self) -> int:
        """
        Return zero-based Unicode character offset.

        :param self: This immutable record.
        :return: Zero-based Unicode character offset.
        """
        return self._offset

    def get_line(self: Self) -> int:
        """
        Return one-based line number.

        :param self: This immutable record.
        :return: One-based line number.
        """
        return self._line

    def get_column(self: Self) -> int:
        """
        Return one-based character column.

        :param self: This immutable record.
        :return: One-based character column.
        """
        return self._column

    def to_data(self: Self) -> Dict[str, Any]:
        """
        Serialize this record into JSON-compatible data.

        :param self: This immutable record.
        :return: Field values with an explicit node type tag.
        """
        result: Dict[str, Any] = {"node": "Position"}
        result["offset"] = self._offset
        result["line"] = self._line
        result["column"] = self._column
        return result
