import os
from collections.abc import Mapping
from typing import Self

from leaf_common.utils.hocon_parser.interfaces.lookup_result import LookupResult


class EnvironmentSubstitutionProvider:
    """Snapshot explicitly selected environment values and return their literal strings."""

    def __init__(self: Self, environment: Mapping[str, str] | None = None) -> None:
        """
        Copy a supplied environment or explicitly snapshot the process environment.

        :param self: This environment provider.
        :param environment: Environment mapping; None selects os.environ at construction time.
        """
        self._environment: dict[str, str] = dict(os.environ if environment is None else environment)

    def lookup(self: Self, path: tuple[str, ...]) -> LookupResult:
        """
        Look up the exact dotted spelling of a substitution path.

        :param self: This environment provider.
        :param path: Literal path segments, joined with dots without case conversion.
        :return: Present string or an explicitly missing result.
        """
        name: str = ".".join(path)
        return LookupResult(name in self._environment, self._environment.get(name))
