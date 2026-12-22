import posixpath
from collections.abc import Mapping
from typing import Self

from leaf_common.utils.hocon_parser.interfaces.include_source import IncludeSource


class MappingIncludeLoader:
    """Load exact UTF-8-text equivalents from a mapping of canonical logical POSIX names."""

    def __init__(self: Self, sources: Mapping[str, str], relative_to_source: bool = True) -> None:
        """
        Snapshot logical sources and select how relative include names are interpreted.

        :param self: This in-memory include loader.
        :param sources: Canonical relative POSIX names mapped to source text.
        :param relative_to_source: True for document-relative names; False for mapping-root names.
        :raises ValueError: Source names are empty, absolute, noncanonical, or escape the logical root.
        """
        self._sources: dict[str, str] = dict(sources)
        self._relative_to_source = relative_to_source
        name: str
        # Canonical keys make equivalent include spellings share the same cycle identity.
        for name in self._sources:
            if not name or name in (".", "..") or posixpath.normpath(name) != name or name.startswith(("/", "../")):
                raise ValueError(f"Include source name must be a canonical relative path: {name!r}")

    def load(self: Self, target: str, source_id: str) -> IncludeSource:
        """
        Resolve an exact logical name without touching the filesystem.

        :param self: This in-memory include loader.
        :param target: Include name, with no extension guessing.
        :param source_id: Referring document's logical POSIX name.
        :return: Included text with its normalized logical identity.
        :raises FileNotFoundError: The normalized include name is absent.
        :raises ValueError: The target is absolute or escapes the logical root.
        """
        base: str = posixpath.dirname(source_id) if self._relative_to_source else ""
        name: str = posixpath.normpath(posixpath.join(base, target))
        if not target or target.startswith("/") or name in (".", "..") or name.startswith(("/", "../")):
            raise ValueError(f"Include target escapes the logical root: {target!r} from {source_id!r}")
        if name not in self._sources:
            raise FileNotFoundError(f"Include {target!r} from {source_id!r} resolves to missing source {name!r}")
        return IncludeSource(name, self._sources.get(name, ""))
