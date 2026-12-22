import unittest
from typing import Self
from unittest.mock import Mock

from leaf_common.utils.hocon_parser.include_loaders.fallback_include_loader import FallbackIncludeLoader
from leaf_common.utils.hocon_parser.interfaces.include_loader import IncludeLoader
from leaf_common.utils.hocon_parser.include_loaders.mapping_include_loader import MappingIncludeLoader


class TestFallbackIncludeLoader(unittest.TestCase):
    """Verify explicit loader precedence without hiding unreadable existing sources."""

    def test_first_existing_source_wins(self: Self) -> None:
        """
        Verify first existing source wins.

        :param self: This test case.
        """
        first = MappingIncludeLoader({"a": "x=1"})
        second = MappingIncludeLoader({"a": "x=2", "b": "x=3"})
        loader = FallbackIncludeLoader((first, second))
        self.assertEqual(loader.load("a", "main").get_text(), "x=1")
        self.assertEqual(loader.load("b", "main").get_text(), "x=3")

    def test_permission_errors_are_not_treated_as_missing(self: Self) -> None:
        """
        Verify permission errors are not treated as missing.

        :param self: This test case.
        """
        first = Mock(spec=IncludeLoader)
        first.load.side_effect = PermissionError("denied")
        second = Mock(spec=IncludeLoader)
        with self.assertRaises(PermissionError):
            FallbackIncludeLoader((first, second)).load("a", "main")
        second.load.assert_not_called()

    def test_all_missing_and_empty_loader_list_report_errors(self: Self) -> None:
        """
        Verify all missing and empty loader list report errors.

        :param self: This test case.
        """
        with self.assertRaises(ValueError):
            FallbackIncludeLoader(())
        with self.assertRaisesRegex(FileNotFoundError, "unavailable"):
            FallbackIncludeLoader((MappingIncludeLoader({}),)).load("a", "main")
