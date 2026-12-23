import unittest
from typing import Self

from typing import Any
from typing import Dict
from typing import List

from leaf_common.utils.hocon_parser import parse
from leaf_common.utils.hocon_parser.ast import Document, Entry, Object, Value
from leaf_common.utils.hocon_parser.inspection import inspect_document


class TestInspection(unittest.TestCase):
    """Verify compatibility diagnostics without resolving syntax values."""

    def test_append_is_recorded_not_evaluated(self: Self) -> None:
        """
        Verify append is recorded not evaluated.

        :param self: This instance.
        """
        document: Document = parse('x="original"\nx += "\\n" ${debug}')
        root: Object = document.get_root()
        entries: List[Entry] = root.get_entries()
        self.assertEqual(entries[1].get_operator(), "+=")
        value: Value = entries[0].get_value()
        self.assertEqual(value.get_value(), "original")
        report: Dict[str, Any] = inspect_document(document)
        warnings: List[Dict[str, Any]] = report.get("warnings")
        first: Dict[str, Any] = warnings[0]
        self.assertEqual(first.get("code"), "append_requires_resolution")

    def test_capitalized_boolean_is_explicit_compatibility_warning(self: Self) -> None:
        """
        Verify capitalized boolean is explicit compatibility warning.

        :param self: This instance.
        """
        document: Document = parse("reservations=True")
        root: Object = document.get_root()
        entries: List[Entry] = root.get_entries()
        value: Value = entries[0].get_value()
        self.assertEqual(value.get_value(), "True")
        report: Dict[str, Any] = inspect_document(document)
        warnings: List[Dict[str, Any]] = report.get("warnings")
        first: Dict[str, Any] = warnings[0]
        self.assertEqual(first.get("code"), "capitalized_boolean")
