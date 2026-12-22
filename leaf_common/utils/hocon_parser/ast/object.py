from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Self

if TYPE_CHECKING:
    from leaf_common.utils.hocon_parser.ast import Entry
    from leaf_common.utils.hocon_parser.diagnostics.span import Span
    from leaf_common.utils.hocon_parser.interfaces.syntax_node import SyntaxNode


@dataclass(frozen=True, slots=True)
class Object:
    """Preserve ordered assignments and includes, including duplicate keys."""

    entries: tuple[Entry, ...]
    braced: bool
    span: Span

    def get_entries(self: Self) -> tuple[Entry, ...]:
        """
        Return ordered assignments and includes.

        :param self: This immutable record.
        :return: Ordered assignments and includes.
        """
        return self.entries

    def get_braced(self: Self) -> bool:
        """
        Return whether explicit braces enclose the object.

        :param self: This immutable record.
        :return: Whether explicit braces enclose the object.
        """
        return self.braced

    def get_span(self: Self) -> Span:
        """
        Return source range of this value.

        :param self: This immutable record.
        :return: Source range of this value.
        """
        return self.span

    def get_node_type(self: Self) -> str:
        """
        Identify this node through the syntax interface.

        :param self: This immutable syntax node.
        :return: The stable node category used by compilation.
        """
        return "object"

    def get_children(self: Self) -> tuple[SyntaxNode, ...]:
        """
        Return structural children in source order.

        :param self: This immutable syntax node.
        :return: Child nodes, excluding keys and location metadata.
        """
        return self.entries

    def get_inspection(self: Self) -> dict[str, Any]:
        """
        Return syntax facts for inspection without resolving values.

        :param self: This immutable syntax node.
        :return: Include, substitution, or compatibility facts.
        """
        return {}

    def to_data(self: Self) -> dict[str, Any]:
        """
        Serialize this record into JSON-compatible data.

        :param self: This immutable record.
        :return: Field values with an explicit node type tag.
        """
        result: dict[str, Any] = {"node": "Object"}
        entries_data: list[dict[str, Any]] = []
        child: SyntaxNode
        # Preserve source order in serialized child values.
        for child in self.entries:
            entries_data.append(child.to_data())
        result["entries"] = entries_data
        result["braced"] = self.braced
        result["span"] = self.span.to_data()
        return result
