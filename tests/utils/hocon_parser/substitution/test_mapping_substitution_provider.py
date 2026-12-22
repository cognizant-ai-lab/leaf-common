import unittest
from typing import Any, Self

from leaf_common.utils.hocon_parser.substitution.mapping_substitution_provider import MappingSubstitutionProvider


class TestMappingSubstitutionProvider(unittest.TestCase):
    """Verify typed nested lookup without array indexing or mutable input aliases."""

    def test_null_and_missing_are_distinct(self: Self) -> None:
        """
        Verify null and missing are distinct.

        :param self: This test case.
        """
        provider = MappingSubstitutionProvider({"a": {"x": None}})
        self.assertTrue(provider.lookup(("a", "x")).is_found())
        self.assertIsNone(provider.lookup(("a", "x")).get_value())
        self.assertFalse(provider.lookup(("a", "missing")).is_found())

    def test_arrays_are_not_indexed_by_path(self: Self) -> None:
        """
        Verify arrays are not indexed by path.

        :param self: This test case.
        """
        self.assertFalse(MappingSubstitutionProvider({"a": [1]}).lookup(("a", "0")).is_found())

    def test_values_are_copied_on_input_and_lookup(self: Self) -> None:
        """
        Verify values are copied on input and lookup.

        :param self: This test case.
        """
        source: dict[str, Any] = {"a": [1]}
        provider = MappingSubstitutionProvider(source)
        source.get("a").append(2)
        provider.lookup(("a",)).get_value().append(3)
        self.assertEqual(provider.lookup(("a",)).get_value(), [1])
