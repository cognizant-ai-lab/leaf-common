import unittest
from typing import Self
from unittest.mock import patch

from leaf_common.utils.hocon_parser.interfaces.lookup_result import LookupResult
from leaf_common.utils.hocon_parser.substitution import EnvironmentSubstitutionProvider


class TestEnvironmentSubstitutionProvider(unittest.TestCase):
    """Verify exact-name lookup, string preservation, and explicit process snapshots."""

    def test_strings_empty_values_and_dotted_names(self: Self) -> None:
        """
        Verify strings empty values and dotted names.

        :param self: This test case.
        """
        provider: EnvironmentSubstitutionProvider = EnvironmentSubstitutionProvider(
            {"PORT": "123", "empty": "", "a.b": "false"}
        )
        port: LookupResult = provider.lookup(["PORT"])
        self.assertEqual(port.get_value(), "123")
        empty: LookupResult = provider.lookup(["empty"])
        self.assertTrue(empty.is_found())
        self.assertEqual(empty.get_value(), "")
        dotted: LookupResult = provider.lookup(["a", "b"])
        self.assertEqual(dotted.get_value(), "false")
        lowercase: LookupResult = provider.lookup(["port"])
        self.assertFalse(lowercase.is_found())

    def test_explicit_empty_mapping_does_not_use_process_environment(self: Self) -> None:
        """
        Verify explicit empty mapping does not use process environment.

        :param self: This test case.
        """
        provider: EnvironmentSubstitutionProvider
        result: LookupResult
        with patch.dict("os.environ", {"PORT": "123"}, clear=True):
            provider = EnvironmentSubstitutionProvider({})
            result = provider.lookup(["PORT"])
        self.assertFalse(result.is_found())

    def test_process_environment_is_snapshotted_at_construction(self: Self) -> None:
        """
        Verify process environment is snapshotted at construction.

        :param self: This test case.
        """
        provider: EnvironmentSubstitutionProvider
        with patch.dict("os.environ", {"PORT": "123"}, clear=True):
            provider = EnvironmentSubstitutionProvider()
        result: LookupResult = provider.lookup(["PORT"])
        self.assertEqual(result.get_value(), "123")
