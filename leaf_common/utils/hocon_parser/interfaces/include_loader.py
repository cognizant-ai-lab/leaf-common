from typing import Protocol
from typing import Self

from leaf_common.utils.hocon_parser.interfaces.include_source import IncludeSource


class IncludeLoader(Protocol):
    """Resolve an include name and its referring document into an explicitly loaded source."""

    def load(self: Self, target: str, source_id: str) -> IncludeSource:
        """
        Load an exact include name according to the adapter's path policy.

        :param self: Loader implementing this protocol.
        :param target: Decoded include name from the syntax tree.
        :param source_id: Identity of the document containing the include statement.
        :return: Text and a stable identity shared by aliases for the same resource.
        :raises OSError: The resource is missing or unreadable.
        :raises UnicodeError: Resource bytes cannot be decoded.
        :raises ValueError: The target violates the loader's naming policy.
        """
