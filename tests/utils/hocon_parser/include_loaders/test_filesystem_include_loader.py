import tempfile
import unittest
from pathlib import Path
from typing import Self
from unittest.mock import patch

from leaf_common.utils.hocon_parser import Resolver
from leaf_common.utils.hocon_parser.include_loaders.filesystem_include_loader import FilesystemIncludeLoader


class TestFilesystemIncludeLoader(unittest.TestCase):
    """Verify explicit UTF-8 loading, name policies, canonical identities, and failure propagation."""

    def test_relative_and_root_lookup_policies(self: Self) -> None:
        """
        Verify relative and root lookup policies.

        :param self: This test case.
        """
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "sub").mkdir()
            (root / "x").write_text("value=root", encoding="utf-8")
            (root / "sub/x").write_text("value=relative", encoding="utf-8")
            self.assertEqual(FilesystemIncludeLoader(root).load("x", "sub/main").get_text(), "value=relative")
            self.assertEqual(FilesystemIncludeLoader(root, False).load("x", "sub/main").get_text(), "value=root")

    def test_nested_includes_and_canonical_aliases(self: Self) -> None:
        """
        Verify nested includes and canonical aliases.

        :param self: This test case.
        """
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "sub").mkdir()
            (root / "sub/a").write_text('include "../b"\na=${b}', encoding="utf-8")
            (root / "b").write_text("b=2", encoding="utf-8")
            loader = FilesystemIncludeLoader(root)
            self.assertEqual(Resolver(loader).loads('include "sub/a"', source_id="main"), {"a": 2, "b": 2})
            self.assertEqual(loader.load("sub/../b", "main").get_source_id(), loader.load("b", "main").get_source_id())

    def test_missing_unreadable_and_non_utf8_files(self: Self) -> None:
        """
        Verify missing unreadable and non utf8 files.

        :param self: This test case.
        """
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            loader = FilesystemIncludeLoader(root)
            with self.assertRaises(FileNotFoundError):
                loader.load("missing", "main")
            (root / "bad").write_bytes(b"\xff")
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
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "allowed").mkdir()
            (root / "outside").write_text("x=1", encoding="utf-8")
            (root / "allowed/link").symlink_to(root / "outside")
            loader = FilesystemIncludeLoader(root / "allowed")
            target: str
            # Canonical containment applies to parent traversal and symlink aliases alike.
            for target in ("../outside", "link", str(root / "outside")):
                with self.subTest(target=target), self.assertRaises(ValueError):
                    loader.load(target, "main")
