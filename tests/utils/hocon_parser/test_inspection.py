import unittest
from typing import Self

from leaf_common.utils.hocon_parser import parse
from leaf_common.utils.hocon_parser.ast import Document
from leaf_common.utils.hocon_parser.inspection import inspect_document


class TestInspection(unittest.TestCase):
    """Verify compatibility diagnostics without resolving syntax values."""

    def test_append_is_recorded_not_evaluated(self: Self) -> None:
        """
        Verify append is recorded not evaluated.

        :param self: This instance.
        """
        document: Document = parse('x="original"\nx += "\\n" ${debug}')
        self.assertEqual(document.get_root().get_entries()[1].get_operator(), "+=")
        self.assertEqual(document.get_root().get_entries()[0].get_value().get_value(), "original")
        self.assertEqual(inspect_document(document).get("warnings")[0].get("code"), "append_requires_resolution")

    def test_capitalized_boolean_is_explicit_compatibility_warning(self: Self) -> None:
        """
        Verify capitalized boolean is explicit compatibility warning.

        :param self: This instance.
        """
        document: Document = parse("reservations=True")
        self.assertEqual(document.get_root().get_entries()[0].get_value().get_value(), "True")
        self.assertEqual(inspect_document(document).get("warnings")[0].get("code"), "capitalized_boolean")
