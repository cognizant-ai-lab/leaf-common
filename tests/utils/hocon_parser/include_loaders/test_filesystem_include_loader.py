import tempfile
import unittest
from pathlib import Path
from typing import Any
from typing import Dict
from typing import List
from typing import Self
from unittest.mock import patch

from leaf_common.utils.hocon_parser import Resolver
from leaf_common.utils.hocon_parser.include_loaders.filesystem_include_loader import FilesystemIncludeLoader
from leaf_common.utils.hocon_parser.interfaces.include_source import IncludeSource


class TestFilesystemIncludeLoader(unittest.TestCase):
    """Verify explicit UTF-8 loading, name policies, canonical identities, and failure propagation."""

    def test_relative_and_root_lookup_policies(self: Self) -> None:
        """
        Verify relative and root lookup policies.

        :param self: This test case.
        """
        root: Path
        sub: Path
        root_file: Path
        sub_file: Path
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sub = root / "sub"
            sub.mkdir()
            root_file = root / "x"
            root_file.write_text("value=root", encoding="utf-8")
            sub_file = root / "sub/x"
            sub_file.write_text("value=relative", encoding="utf-8")
            relative_loader: FilesystemIncludeLoader = FilesystemIncludeLoader(root)
            relative: IncludeSource = relative_loader.load("x", "sub/main")
            self.assertEqual(relative.get_text(), "value=relative")
            root_loader: FilesystemIncludeLoader = FilesystemIncludeLoader(root, False)
            from_root: IncludeSource = root_loader.load("x", "sub/main")
            self.assertEqual(from_root.get_text(), "value=root")

    def test_nested_includes_and_canonical_aliases(self: Self) -> None:
        """
        Verify nested includes and canonical aliases.

        :param self: This test case.
        """
        root: Path
        sub: Path
        nested_file: Path
        base_file: Path
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sub = root / "sub"
            sub.mkdir()
            nested_file = root / "sub/a"
            nested_file.write_text('include "../b"\na=${b}', encoding="utf-8")
            base_file = root / "b"
            base_file.write_text("b=2", encoding="utf-8")
            loader: FilesystemIncludeLoader = FilesystemIncludeLoader(root)
            resolver: Resolver = Resolver(loader)
            value: Dict[str, Any] = resolver.loads('include "sub/a"', source_id="main")
            self.assertEqual(value, {"a": 2, "b": 2})
            alias: IncludeSource = loader.load("sub/../b", "main")
            direct: IncludeSource = loader.load("b", "main")
            self.assertEqual(alias.get_source_id(), direct.get_source_id())

    def test_missing_unreadable_and_non_utf8_files(self: Self) -> None:
        """
        Verify missing unreadable and non utf8 files.

        :param self: This test case.
        """
        root: Path
        bad_file: Path
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            loader: FilesystemIncludeLoader = FilesystemIncludeLoader(root)
            with self.assertRaises(FileNotFoundError):
                loader.load("missing", "main")
            bad_file = root / "bad"
            bad_file.write_bytes(b"\xff")
            with self.assertRaises(UnicodeError):
                loader.load("bad", "main")
            with patch("pathlib.Path.read_text", side_effect=PermissionError("denied")):
                with self.assertRaises(PermissionError):
                    loader.load("bad", "main")

    def test_absolute_escape_and_symlink_escape_are_rejected(self: Self) -> None:
        """
        Verify absolute escape and symlink escape are rejected.

        :param self: This test case.
        """
        root: Path
        allowed: Path
        outside: Path
        link: Path
        targets: List[str]
        target: str
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            allowed = root / "allowed"
            allowed.mkdir()
            outside = root / "outside"
            outside.write_text("x=1", encoding="utf-8")
            link = root / "allowed/link"
            link.symlink_to(outside)
            loader: FilesystemIncludeLoader = FilesystemIncludeLoader(allowed)
            targets = ["../outside", "link", str(outside)]
            # Canonical containment applies to parent traversal and symlink aliases alike.
            for target in targets:
                with self.subTest(target=target), self.assertRaises(ValueError):
                    loader.load(target, "main")
