import random
import unittest
from typing import Any
from typing import Dict
from typing import List
from typing import Self
from unittest.mock import patch

from leaf_common.utils.hocon_parser import HoconSyntaxError, parse
from leaf_common.utils.hocon_parser.ast import Document, Entry, Key, Object, Value
from leaf_common.utils.hocon_parser.diagnostics import Position, Span
from leaf_common.utils.hocon_parser.inspection import to_data


# Independent grammar regressions remain together in the parser test class.
# pylint: disable=too-many-public-methods
class TestParser(unittest.TestCase):
    """Verify Parser behavior and public diagnostics."""

    def test_json_structure_and_types(self: Self) -> None:
        """
        Verify json structure and types.

        :param self: This instance.
        """
        document: Document = parse('{"a": [true, false, null, 12, -3, 1.5, 2e3, "x"], "b": {}}')
        root: Object = document.get_root()
        entries: List[Entry] = root.get_entries()
        array: Value = entries[0].get_value()
        array_data: Dict[str, Any] = array.to_data()
        self.assertEqual(array_data.get("node"), "Array")
        values: List[Any] = []
        item: Value
        item_data: Dict[str, Any]
        elements: List[Value] = array.get_elements()
        # Preserve primitive ordering while verifying decoded values.
        for item in elements:
            item_data = item.to_data()
            self.assertEqual(item_data.get("node"), "Literal")
            values.append(item.get_value())
        self.assertEqual(values, [True, False, None, 12, -3, 1.5, 2000.0, "x"])
        self.assertIs(type(values[3]), int)
        self.assertIs(type(values[5]), float)
        empty: Value = entries[1].get_value()
        self.assertEqual(empty.get_entries(), [])

    def test_root_braces_can_be_omitted(self: Self) -> None:
        """
        Verify root braces can be omitted.

        :param self: This instance.
        """
        text: str
        document: Document
        root: Object
        entries: List[Entry]
        value: Value
        # Exercise each documented syntax case independently.
        for text in ("a=1\nb=2", "{a=1\nb=2}", "\n{a=1,b=2,}\n"):
            with self.subTest(text=text):
                document = parse(text)
                root = document.get_root()
                entries = root.get_entries()
                self.assertEqual(len(entries), 2)
                value = entries[1].get_value()
                self.assertEqual(value.get_value(), 2)

    def test_empty_or_comment_only_document(self: Self) -> None:
        """
        Verify empty or comment only document.

        :param self: This instance.
        """
        text: str
        document: Document
        root: Object
        # Exercise each documented syntax case independently.
        for text in ("", "# comment\n", "{}", "\ufeff\n// comment\n"):
            with self.subTest(text=text):
                document = parse(text)
                root = document.get_root()
                self.assertEqual(root.get_entries(), [])

    def test_shorthand_and_assignment_spellings(self: Self) -> None:
        """
        Verify shorthand and assignment spellings.

        :param self: This instance.
        """
        document: Document = parse('metadata {name="test"}\n"function" {description: "d"}\ncount: 2')
        root: Object = document.get_root()
        entries: List[Entry] = root.get_entries()
        self.assertEqual(entries[0].get_operator(), "shorthand")
        quoted_object: Value = entries[1].get_value()
        quoted_entries: List[Entry] = quoted_object.get_entries()
        self.assertEqual(quoted_entries[0].get_operator(), ":")
        bare_object: Value = entries[0].get_value()
        bare_entries: List[Entry] = bare_object.get_entries()
        self.assertEqual(bare_entries[0].get_operator(), "=")

    def test_quoted_key_is_literal_not_path(self: Self) -> None:
        """
        Verify quoted key is literal not path.

        :param self: This instance.
        """
        document: Document = parse('"basic/music_nerd.hocon": true')
        root: Object = document.get_root()
        entries: List[Entry] = root.get_entries()
        entry: Entry = entries[0]
        key: Key = entry.get_key()
        self.assertEqual(key.get_name(), "basic/music_nerd.hocon")
        self.assertTrue(key.get_quoted())

    def test_duplicate_keys_remain_ordered(self: Self) -> None:
        """
        Verify duplicate keys remain ordered.

        :param self: This instance.
        """
        document: Document = parse('allow { messages=["peer"] }\nallow=${?policy}')
        root: Object = document.get_root()
        entries: List[Entry] = root.get_entries()
        self.assertEqual(len(entries), 2)
        first_key: Key = entries[0].get_key()
        second_key: Key = entries[1].get_key()
        self.assertEqual(first_key.get_name(), second_key.get_name())
        first_value: Value = entries[0].get_value()
        first_data: Dict[str, Any] = first_value.to_data()
        self.assertEqual(first_data.get("node"), "Object")
        second_value: Value = entries[1].get_value()
        second_data: Dict[str, Any] = second_value.to_data()
        self.assertEqual(second_data.get("node"), "Substitution")
        self.assertTrue(second_value.get_optional())

    def test_array_newlines_separate_objects(self: Self) -> None:
        """
        Verify array newlines separate objects.

        :param self: This instance.
        """
        document: Document = parse("tools=[{name=a}\n{name=b},]")
        root: Object = document.get_root()
        entries: List[Entry] = root.get_entries()
        value: Value = entries[0].get_value()
        elements: List[Value] = value.get_elements()
        self.assertEqual(len(elements), 2)
        first_data: Dict[str, Any] = elements[0].to_data()
        self.assertEqual(first_data.get("node"), "Object")
        second_entries: List[Entry] = elements[1].get_entries()
        second_value: Value = second_entries[0].get_value()
        self.assertEqual(second_value.get_value(), "b")

    def test_array_spaces_concatenate_instead_of_separating(self: Self) -> None:
        """
        Verify array spaces concatenate instead of separating.

        :param self: This instance.
        """
        document: Document = parse("x=[one two,three\nfour]")
        root: Object = document.get_root()
        entries: List[Entry] = root.get_entries()
        value: Value = entries[0].get_value()
        elements: List[Value] = value.get_elements()
        self.assertEqual(len(elements), 3)
        first: Value = elements[0]
        first_data: Dict[str, Any] = first.to_data()
        self.assertEqual(first_data.get("node"), "Concatenation")
        self.assertEqual(first.get_separators(), [" "])

    def test_string_concatenation_preserves_exact_gaps(self: Self) -> None:
        """
        Verify string concatenation preserves exact gaps.

        :param self: This instance.
        """
        document: Document = parse('x=${prefix}  "literal"\t"""\nbody\n"""${suffix}')
        root: Object = document.get_root()
        entries: List[Entry] = root.get_entries()
        value: Value = entries[0].get_value()
        value_data: Dict[str, Any] = value.to_data()
        self.assertEqual(value_data.get("node"), "Concatenation")
        self.assertEqual(value.get_separators(), ["  ", "\t", ""])
        parts: List[Value] = value.get_parts()
        self.assertEqual(parts[2].get_value(), "\nbody\n")

    def test_object_concatenation_preserves_both_parts(self: Self) -> None:
        """
        Verify object concatenation preserves both parts.

        :param self: This instance.
        """
        document: Document = parse('function=${aaosa_call}{description="new"}')
        root: Object = document.get_root()
        entries: List[Entry] = root.get_entries()
        value: Value = entries[0].get_value()
        value_data: Dict[str, Any] = value.to_data()
        self.assertEqual(value_data.get("node"), "Concatenation")
        parts: List[Value] = value.get_parts()
        self.assertEqual(parts[0].get_path(), ["aaosa_call"])
        second_data: Dict[str, Any] = parts[1].to_data()
        self.assertEqual(second_data.get("node"), "Object")
        self.assertEqual(value.get_separators(), [""])

    def test_shorthand_can_start_object_concatenation(self: Self) -> None:
        """
        Verify shorthand can start object concatenation.

        :param self: This instance.
        """
        document: Document = parse("function {name=a} {description=b}")
        root: Object = document.get_root()
        entries: List[Entry] = root.get_entries()
        value: Value = entries[0].get_value()
        value_data: Dict[str, Any] = value.to_data()
        self.assertEqual(value_data.get("node"), "Concatenation")
        parts: List[Value] = value.get_parts()
        self.assertEqual(len(parts), 2)
        second_data: Dict[str, Any] = parts[1].to_data()
        self.assertEqual(second_data.get("node"), "Object")

    def test_newline_before_comma_and_value(self: Self) -> None:
        """
        Verify newline before comma and value.

        :param self: This instance.
        """
        document: Document = parse("a=\n[1\n,2\n,]\nb\n{c=3}\n")
        root: Object = document.get_root()
        entries: List[Entry] = root.get_entries()
        array: Value = entries[0].get_value()
        self.assertEqual(len(array.get_elements()), 2)
        nested: Value = entries[1].get_value()
        nested_entries: List[Entry] = nested.get_entries()
        nested_value: Value = nested_entries[0].get_value()
        self.assertEqual(nested_value.get_value(), 3)

    def test_generated_token_sequences_never_raise_internal_exceptions(self: Self) -> None:
        """
        Verify generated token sequences never raise internal exceptions.

        :param self: This instance.
        """
        generator: random.Random = random.Random(20261122)
        spellings: List[str] = [
            "a",
            "=",
            ":",
            "+=",
            "{",
            "}",
            "[",
            "]",
            ",",
            "\n",
            " ",
            "1",
            "true",
            '"x"',
            '"""y\nz"""',
            "${x}",
            "${?x}",
            "include",
            '"x.hocon"',
        ]
        index: int
        parts: List[str]
        length: int
        spelling: str
        text: str
        document: Document
        root: Object
        root_data: Dict[str, Any]
        _: int
        # Exercise deterministic combinations of otherwise valid token spellings.
        for index in range(1000):
            parts = []
            length = generator.randrange(1, 25)
            # Build a bounded random sequence for the grammar robustness check.
            for _ in range(length):
                spelling = generator.choice(spellings)
                parts.append(spelling)
            text = "".join(parts)
            with self.subTest(case=index):
                try:
                    document = parse(text)
                except HoconSyntaxError:
                    continue
                root = document.get_root()
                root_data = root.to_data()
                self.assertEqual(root_data.get("node"), "Object")

    def test_dotted_and_optional_substitution_nodes(self: Self) -> None:
        """
        Verify dotted and optional substitution nodes.

        :param self: This instance.
        """
        document: Document = parse("x=[${patterns.token},${?key}]")
        root: Object = document.get_root()
        entries: List[Entry] = root.get_entries()
        array: Value = entries[0].get_value()
        elements: List[Value] = array.get_elements()
        self.assertEqual(elements[0].get_path(), ["patterns", "token"])
        self.assertFalse(elements[0].get_optional())
        self.assertTrue(elements[1].get_optional())

    def test_quoted_substitution_spelling_stays_literal(self: Self) -> None:
        """
        Verify quoted substitution spelling stays literal.

        :param self: This instance.
        """
        document: Document = parse('x="${literal}"')
        root: Object = document.get_root()
        entries: List[Entry] = root.get_entries()
        value: Value = entries[0].get_value()
        value_data: Dict[str, Any] = value.to_data()
        self.assertEqual(value_data.get("node"), "Literal")
        self.assertEqual(value.get_value(), "${literal}")

    def test_include_is_an_ordered_node_not_a_file_read(self: Self) -> None:
        """
        Verify include is an ordered node not a file read.

        :param self: This instance.
        """
        document: Document
        with patch("builtins.open", side_effect=AssertionError("Unexpected I/O")):
            document = parse('a=1\ninclude "../config/defaults.hocon"\na=2', source_id="memory/main")
        root: Object = document.get_root()
        entries: List[Entry] = root.get_entries()
        include: Entry = entries[1]
        include_data: Dict[str, Any] = include.to_data()
        self.assertEqual(include_data.get("node"), "Include")
        self.assertEqual(include.get_target(), "../config/defaults.hocon")
        span: Span = document.get_span()
        self.assertEqual(span.get_source_id(), "memory/main")

    def test_nested_include_is_preserved(self: Self) -> None:
        """
        Verify nested include is preserved.

        :param self: This instance.
        """
        document: Document = parse('outer {include "defaults.hocon"\na=1}')
        root: Object = document.get_root()
        entries: List[Entry] = root.get_entries()
        value: Value = entries[0].get_value()
        inner: List[Entry] = value.get_entries()
        inner_data: Dict[str, Any] = inner[0].to_data()
        self.assertEqual(inner_data.get("node"), "Include")

    def test_missing_substitution_does_not_consult_environment(self: Self) -> None:
        """
        Verify missing substitution does not consult environment.

        :param self: This instance.
        """
        document: Document
        with patch.dict("os.environ", {"SECRET": "not-parser-input"}, clear=True):
            document = parse("x=${SECRET}")
        root: Object = document.get_root()
        entries: List[Entry] = root.get_entries()
        value: Value = entries[0].get_value()
        value_data: Dict[str, Any] = value.to_data()
        self.assertEqual(value_data.get("node"), "Substitution")
        self.assertEqual(value.get_path(), ["SECRET"])

    SPANNED_TEXT: str = '# header\nfunction = ${base}{description="override"}\n'

    def test_entry_and_document_spans_cover_their_original_text(self: Self) -> None:
        """
        Verify entry and document spans cover their original text.

        :param self: This instance.
        """
        text: str = self.SPANNED_TEXT
        document: Document = parse(text, source_id="example")
        root: Object = document.get_root()
        entries: List[Entry] = root.get_entries()
        entry: Entry = entries[0]
        entry_span: Span = entry.get_span()
        entry_start: Position = entry_span.get_start()
        entry_end: Position = entry_span.get_end()
        covered: str = text[entry_start.get_offset(): entry_end.get_offset()]
        lines: List[str] = text.splitlines()
        self.assertEqual(covered, lines[1])
        document_span: Span = document.get_span()
        document_end: Position = document_span.get_end()
        self.assertEqual(document_end.get_offset(), len(text))

    def test_key_and_part_spans_report_their_line_and_column(self: Self) -> None:
        """
        Verify key and part spans report their line and column.

        :param self: This instance.
        """
        text: str = self.SPANNED_TEXT
        document: Document = parse(text, source_id="example")
        root: Object = document.get_root()
        entries: List[Entry] = root.get_entries()
        entry: Entry = entries[0]
        key: Key = entry.get_key()
        key_span: Span = key.get_span()
        key_start: Position = key_span.get_start()
        self.assertEqual(key_start.get_line(), 2)
        value: Value = entry.get_value()
        parts: List[Value] = value.get_parts()
        part_span: Span = parts[1].get_span()
        part_start: Position = part_span.get_start()
        lines: List[str] = text.splitlines()
        expected_column: int = lines[1].index("{description") + 1
        self.assertEqual(part_start.get_column(), expected_column)

    def test_ast_keeps_its_fields_private_and_serializes(self: Self) -> None:
        """
        Verify ast nodes hold their fields privately and the tree serializes.

        :param self: This instance.
        """
        document: Document = parse("a=1")
        root: Object = document.get_root()
        self.assertFalse(hasattr(root, "braced"))
        self.assertFalse(hasattr(root, "entries"))
        data: Dict[str, Any] = to_data(document)
        root_data: Dict[str, Any] = data.get("root")
        entries: List[Dict[str, Any]] = root_data.get("entries")
        first: Dict[str, Any] = entries[0]
        self.assertEqual(first.get("node"), "Assignment")

    def test_independent_parse_calls_do_not_share_state(self: Self) -> None:
        """
        Verify independent parse calls do not share state.

        :param self: This instance.
        """
        first: Document = parse("a=1", source_id="first")
        second: Document = parse("a=2", source_id="second")
        first_root: Object = first.get_root()
        second_root: Object = second.get_root()
        first_entries: List[Entry] = first_root.get_entries()
        second_entries: List[Entry] = second_root.get_entries()
        first_value: Value = first_entries[0].get_value()
        second_value: Value = second_entries[0].get_value()
        self.assertEqual(first_value.get_value(), 1)
        self.assertEqual(second_value.get_value(), 2)

    def test_nesting_limit_reports_a_syntax_error(self: Self) -> None:
        """
        Verify nesting limit reports a syntax error.

        :param self: This instance.
        """
        shallow: str = "x=" + "[" * 20 + "1" + "]" * 20
        with self.assertRaisesRegex(HoconSyntaxError, "Maximum nesting depth"):
            parse(shallow, max_depth=10)
        deep: str = "x=" + "[" * 200 + "1" + "]" * 200
        with self.assertRaisesRegex(HoconSyntaxError, "Maximum nesting depth"):
            parse(deep)

    def test_invalid_nesting_option(self: Self) -> None:
        """
        Verify invalid nesting option.

        :param self: This instance.
        """
        limit: int
        # Check both boundaries of the accepted nesting option.
        for limit in (0, 129):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                parse("", max_depth=limit)

    def test_bad_or_unsupported_syntax(self: Self) -> None:
        """
        Verify bad or unsupported syntax.

        :param self: This instance.
        """
        cases: Dict[str, str] = {
            "a.b=1": "dotted assignment keys",
            'include file("x")': "include modifiers",
            'include required("x")': "include modifiers",
            'include "https://example/x"': "URL schemes",
            'include "*.hocon"': "wildcards",
            'include ""': "non-empty",
            "include ${x}": "Only include",
            "[1,2]": "Root arrays",
            "a=${}": "identifier",
            "a=${?}": "identifier",
            "a=${ ?x}": "identifier",
            "a=${a..b}": "identifier",
            'a=${"quoted.path"}': "quoted paths",
            "a=": "Expected a value",
            "a=[1": "Expected a comma",
            "a={b=1": "Expected a comma",
            "a=[1,,2]": "Repeated commas",
            "{a=1,,}": "Repeated commas",
            "{,a=1}": "Expected a quoted key",
            "a=[,1]": "Expected a value",
            "a=1 b=2": "Expected a comma",
            "a=1\n}": "Expected a quoted key",
            "{} a=1": "Unexpected content",
            "a=1e9999": "finite float range",
        }
        text: str
        message: str
        # Exercise each documented syntax case independently.
        for text, message in cases.items():
            with self.subTest(text=text), self.assertRaisesRegex(HoconSyntaxError, message):
                parse(text, source_id="bad.conf")
