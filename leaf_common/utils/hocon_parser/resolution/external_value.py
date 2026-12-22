import json
import math
from collections.abc import Mapping, Sequence
from typing import Any

from leaf_common.utils.hocon_parser.diagnostics import Span
from leaf_common.utils.hocon_parser.resolution.expression import Expression
from leaf_common.utils.hocon_parser.resolution.hocon_resolution_error import HoconResolutionError


# Exact built-in scalar types distinguish booleans from numbers and reject custom scalar subclasses.
class ExternalValue:  # pylint: disable=unidiomatic-typecheck
    """Validate provider data as JSON-compatible values without interpreting strings as source code."""

    @staticmethod
    def compile(value: Any, span: Span, ancestors: frozenset[int] = frozenset()) -> Expression:
        """
        Copy a provider value into expressions, rejecting cycles and unsupported types.

        :param value: Typed data returned by a substitution provider.
        :param span: Source location of the requesting substitution.
        :param ancestors: Collection identities on the current conversion path.
        :return: Independent expression preserving the provider's JSON value types.
        :raises HoconResolutionError: Data is cyclic, too deep, nonfinite, or not JSON-compatible.
        """
        if type(value) in (str, int, float, bool, type(None)):
            if type(value) is float and not math.isfinite(value):
                raise HoconResolutionError("Provider returns a nonfinite number", span)
            text: str = value if type(value) is str else json.dumps(value, ensure_ascii=False)
            return Expression("literal", (value, text, "external"), span)
        if id(value) in ancestors or len(ancestors) >= 128:
            raise HoconResolutionError("Provider returns cyclic or excessively nested data", span)
        ancestors = ancestors | {id(value)}
        if isinstance(value, Mapping):
            fields: dict[str, Expression] = {}
            name: str
            item: Any
            # Validate each mapping key before copying provider-owned data.
            for name, item in value.items():
                if type(name) is not str:
                    raise HoconResolutionError("Provider object keys must be strings", span)
                fields[name] = ExternalValue.compile(item, span, ancestors)
            return Expression("object", fields, span)
        if isinstance(value, Sequence) and type(value) not in (bytes, bytearray, memoryview):
            items: list[Expression] = []
            item: Any
            # Preserve array ordering without retaining mutable provider containers.
            for item in value:
                items.append(ExternalValue.compile(item, span, ancestors))
            return Expression("array", tuple(items), span)
        raise HoconResolutionError(f"Provider returns unsupported type {type(value).__name__}", span)
