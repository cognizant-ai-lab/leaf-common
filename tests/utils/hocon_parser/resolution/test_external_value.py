import unittest
from typing import Any, Self

from leaf_common.utils.hocon_parser import HoconResolutionError, Resolver
from leaf_common.utils.hocon_parser.substitution.mapping_substitution_provider import MappingSubstitutionProvider


class TestExternalValue(unittest.TestCase):
    """Verify that provider payloads remain typed data and reject invalid JSON-shaped values."""

    def test_nonfinite_and_unsupported_values_fail(self: Self) -> None:
        """
        Verify nonfinite and unsupported values fail.

        :param self: This test case.
        """
        value: Any
        # Provider failures must not leak invalid values into the resolved configuration.
        for value in (float("inf"), float("nan"), b"bytes", {1: "invalid key"}, {1, 2}):
            with self.subTest(kind=type(value).__name__), self.assertRaises(HoconResolutionError):
                Resolver(substitution_provider=MappingSubstitutionProvider({"x": value})).loads("a=${x}")

    def test_cyclic_provider_collections_fail(self: Self) -> None:
        """
        Verify cyclic provider collections fail.

        :param self: This test case.
        """
        value: list[Any] = []
        value.append(value)
        with self.assertRaisesRegex(HoconResolutionError, "cyclic"):
            Resolver(substitution_provider=MappingSubstitutionProvider({"x": value})).loads("a=${x}")
