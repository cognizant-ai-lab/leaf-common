from collections.abc import Sequence
from typing import List
from typing import Self

from leaf_common.utils.hocon_parser.interfaces.include_loader import IncludeLoader
from leaf_common.utils.hocon_parser.interfaces.include_source import IncludeSource


class FallbackIncludeLoader:
    """Try explicitly ordered loaders, falling back only when a document does not exist."""

    def __init__(self: Self, loaders: Sequence[IncludeLoader]) -> None:
        """
        Retain an immutable sequence of include search policies.

        :param self: This composed loader.
        :param loaders: Ordered loaders, such as document-relative then repository-root filesystem lookup.
        :raises ValueError: No loaders are provided.
        """
        if not loaders:
            raise ValueError("At least one include loader is required")
        self._loaders: List[IncludeLoader] = list(loaders)

    def load(self: Self, target: str, source_id: str) -> IncludeSource:
        """
        Load the first existing resource without hiding permission, decoding, or policy errors.

        :param self: This composed loader.
        :param target: Exact decoded include name.
        :param source_id: Identity of the referring document.
        :return: First successfully loaded source.
        :raises FileNotFoundError: No configured loader finds the resource; all failures appear in the message.
        :raises OSError: A resource exists but cannot be read.
        :raises UnicodeError: A resource cannot be decoded.
        :raises ValueError: A loader rejects the requested name.
        """
        failures: List[str] = []
        loader: IncludeLoader
        failure: str
        # Fallback is limited to absence; an unreadable existing source must remain an error.
        for loader in self._loaders:
            try:
                return loader.load(target, source_id)
            except FileNotFoundError as exc:
                failure = str(exc)
                failures.append(failure)
        reasons: str = "; ".join(failures)
        raise FileNotFoundError(f"Include {target!r} from {source_id!r} is unavailable: {reasons}")
