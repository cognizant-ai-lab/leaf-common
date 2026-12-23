from collections.abc import Mapping
from copy import deepcopy
from typing import Any
from typing import Dict
from typing import List
from typing import Self

from leaf_common.utils.hocon_parser.interfaces.lookup_result import LookupResult


class MappingSubstitutionProvider:
    """Supply typed fallback values from a private snapshot of a nested mapping."""

    def __init__(self: Self, values: Mapping[str, Any]) -> None:
        """
        Copy the supplied values without consulting external sources.

        :param self: This mapping provider.
        :param values: Nested JSON-compatible configuration values.
        """
        snapshot: Dict[str, Any] = dict(values)
        self._values: Dict[str, Any] = deepcopy(snapshot)

    def lookup(self: Self, path: List[str]) -> LookupResult:
        """
        Traverse object keys without treating numeric segments as array indices.

        :param self: This mapping provider.
        :param path: Literal object-key segments.
        :return: A copied typed value or an explicitly missing result.
        """
        value: Any = self._values
        segment: str
        # Traverse mappings only so an array index is never inferred from a path segment.
        for segment in path:
            if not isinstance(value, Mapping) or segment not in value:
                return LookupResult(False)
            value = value.get(segment)
        found: bool = bool(path)
        copied: Any = deepcopy(value)
        return LookupResult(found, copied)
