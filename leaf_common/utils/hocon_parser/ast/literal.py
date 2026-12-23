from __future__ import annotations

from typing import Any
from typing import Dict
from typing import List
from typing import Optional
from typing import Self
from typing import TYPE_CHECKING
from typing import Union

if TYPE_CHECKING:
    from leaf_common.utils.hocon_parser.diagnostics.span import Span
    from leaf_common.utils.hocon_parser.interfaces.syntax_node import SyntaxNode


class Literal:
    """Store a decoded primitive with its original spelling and source location."""

    def __init__(self: Self, value: Optional[Union[str, int, float, bool]], style: str, raw: str, span: Span) -> None:
        """
        Constructor.

        :param value: Decoded token or primitive value.
        :param style: Lexical spelling category.
        :param raw: Original source spelling.
        :param span: Source range of this value.
        """
        self._value: Optional[Union[str, int, float, bool]] = value
        self._style: str = style
        self._raw: str = raw
        self._span: Span = span

    def get_value(self: Self) -> Optional[Union[str, int, float, bool]]:
        """
        Return decoded token or primitive value.

        :param self: This immutable record.
        :return: Decoded token or primitive value.
        """
        return self._value

    def get_style(self: Self) -> str:
        """
        Return lexical spelling category.

        :param self: This immutable record.
        :return: Lexical spelling category.
        """
        return self._style

    def get_raw(self: Self) -> str:
        """
        Return original source spelling.

        :param self: This immutable record.
        :return: Original source spelling.
        """
        return self._raw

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
        return "literal"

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
        if self._style == "bare" and self._value in ("True", "False"):
            spelling: str = str(self._value)
            suggestion: str = spelling.lower()
            message: str = f"{spelling} is an unquoted string here; use {suggestion} for a boolean."
            return {"code": "capitalized_boolean", "message": message}
        return {}

    def to_data(self: Self) -> Dict[str, Any]:
        """
        Serialize this record into JSON-compatible data.

        :param self: This immutable record.
        :return: Field values with an explicit node type tag.
        """
        result: Dict[str, Any] = {"node": "Literal"}
        result["value"] = self._value
        result["style"] = self._style
        result["raw"] = self._raw
        result["span"] = self._span.to_data()
        return result
