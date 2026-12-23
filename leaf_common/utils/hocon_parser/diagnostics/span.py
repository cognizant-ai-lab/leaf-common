from __future__ import annotations

from typing import Any
from typing import Dict
from typing import Self
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from leaf_common.utils.hocon_parser.diagnostics.position import Position


class Span:
    """Identify an inclusive start and exclusive end in one logical source."""

    def __init__(self: Self, source_id: str, start: Position, end: Position) -> None:
        """
        Constructor.

        :param source_id: Logical source identifier.
        :param start: Inclusive starting position.
        :param end: Exclusive ending position.
        """
        self._source_id: str = source_id
        self._start: Position = start
        self._end: Position = end

    def get_source_id(self: Self) -> str:
        """
        Return logical source identifier.

        :param self: This immutable record.
        :return: Logical source identifier.
        """
        return self._source_id

    def get_start(self: Self) -> Position:
        """
        Return inclusive starting position.

        :param self: This immutable record.
        :return: Inclusive starting position.
        """
        return self._start

    def get_end(self: Self) -> Position:
        """
        Return exclusive ending position.

        :param self: This immutable record.
        :return: Exclusive ending position.
        """
        return self._end

    def to_data(self: Self) -> Dict[str, Any]:
        """
        Serialize this record into JSON-compatible data.

        :param self: This immutable record.
        :return: Field values with an explicit node type tag.
        """
        result: Dict[str, Any] = {"node": "Span"}
        result["source_id"] = self._source_id
        result["start"] = self._start.to_data()
        result["end"] = self._end.to_data()
        return result
