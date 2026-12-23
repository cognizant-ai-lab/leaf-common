from __future__ import annotations

from typing import Any
from typing import Dict
from typing import List
from typing import Self
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from leaf_common.utils.hocon_parser.ast import Value
    from leaf_common.utils.hocon_parser.ast.key import Key
    from leaf_common.utils.hocon_parser.diagnostics.span import Span
    from leaf_common.utils.hocon_parser.interfaces.syntax_node import SyntaxNode


class Assignment:
    """Preserve one field assignment without merging duplicate keys."""

    def __init__(self: Self, key: Key, operator: str, value: Value, span: Span) -> None:
        """
        Constructor.

        :param key: Literal assignment key.
        :param operator: Assignment operator spelling.
        :param value: Decoded token or primitive value.
        :param span: Source range of this value.
        """
        self._key: Key = key
        self._operator: str = operator
        self._value: Value = value
        self._span: Span = span

    def get_key(self: Self) -> Key:
        """
        Return literal assignment key.

        :param self: This immutable record.
        :return: Literal assignment key.
        """
        return self._key

    def get_operator(self: Self) -> str:
        """
        Return assignment operator spelling.

        :param self: This immutable record.
        :return: Assignment operator spelling.
        """
        return self._operator

    def get_value(self: Self) -> Value:
        """
        Return decoded token or primitive value.

        :param self: This immutable record.
        :return: Decoded token or primitive value.
        """
        return self._value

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
        return "assignment"

    def get_children(self: Self) -> List[SyntaxNode]:
        """
        Return structural children in source order.

        :param self: This immutable syntax node.
        :return: Child nodes, excluding keys and location metadata.
        """
        return [self._value]

    def get_inspection(self: Self) -> Dict[str, Any]:
        """
        Return syntax facts for inspection without resolving values.

        :param self: This immutable syntax node.
        :return: Include, substitution, or compatibility facts.
        """
        if self._operator == "+=":
            return {
                "code": "append_requires_resolution",
                "message": "+= is preserved for the resolver. Standard HOCON appends to arrays, not strings.",
            }
        return {}

    def to_data(self: Self) -> Dict[str, Any]:
        """
        Serialize this record into JSON-compatible data.

        :param self: This immutable record.
        :return: Field values with an explicit node type tag.
        """
        result: Dict[str, Any] = {"node": "Assignment"}
        result["key"] = self._key.to_data()
        result["operator"] = self._operator
        result["value"] = self._value.to_data()
        result["span"] = self._span.to_data()
        return result
