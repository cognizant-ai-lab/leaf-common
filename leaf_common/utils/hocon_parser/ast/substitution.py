from __future__ import annotations

from typing import Any
from typing import Dict
from typing import List
from typing import Self
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from leaf_common.utils.hocon_parser.diagnostics.span import Span
    from leaf_common.utils.hocon_parser.interfaces.syntax_node import SyntaxNode


class Substitution:
    """Preserve a reference path and optionality without looking up its value."""

    def __init__(self: Self, path: List[str], optional: bool, span: Span) -> None:
        """
        Constructor.

        :param path: Ordered reference path segments.
        :param optional: Whether a missing reference is optional.
        :param span: Source range of this value.
        """
        self._path: List[str] = path
        self._optional: bool = optional
        self._span: Span = span

    def get_path(self: Self) -> List[str]:
        """
        Return ordered reference path segments.

        :param self: This immutable record.
        :return: Ordered reference path segments.
        """
        return self._path

    def get_optional(self: Self) -> bool:
        """
        Return whether a missing reference is optional.

        :param self: This immutable record.
        :return: Whether a missing reference is optional.
        """
        return self._optional

    def get_span(self: Self) -> Span:
        """
        Return source range of this value.

        :param self: This immutable record.
        :return: Source range of this value.
        """
        return self._span

    def get_node_type(self: Self) -> str:
        """
        Identify this node through the syntax interface.

        :param self: This immutable syntax node.
        :return: The stable node category used by compilation.
        """
        return "substitution"

    def get_children(self: Self) -> List[SyntaxNode]:
        """
        Return structural children in source order.

        :param self: This immutable syntax node.
        :return: Child nodes, excluding keys and location metadata.
        """
        return []

    def get_inspection(self: Self) -> Dict[str, Any]:
        """
        Return syntax facts for inspection without resolving values.

        :param self: This immutable syntax node.
        :return: Include, substitution, or compatibility facts.
        """
        return {"optional": self._optional, "dotted": len(self._path) > 1}

    def to_data(self: Self) -> Dict[str, Any]:
        """
        Serialize this record into JSON-compatible data.

        :param self: This immutable record.
        :return: Field values with an explicit node type tag.
        """
        result: Dict[str, Any] = {"node": "Substitution"}
        result["path"] = list(self._path)
        result["optional"] = self._optional
        result["span"] = self._span.to_data()
        return result
