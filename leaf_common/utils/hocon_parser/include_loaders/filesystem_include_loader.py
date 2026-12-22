from pathlib import Path
from typing import Self

from leaf_common.utils.hocon_parser.interfaces.include_source import IncludeSource


class FilesystemIncludeLoader:
    """Read explicit UTF-8 includes beneath a configured root using canonical file identities."""

    def __init__(self: Self, root: str | Path, relative_to_source: bool = True) -> None:
        """
        Select the allowed root and an explicit relative-name policy.

        :param self: This filesystem include loader.
        :param root: Base directory containing the include documents.
        :param relative_to_source: True for referring-file-relative names; False for root-relative names.
        :raises OSError: The root cannot be resolved or is not an existing directory.
        """
        self._root: Path = Path(root).resolve(strict=True)
        if not self._root.is_dir():
            raise NotADirectoryError(f"Include root is not a directory: {self._root}")
        self._relative_to_source = relative_to_source

    def load(self: Self, target: str, source_id: str) -> IncludeSource:
        """
        Read an exact path beneath the root without searching extensions or URLs.

        :param self: This filesystem include loader.
        :param target: Relative include filename.
        :param source_id: Absolute file identity or root-relative referring document name.
        :return: UTF-8 text with an absolute canonical file identity.
        :raises OSError: The file is missing, unreadable, or cannot be resolved.
        :raises UnicodeError: The file is not valid UTF-8.
        :raises ValueError: The target is absolute or resolves outside the configured root.
        """
        if not target or Path(target).is_absolute():
            raise ValueError(f"Include target must be a relative filename: {target!r}")
        base: Path = self._root
        if self._relative_to_source:
            source: Path = Path(source_id)
            if not source.is_absolute():
                source = self._root / source
            base = source.parent
        path: Path = (base / target).resolve()
        if not path.is_relative_to(self._root):
            raise ValueError(f"Include {target!r} from {source_id!r} resolves outside {self._root}")
        return IncludeSource(str(path), path.read_text(encoding="utf-8"))
