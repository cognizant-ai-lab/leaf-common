from typing import Any
from typing import Dict
from typing import List
from typing import Optional

from leaf_common.utils.hocon_parser.diagnostics import Span
from leaf_common.utils.hocon_parser.resolution.expression import Expression
from leaf_common.utils.hocon_parser.resolution.hocon_resolution_error import HoconResolutionError
from leaf_common.utils.hocon_parser.resolution.resolved_value import ResolvedValue


class ValueOperations:
    """Combine values while keeping object fields and array elements unevaluated until needed."""

    @staticmethod
    def merge(older: ResolvedValue, newer: ResolvedValue) -> ResolvedValue:
        """
        Use the later value, merging fields recursively when both values are objects.

        :param older: Previous resolved value.
        :param newer: Later resolved value, possibly an absent optional reference.
        :return: Combined value with any merged object fields left as deferred expressions.
        """
        if newer.is_missing():
            return older
        newer_kind: str = newer.get_kind()
        older_kind: str = older.get_kind()
        if newer_kind != "object" or older_kind != "object":
            return newer
        older_fields: Dict[str, Expression] = older.get_payload()
        fields: Dict[str, Expression] = dict(older_fields)
        newer_fields: Dict[str, Expression] = newer.get_payload()
        name: str
        value: Expression
        previous: Optional[Expression]
        combined: Expression
        # Retain lazy field history so sibling references can see the final merged object.
        for name, value in newer_fields.items():
            previous = fields.get(name)
            combined = Expression.combine(previous, value)
            fields[name] = combined
        return ResolvedValue("object", fields)

    @staticmethod
    def _concatenate_scalar(values: List[ResolvedValue], separators: List[str]) -> ResolvedValue:
        """
        Join scalar parts and keep the text between them.

        :param values: Resolved parts, including missing optional substitutions.
        :param separators: Original text between adjacent syntax parts.
        :return: Scalar value that holds the joined text.
        """
        pieces: List[str] = []
        index: int
        value: ResolvedValue
        piece: str
        # Scalar concatenation preserves even whitespace adjacent to omitted optional references.
        for index, value in enumerate(values):
            if index:
                pieces.append(separators[index - 1])
            piece = ""
            if not value.is_missing():
                piece = value.get_text()
            pieces.append(piece)
        text: str = "".join(pieces)
        return ResolvedValue("scalar", text, text)

    @staticmethod
    def concatenate(values: List[ResolvedValue], separators: List[str], span: Span) -> ResolvedValue:
        """
        Join arrays, merge objects, or join scalar text while preserving its separators.

        :param values: Resolved parts, including missing optional substitutions.
        :param separators: Original text between adjacent syntax parts.
        :param span: Source location of the concatenation.
        :return: Concatenated value, or missing when every part is missing.
        :raises HoconResolutionError: Scalar, object, and array categories are mixed.
        """
        category: Optional[str] = None
        value: ResolvedValue
        kind: str
        # Missing references contribute the identity element of the surviving value category.
        for value in values:
            if not value.is_missing():
                kind = value.get_kind()
                if category is not None and category != kind:
                    raise HoconResolutionError("Cannot concatenate scalar, object, and array values together", span)
                category = kind
        if category is None:
            return ResolvedValue("missing")
        if category == "scalar":
            return ValueOperations._concatenate_scalar(values, separators)
        empty: Any = []
        if category == "object":
            empty = {}
        combined: ResolvedValue = ResolvedValue(category, empty)
        elements: List[Expression]
        extra: List[Expression]
        # Collection concatenation ignores unquoted separator whitespace.
        for value in values:
            if value.is_missing():
                continue
            if category == "object":
                combined = ValueOperations.merge(combined, value)
            else:
                elements = combined.get_payload()
                extra = value.get_payload()
                combined = ResolvedValue("array", elements + extra)
        return combined
