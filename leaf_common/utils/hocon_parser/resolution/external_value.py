import json
import math
from collections.abc import Mapping, Sequence
from typing import Any
from typing import Dict
from typing import FrozenSet
from typing import List
from typing import Tuple

from leaf_common.utils.hocon_parser.diagnostics import Span
from leaf_common.utils.hocon_parser.resolution.expression import Expression
from leaf_common.utils.hocon_parser.resolution.hocon_resolution_error import HoconResolutionError


# Exact built-in scalar types distinguish booleans from numbers and reject custom scalar subclasses.
class ExternalValue:  # pylint: disable=unidiomatic-typecheck
    """Validate provider data as JSON-compatible values without interpreting strings as source code."""

    @staticmethod
    def scalar(value: Any, value_type: type, span: Span) -> Expression:
        """
        Copy one provider scalar and keep its original spelling for concatenation.

        :param value: Scalar value returned by a substitution provider.
        :param value_type: Exact built-in type of the value.
        :param span: Source location of the requesting substitution.
        :return: Literal expression holding the value and its text.
        :raises HoconResolutionError: The value is a nonfinite number.
        """
        if value_type is float and not math.isfinite(value):
            raise HoconResolutionError("Provider returns a nonfinite number", span)
        text: str
        if value_type is str:
            text = value
        else:
            text = json.dumps(value, ensure_ascii=False)
        literal: Tuple[Any, str, str] = (value, text, "external")
        return Expression("literal", literal, span)

    @staticmethod
    def compile(value: Any, span: Span, ancestors: FrozenSet[int] = frozenset()) -> Expression:
        """
        Copy a provider value into expressions, rejecting cycles and unsupported types.

        :param value: Typed data returned by a substitution provider.
        :param span: Source location of the requesting substitution.
        :param ancestors: Collection identities on the current conversion path.
        :return: Independent expression preserving the provider's JSON value types.
        :raises HoconResolutionError: Data is cyclic, too deep, nonfinite, or not JSON-compatible.
        """
        value_type: type = type(value)
        none_type: type = type(None)
        if value_type in (str, int, float, bool, none_type):
            return ExternalValue.scalar(value, value_type, span)
        identity: int = id(value)
        if identity in ancestors or len(ancestors) >= 128:
            raise HoconResolutionError("Provider returns cyclic or excessively nested data", span)
        ancestors = ancestors | {identity}
        item: Any
        child: Expression
        if isinstance(value, Mapping):
            fields: Dict[str, Expression] = {}
            name: str
            name_type: type
            # Validate each mapping key before copying provider-owned data.
            for name, item in value.items():
                name_type = type(name)
                if name_type is not str:
                    raise HoconResolutionError("Provider object keys must be strings", span)
                child = ExternalValue.compile(item, span, ancestors)
                fields[name] = child
            return Expression("object", fields, span)
        if isinstance(value, Sequence) and type(value) not in (bytes, bytearray, memoryview):
            items: List[Expression] = []
            # Preserve array ordering without retaining mutable provider containers.
            for item in value:
                child = ExternalValue.compile(item, span, ancestors)
                items.append(child)
            ordered: List[Expression] = list(items)
            return Expression("array", ordered, span)
        type_name: str = value_type.__name__
        raise HoconResolutionError(f"Provider returns unsupported type {type_name}", span)
