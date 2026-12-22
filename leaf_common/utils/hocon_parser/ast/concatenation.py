from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Self

if TYPE_CHECKING:
    from leaf_common.utils.hocon_parser.ast import Value
    from leaf_common.utils.hocon_parser.diagnostics.span import Span
    from leaf_common.utils.hocon_parser.interfaces.syntax_node import SyntaxNode


@dataclass(frozen=True, slots=True)
class Concatenation:
    """Preserve adjacent values and the exact text separating them."""

    parts: tuple[Value, ...]
    separators: tuple[str, ...]
    span: Span

    def get_parts(self: Self) -> tuple[Value, ...]:
        """
        Return adjacent syntax values.

        :param self: This immutable record.
        :return: Adjacent syntax values.
        """
        return self.parts

    def get_separators(self: Self) -> tuple[str, ...]:
        """
        Return exact text between adjacent values.

        :param self: This immutable record.
        :return: Exact text between adjacent values.
        """
        return self.separators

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
        return "concatenation"

    def get_children(self: Self) -> tuple[SyntaxNode, ...]:
        """
        Return structural children in source order.

        :param self: This immutable syntax node.
        :return: Child nodes, excluding keys and location metadata.
        """
        return self.parts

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
        result: dict[str, Any] = {"node": "Concatenation"}
        parts_data: list[dict[str, Any]] = []
        child: SyntaxNode
        # Preserve source order in serialized child values.
        for child in self.parts:
            parts_data.append(child.to_data())
        result["parts"] = parts_data
        result["separators"] = list(self.separators)
        result["span"] = self.span.to_data()
        return result
