import unittest
from typing import Any
from typing import Dict
from typing import List
from typing import Self

from leaf_common.utils.hocon_parser.interfaces.lookup_result import LookupResult
from leaf_common.utils.hocon_parser.substitution.mapping_substitution_provider import MappingSubstitutionProvider


class TestMappingSubstitutionProvider(unittest.TestCase):
    """Verify typed nested lookup without array indexing or mutable input aliases."""

    def test_null_and_missing_are_distinct(self: Self) -> None:
        """
        Verify null and missing are distinct.

        :param self: This test case.
        """
        provider: MappingSubstitutionProvider = MappingSubstitutionProvider({"a": {"x": None}})
        present: LookupResult = provider.lookup(["a", "x"])
        self.assertTrue(present.is_found())
        self.assertIsNone(present.get_value())
        absent: LookupResult = provider.lookup(["a", "missing"])
        self.assertFalse(absent.is_found())

    def test_arrays_are_not_indexed_by_path(self: Self) -> None:
        """
        Verify arrays are not indexed by path.

        :param self: This test case.
        """
        provider: MappingSubstitutionProvider = MappingSubstitutionProvider({"a": [1]})
        result: LookupResult = provider.lookup(["a", "0"])
        self.assertFalse(result.is_found())

    def test_values_are_copied_on_input_and_lookup(self: Self) -> None:
        """
        Verify values are copied on input and lookup.

        :param self: This test case.
        """
        source: Dict[str, Any] = {"a": [1]}
        provider: MappingSubstitutionProvider = MappingSubstitutionProvider(source)
        original: List[Any] = source.get("a")
        original.append(2)
        first: LookupResult = provider.lookup(["a"])
        copied: List[Any] = first.get_value()
        copied.append(3)
        second: LookupResult = provider.lookup(["a"])
        self.assertEqual(second.get_value(), [1])
