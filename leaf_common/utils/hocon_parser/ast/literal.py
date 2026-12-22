from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Self

if TYPE_CHECKING:
    from leaf_common.utils.hocon_parser.diagnostics.span import Span
    from leaf_common.utils.hocon_parser.interfaces.syntax_node import SyntaxNode


@dataclass(frozen=True, slots=True)
class Literal:
    """Store a decoded primitive with its original spelling and source location."""

    value: str | int | float | bool | None
    style: str
    raw: str
    span: Span

    def get_value(self: Self) -> str | int | float | bool | None:
        """
        Return decoded token or primitive value.

        :param self: This immutable record.
        :return: Decoded token or primitive value.
        """
        return self.value

    def get_style(self: Self) -> str:
        """
        Return lexical spelling category.

        :param self: This immutable record.
        :return: Lexical spelling category.
        """
        return self.style

    def get_raw(self: Self) -> str:
        """
        Return original source spelling.

        :param self: This immutable record.
        :return: Original source spelling.
        """
        return self.raw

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
        return "literal"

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
        if self.style == "bare" and self.value in ("True", "False"):
            return {
                "code": "capitalized_boolean",
                "message": f"{self.value} is an unquoted string here; use {str(self.value).lower()} for a boolean.",
            }
        return {}

    def to_data(self: Self) -> dict[str, Any]:
        """
        Serialize this record into JSON-compatible data.

        :param self: This immutable record.
        :return: Field values with an explicit node type tag.
        """
        result: dict[str, Any] = {"node": "Literal"}
        result["value"] = self.value
        result["style"] = self.style
        result["raw"] = self.raw
        result["span"] = self.span.to_data()
        return result
