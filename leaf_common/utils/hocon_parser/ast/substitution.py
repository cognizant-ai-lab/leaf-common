from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Self

if TYPE_CHECKING:
    from leaf_common.utils.hocon_parser.diagnostics.span import Span
    from leaf_common.utils.hocon_parser.interfaces.syntax_node import SyntaxNode


@dataclass(frozen=True, slots=True)
class Substitution:
    """Preserve a reference path and optionality without looking up its value."""

    path: tuple[str, ...]
    optional: bool
    span: Span

    def get_path(self: Self) -> tuple[str, ...]:
        """
        Return ordered reference path segments.

        :param self: This immutable record.
        :return: Ordered reference path segments.
        """
        return self.path

    def get_optional(self: Self) -> bool:
        """
        Return whether a missing reference is optional.

        :param self: This immutable record.
        :return: Whether a missing reference is optional.
        """
        return self.optional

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
        return "substitution"

    def get_children(self: Self) -> tuple[SyntaxNode, ...]:
        """
        Return structural children in source order.

        :param self: This immutable syntax node.
        :return: Child nodes, excluding keys and location metadata.
        """
        return ()

    def get_inspection(self: Self) -> dict[str, Any]:
        """
        Return syntax facts for inspection without resolving values.

        :param self: This immutable syntax node.
        :return: Include, substitution, or compatibility facts.
        """
        return {"optional": self.optional, "dotted": len(self.path) > 1}

    def to_data(self: Self) -> dict[str, Any]:
        """
        Serialize this record into JSON-compatible data.

        :param self: This immutable record.
        :return: Field values with an explicit node type tag.
        """
        result: dict[str, Any] = {"node": "Substitution"}
        result["path"] = list(self.path)
        result["optional"] = self.optional
        result["span"] = self.span.to_data()
        return result
