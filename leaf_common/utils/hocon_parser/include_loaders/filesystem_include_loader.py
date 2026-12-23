from pathlib import Path
from typing import Self
from typing import Union

from leaf_common.utils.hocon_parser.interfaces.include_source import IncludeSource


class FilesystemIncludeLoader:
    """Read explicit UTF-8 includes beneath a configured root using canonical file identities."""

    def __init__(self: Self, root: Union[str, Path], relative_to_source: bool = True) -> None:
        """
        Select the allowed root and an explicit relative-name policy.

        :param self: This filesystem include loader.
        :param root: Base directory containing the include documents.
        :param relative_to_source: True for referring-file-relative names; False for root-relative names.
        :raises OSError: The root cannot be resolved or is not an existing directory.
        """
        given_root: Path = Path(root)
        self._root: Path = given_root.resolve(strict=True)
        if not self._root.is_dir():
            raise NotADirectoryError(f"Include root is not a directory: {self._root}")
        self._relative_to_source: bool = relative_to_source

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
        if not target:
            raise ValueError(f"Include target must be a relative filename: {target!r}")
        target_path: Path = Path(target)
        if target_path.is_absolute():
            raise ValueError(f"Include target must be a relative filename: {target!r}")
        base: Path = self._root
        source: Path
        if self._relative_to_source:
            source = Path(source_id)
            if not source.is_absolute():
                source = self._root / source
            base = source.parent
        candidate: Path = base / target
        path: Path = candidate.resolve()
        if not path.is_relative_to(self._root):
            raise ValueError(f"Include {target!r} from {source_id!r} resolves outside {self._root}")
        identity: str = str(path)
        text: str = path.read_text(encoding="utf-8")
        return IncludeSource(identity, text)
