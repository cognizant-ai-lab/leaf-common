import unittest
from typing import Self
from unittest.mock import patch

from leaf_common.utils.hocon_parser.substitution import EnvironmentSubstitutionProvider


class TestEnvironmentSubstitutionProvider(unittest.TestCase):
    """Verify exact-name lookup, string preservation, and explicit process snapshots."""

    def test_strings_empty_values_and_dotted_names(self: Self) -> None:
        """
        Verify strings empty values and dotted names.

        :param self: This test case.
        """
        provider = EnvironmentSubstitutionProvider({"PORT": "123", "empty": "", "a.b": "false"})
        self.assertEqual(provider.lookup(("PORT",)).get_value(), "123")
        self.assertTrue(provider.lookup(("empty",)).is_found())
        self.assertEqual(provider.lookup(("empty",)).get_value(), "")
        self.assertEqual(provider.lookup(("a", "b")).get_value(), "false")
        self.assertFalse(provider.lookup(("port",)).is_found())

    def test_explicit_empty_mapping_does_not_use_process_environment(self: Self) -> None:
        """
        Verify explicit empty mapping does not use process environment.

        :param self: This test case.
        """
        with patch.dict("os.environ", {"PORT": "123"}, clear=True):
            self.assertFalse(EnvironmentSubstitutionProvider({}).lookup(("PORT",)).is_found())

    def test_process_environment_is_snapshotted_at_construction(self: Self) -> None:
        """
        Verify process environment is snapshotted at construction.

        :param self: This test case.
        """
        with patch.dict("os.environ", {"PORT": "123"}, clear=True):
            provider = EnvironmentSubstitutionProvider()
        self.assertEqual(provider.lookup(("PORT",)).get_value(), "123")
