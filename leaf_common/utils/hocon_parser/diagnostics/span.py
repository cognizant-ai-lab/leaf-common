from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Self

if TYPE_CHECKING:
    from leaf_common.utils.hocon_parser.diagnostics.position import Position


@dataclass(frozen=True, slots=True)
class Span:
    """Identify an inclusive start and exclusive end in one logical source."""

    source_id: str
    start: Position
    end: Position

    def get_source_id(self: Self) -> str:
        """
        Return logical source identifier.

        :param self: This immutable record.
        :return: Logical source identifier.
        """
        return self.source_id

    def get_start(self: Self) -> Position:
        """
        Return inclusive starting position.

        :param self: This immutable record.
        :return: Inclusive starting position.
        """
        return self.start

    def get_end(self: Self) -> Position:
        """
        Return exclusive ending position.

        :param self: This immutable record.
        :return: Exclusive ending position.
        """
        return self.end

    def to_data(self: Self) -> dict[str, Any]:
        """
        Serialize this record into JSON-compatible data.

        :param self: This immutable record.
        :return: Field values with an explicit node type tag.
        """
        result: dict[str, Any] = {"node": "Span"}
        result["source_id"] = self.source_id
        result["start"] = self.start.to_data()
        result["end"] = self.end.to_data()
        return result
