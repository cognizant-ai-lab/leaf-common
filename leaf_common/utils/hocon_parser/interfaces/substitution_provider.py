from typing import List
from typing import Protocol
from typing import Self

from leaf_common.utils.hocon_parser.interfaces.lookup_result import LookupResult


class SubstitutionProvider(Protocol):
    """Supply external fallback values after configuration lookup finds no value."""

    def lookup(self: Self, path: List[str]) -> LookupResult:
        """
        Look up a path without parsing or recursively resolving its returned value.

        :param self: Provider implementing this protocol.
        :param path: Nonempty tuple of literal path segments from the substitution.
        :return: Missing result or a present JSON-compatible value, including None.
        :raises OSError: An external source cannot be accessed.
        :raises ValueError: The provider rejects the requested path or source data.
        """
