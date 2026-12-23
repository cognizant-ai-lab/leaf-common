from __future__ import annotations

from typing import Any
from typing import Dict
from typing import List
from typing import Self
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from leaf_common.utils.hocon_parser.ast import Value
    from leaf_common.utils.hocon_parser.diagnostics.span import Span
    from leaf_common.utils.hocon_parser.interfaces.syntax_node import SyntaxNode


class Array:
    """Preserve ordered array elements and their enclosing source location."""

    def __init__(self: Self, elements: List[Value], span: Span) -> None:
        """
        Constructor.

        :param elements: Ordered array values.
        :param span: Source range of this value.
        """
        self._elements: List[Value] = elements
        self._span: Span = span

    def get_elements(self: Self) -> List[Value]:
        """
        Return ordered array values.

        :param self: This immutable record.
        :return: Ordered array values.
        """
        return self._elements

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
        return "array"

    def get_children(self: Self) -> List[SyntaxNode]:
        """
        Return structural children in source order.

        :param self: This immutable syntax node.
        :return: Child nodes, excluding keys and location metadata.
        """
        children: List[SyntaxNode] = list(self._elements)
        return children

    def get_inspection(self: Self) -> Dict[str, Any]:
        """
        Return syntax facts for inspection without resolving values.

        :param self: This immutable syntax node.
        :return: Include, substitution, or compatibility facts.
        """
        return {}

    def to_data(self: Self) -> Dict[str, Any]:
        """
        Serialize this record into JSON-compatible data.

        :param self: This immutable record.
        :return: Field values with an explicit node type tag.
        """
        result: Dict[str, Any] = {"node": "Array"}
        elements_data: List[Dict[str, Any]] = []
        child: SyntaxNode
        child_data: Dict[str, Any]
        # Preserve source order in serialized child values.
        for child in self._elements:
            child_data = child.to_data()
            elements_data.append(child_data)
        result["elements"] = elements_data
        result["span"] = self._span.to_data()
        return result
