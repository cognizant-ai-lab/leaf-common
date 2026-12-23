from __future__ import annotations

from typing import Any
from typing import Dict
from typing import List
from typing import Protocol
from typing import Self

from leaf_common.utils.hocon_parser.diagnostics import Span


class SyntaxNode(Protocol):
    """Define the structural interface used by syntax inspection and serialization."""

    def get_node_type(self: Self) -> str:
        """
        Identify this node through the syntax interface.

        :param self: Syntax node implementing this interface.
        :return: Stable node category used by compilation.
        """

    def get_children(self: Self) -> List[SyntaxNode]:
        """
        Return structural child nodes in source order.

        :param self: Syntax node implementing this interface.
        :return: Child nodes without keys or location metadata.
        """

    def get_span(self: Self) -> Span:
        """
        Return the source range of this node.

        :param self: Syntax node implementing this interface.
        :return: Source range with an exclusive end.
        """

    def get_inspection(self: Self) -> Dict[str, Any]:
        """
        Describe syntax facts and compatibility concerns.

        :param self: Syntax node implementing this interface.
        :return: Facts for includes, substitutions, or compatibility warnings.
        """

    def to_data(self: Self) -> Dict[str, Any]:
        """
        Serialize this node and its metadata.

        :param self: Syntax node implementing this interface.
        :return: JSON-compatible fields with node type tags.
        """
