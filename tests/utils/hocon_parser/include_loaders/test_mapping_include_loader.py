import unittest
from typing import Self

from leaf_common.utils.hocon_parser.include_loaders.mapping_include_loader import MappingIncludeLoader


class TestMappingIncludeLoader(unittest.TestCase):
    """Verify deterministic logical lookup independent of real files."""

    def test_relative_and_root_names(self: Self) -> None:
        """
        Verify relative and root names.

        :param self: This test case.
        """
        sources: dict[str, str] = {"sub/x": "relative", "x": "root"}
        self.assertEqual(MappingIncludeLoader(sources).load("x", "sub/main").get_text(), "relative")
        self.assertEqual(MappingIncludeLoader(sources, False).load("x", "sub/main").get_text(), "root")

    def test_alias_identity_and_snapshot(self: Self) -> None:
        """
        Verify alias identity and snapshot.

        :param self: This test case.
        """
        sources: dict[str, str] = {"x": "a=1"}
        loader = MappingIncludeLoader(sources)
        sources["x"] = "a=2"
        self.assertEqual(loader.load("sub/../x", "main").get_source_id(), "x")
        self.assertEqual(loader.load("x", "main").get_text(), "a=1")

    def test_invalid_keys_missing_sources_and_escape(self: Self) -> None:
        """
        Verify invalid keys missing sources and escape.

        :param self: This test case.
        """
        with self.assertRaises(ValueError):
            MappingIncludeLoader({"sub/../x": ""})
        loader = MappingIncludeLoader({})
        with self.assertRaises(FileNotFoundError):
            loader.load("missing", "main")
        with self.assertRaises(ValueError):
            loader.load("../outside", "main")
