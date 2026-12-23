import os
from collections.abc import Mapping
from typing import Dict
from typing import List
from typing import Optional
from typing import Self

from leaf_common.utils.hocon_parser.interfaces.lookup_result import LookupResult


class EnvironmentSubstitutionProvider:
    """Snapshot explicitly selected environment values and return their literal strings."""

    def __init__(self: Self, environment: Optional[Mapping[str, str]] = None) -> None:
        """
        Copy a supplied environment or explicitly snapshot the process environment.

        :param self: This environment provider.
        :param environment: Environment mapping; None selects os.environ at construction time.
        """
        selected: Mapping[str, str] = os.environ
        if environment is not None:
            selected = environment
        self._environment: Dict[str, str] = dict(selected)

    def lookup(self: Self, path: List[str]) -> LookupResult:
        """
        Look up the exact dotted spelling of a substitution path.

        :param self: This environment provider.
        :param path: Literal path segments, joined with dots without case conversion.
        :return: Present string or an explicitly missing result.
        """
        name: str = ".".join(path)
        found: bool = name in self._environment
        value: Optional[str] = self._environment.get(name)
        return LookupResult(found, value)
