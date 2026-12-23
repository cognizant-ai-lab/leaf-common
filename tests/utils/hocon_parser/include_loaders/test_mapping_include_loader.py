import unittest
from typing import Dict
from typing import Self

from leaf_common.utils.hocon_parser.include_loaders.mapping_include_loader import MappingIncludeLoader
from leaf_common.utils.hocon_parser.interfaces.include_source import IncludeSource


class TestMappingIncludeLoader(unittest.TestCase):
    """Verify deterministic logical lookup independent of real files."""

    def test_relative_and_root_names(self: Self) -> None:
        """
        Verify relative and root names.

        :param self: This test case.
        """
        sources: Dict[str, str] = {"sub/x": "relative", "x": "root"}
        relative_loader: MappingIncludeLoader = MappingIncludeLoader(sources)
        relative: IncludeSource = relative_loader.load("x", "sub/main")
        self.assertEqual(relative.get_text(), "relative")
        root_loader: MappingIncludeLoader = MappingIncludeLoader(sources, False)
        root: IncludeSource = root_loader.load("x", "sub/main")
        self.assertEqual(root.get_text(), "root")

    def test_alias_identity_and_snapshot(self: Self) -> None:
        """
        Verify alias identity and snapshot.

        :param self: This test case.
        """
        sources: Dict[str, str] = {"x": "a=1"}
        loader: MappingIncludeLoader = MappingIncludeLoader(sources)
        sources["x"] = "a=2"
        alias: IncludeSource = loader.load("sub/../x", "main")
        self.assertEqual(alias.get_source_id(), "x")
        direct: IncludeSource = loader.load("x", "main")
        self.assertEqual(direct.get_text(), "a=1")

    def test_invalid_keys_missing_sources_and_escape(self: Self) -> None:
        """
        Verify invalid keys missing sources and escape.

        :param self: This test case.
        """
        with self.assertRaises(ValueError):
            MappingIncludeLoader({"sub/../x": ""})
        loader: MappingIncludeLoader = MappingIncludeLoader({})
        with self.assertRaises(FileNotFoundError):
            loader.load("missing", "main")
        with self.assertRaises(ValueError):
            loader.load("../outside", "main")
