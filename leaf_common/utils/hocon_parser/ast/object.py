from __future__ import annotations

from typing import Any
from typing import Dict
from typing import List
from typing import Self
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from leaf_common.utils.hocon_parser.ast import Entry
    from leaf_common.utils.hocon_parser.diagnostics.span import Span
    from leaf_common.utils.hocon_parser.interfaces.syntax_node import SyntaxNode


class Object:
    """Preserve ordered assignments and includes, including duplicate keys."""

    def __init__(self: Self, entries: List[Entry], braced: bool, span: Span) -> None:
        """
        Constructor.

        :param entries: Ordered assignments and includes.
        :param braced: Whether explicit braces enclose the object.
        :param span: Source range of this value.
        """
        self._entries: List[Entry] = entries
        self._braced: bool = braced
        self._span: Span = span

    def get_entries(self: Self) -> List[Entry]:
        """
        Return ordered assignments and includes.

        :param self: This immutable record.
        :return: Ordered assignments and includes.
        """
        return self._entries

    def get_braced(self: Self) -> bool:
        """
        Return whether explicit braces enclose the object.

        :param self: This immutable record.
        :return: Whether explicit braces enclose the object.
        """
        return self._braced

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
        return "object"

    def get_children(self: Self) -> List[SyntaxNode]:
        """
        Return structural children in source order.

        :param self: This immutable syntax node.
        :return: Child nodes, excluding keys and location metadata.
        """
        children: List[SyntaxNode] = list(self._entries)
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
        result: Dict[str, Any] = {"node": "Object"}
        entries_data: List[Dict[str, Any]] = []
        child: SyntaxNode
        child_data: Dict[str, Any]
        # Preserve source order in serialized child values.
        for child in self._entries:
            child_data = child.to_data()
            entries_data.append(child_data)
        result["entries"] = entries_data
        result["braced"] = self._braced
        result["span"] = self._span.to_data()
        return result
