from __future__ import annotations

from typing import Any
from typing import Dict
from typing import List
from typing import Self
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from leaf_common.utils.hocon_parser.diagnostics.position import Position
    from leaf_common.utils.hocon_parser.diagnostics.span import Span
    from leaf_common.utils.hocon_parser.interfaces.syntax_node import SyntaxNode


class Include:
    """Preserve an include target without reading the referenced document."""

    def __init__(self: Self, target: str, span: Span) -> None:
        """
        Constructor.

        :param target: Logical include name.
        :param span: Source range of this value.
        """
        self._target: str = target
        self._span: Span = span

    def get_target(self: Self) -> str:
        """
        Return logical include name.

        :param self: This immutable record.
        :return: Logical include name.
        """
        return self._target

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
        return "include"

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
        start: Position = self._span.get_start()
        line: int = start.get_line()
        facts: Dict[str, Any] = {"target": self._target, "line": line}
        return {"include": facts}

    def to_data(self: Self) -> Dict[str, Any]:
        """
        Serialize this record into JSON-compatible data.

        :param self: This immutable record.
        :return: Field values with an explicit node type tag.
        """
        result: Dict[str, Any] = {"node": "Include"}
        result["target"] = self._target
        result["span"] = self._span.to_data()
        return result
