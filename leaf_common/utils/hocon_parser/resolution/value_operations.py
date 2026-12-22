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
        if newer.get_kind() != "object" or older.get_kind() != "object":
            return newer
        fields: dict[str, Expression] = dict(older.get_payload())
        name: str
        value: Expression
        # Retain lazy field history so sibling references can see the final merged object.
        for name, value in newer.get_payload().items():
            fields[name] = Expression.combine(fields.get(name), value)
        return ResolvedValue("object", fields)

    @staticmethod
    def _concatenate_scalar(values: list[ResolvedValue], separators: tuple[str, ...]) -> ResolvedValue:
        """
        Join scalar parts and keep the text between them.

        :param values: Resolved parts, including missing optional substitutions.
        :param separators: Original text between adjacent syntax parts.
        :return: Scalar value that holds the joined text.
        """
        pieces: list[str] = []
        index: int
        value: ResolvedValue
        # Scalar concatenation preserves even whitespace adjacent to omitted optional references.
        for index, value in enumerate(values):
            if index:
                pieces.append(separators[index - 1])
            pieces.append("" if value.is_missing() else value.get_text())
        text: str = "".join(pieces)
        return ResolvedValue("scalar", text, text)

    @staticmethod
    def concatenate(values: list[ResolvedValue], separators: tuple[str, ...], span: Span) -> ResolvedValue:
        """
        Join arrays, merge objects, or join scalar text while preserving its separators.

        :param values: Resolved parts, including missing optional substitutions.
        :param separators: Original text between adjacent syntax parts.
        :param span: Source location of the concatenation.
        :return: Concatenated value, or missing when every part is missing.
        :raises HoconResolutionError: Scalar, object, and array categories are mixed.
        """
        category: str | None = None
        value: ResolvedValue
        # Missing references contribute the identity element of the surviving value category.
        for value in values:
            if not value.is_missing():
                if category is not None and category != value.get_kind():
                    raise HoconResolutionError("Cannot concatenate scalar, object, and array values together", span)
                category = value.get_kind()
        if category is None:
            return ResolvedValue("missing")
        if category == "scalar":
            return ValueOperations._concatenate_scalar(values, separators)
        combined = ResolvedValue(category, {} if category == "object" else ())
        # Collection concatenation ignores unquoted separator whitespace.
        for value in values:
            if value.is_missing():
                continue
            if category == "object":
                combined = ValueOperations.merge(combined, value)
            else:
                combined = ResolvedValue("array", combined.get_payload() + value.get_payload())
        return combined
