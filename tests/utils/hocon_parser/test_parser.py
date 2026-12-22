import random
import unittest
from dataclasses import FrozenInstanceError
from typing import Any, Self
from unittest.mock import patch

from leaf_common.utils.hocon_parser import HoconSyntaxError, parse
from leaf_common.utils.hocon_parser.ast import Document, Entry, Value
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
        array: Value = document.get_root().get_entries()[0].get_value()
        self.assertEqual(array.to_data().get("node"), "Array")
        values: list[Any] = []
        item: Value
        # Preserve primitive ordering while verifying decoded values.
        for item in array.get_elements():
            self.assertEqual(item.to_data().get("node"), "Literal")
            values.append(item.get_value())
        self.assertEqual(values, [True, False, None, 12, -3, 1.5, 2000.0, "x"])
        self.assertIs(type(values[3]), int)
        self.assertIs(type(values[5]), float)
        self.assertEqual(document.get_root().get_entries()[1].get_value().get_entries(), ())

    def test_root_braces_can_be_omitted(self: Self) -> None:
        """
        Verify root braces can be omitted.

        :param self: This instance.
        """
        text: str
        # Exercise each documented syntax case independently.
        for text in ("a=1\nb=2", "{a=1\nb=2}", "\n{a=1,b=2,}\n"):
            with self.subTest(text=text):
                document: Document = parse(text)
                self.assertEqual(len(document.get_root().get_entries()), 2)
                self.assertEqual(document.get_root().get_entries()[1].get_value().get_value(), 2)

    def test_empty_or_comment_only_document(self: Self) -> None:
        """
        Verify empty or comment only document.

        :param self: This instance.
        """
        text: str
        # Exercise each documented syntax case independently.
        for text in ("", "# comment\n", "{}", "\ufeff\n// comment\n"):
            with self.subTest(text=text):
                self.assertEqual(parse(text).get_root().get_entries(), ())

    def test_shorthand_and_assignment_spellings(self: Self) -> None:
        """
        Verify shorthand and assignment spellings.

        :param self: This instance.
        """
        document: Document = parse('metadata {name="test"}\n"function" {description: "d"}\ncount: 2')
        self.assertEqual(document.get_root().get_entries()[0].get_operator(), "shorthand")
        self.assertEqual(document.get_root().get_entries()[1].get_value().get_entries()[0].get_operator(), ":")
        self.assertEqual(document.get_root().get_entries()[0].get_value().get_entries()[0].get_operator(), "=")

    def test_quoted_key_is_literal_not_path(self: Self) -> None:
        """
        Verify quoted key is literal not path.

        :param self: This instance.
        """
        entry: Entry = parse('"basic/music_nerd.hocon": true').get_root().get_entries()[0]
        self.assertEqual(entry.get_key().get_name(), "basic/music_nerd.hocon")
        self.assertTrue(entry.get_key().get_quoted())

    def test_duplicate_keys_remain_ordered(self: Self) -> None:
        """
        Verify duplicate keys remain ordered.

        :param self: This instance.
        """
        entries: tuple[Entry, ...] = parse('allow { messages=["peer"] }\nallow=${?policy}').get_root().get_entries()
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0].get_key().get_name(), entries[1].get_key().get_name())
        self.assertEqual(entries[0].get_value().to_data().get("node"), "Object")
        self.assertEqual(entries[1].get_value().to_data().get("node"), "Substitution")
        self.assertTrue(entries[1].get_value().get_optional())

    def test_array_newlines_separate_objects(self: Self) -> None:
        """
        Verify array newlines separate objects.

        :param self: This instance.
        """
        value: Value = parse("tools=[{name=a}\n{name=b},]").get_root().get_entries()[0].get_value()
        self.assertEqual(len(value.get_elements()), 2)
        self.assertEqual(value.get_elements()[0].to_data().get("node"), "Object")
        self.assertEqual(value.get_elements()[1].get_entries()[0].get_value().get_value(), "b")

    def test_array_spaces_concatenate_instead_of_separating(self: Self) -> None:
        """
        Verify array spaces concatenate instead of separating.

        :param self: This instance.
        """
        value: Value = parse("x=[one two,three\nfour]").get_root().get_entries()[0].get_value()
        self.assertEqual(len(value.get_elements()), 3)
        self.assertEqual(value.get_elements()[0].to_data().get("node"), "Concatenation")
        self.assertEqual(value.get_elements()[0].get_separators(), (" ",))

    def test_string_concatenation_preserves_exact_gaps(self: Self) -> None:
        """
        Verify string concatenation preserves exact gaps.

        :param self: This instance.
        """
        value: Value = parse('x=${prefix}  "literal"\t"""\nbody\n"""${suffix}').get_root().get_entries()[0].get_value()
        self.assertEqual(value.to_data().get("node"), "Concatenation")
        self.assertEqual(value.get_separators(), ("  ", "\t", ""))
        self.assertEqual(value.get_parts()[2].get_value(), "\nbody\n")

    def test_object_concatenation_preserves_both_parts(self: Self) -> None:
        """
        Verify object concatenation preserves both parts.

        :param self: This instance.
        """
        value: Value = parse('function=${aaosa_call}{description="new"}').get_root().get_entries()[0].get_value()
        self.assertEqual(value.to_data().get("node"), "Concatenation")
        self.assertEqual(value.get_parts()[0].get_path(), ("aaosa_call",))
        self.assertEqual(value.get_parts()[1].to_data().get("node"), "Object")
        self.assertEqual(value.get_separators(), ("",))

    def test_shorthand_can_start_object_concatenation(self: Self) -> None:
        """
        Verify shorthand can start object concatenation.

        :param self: This instance.
        """
        value: Value = parse("function {name=a} {description=b}").get_root().get_entries()[0].get_value()
        self.assertEqual(value.to_data().get("node"), "Concatenation")
        self.assertEqual(len(value.get_parts()), 2)
        self.assertEqual(value.get_parts()[1].to_data().get("node"), "Object")

    def test_newline_before_comma_and_value(self: Self) -> None:
        """
        Verify newline before comma and value.

        :param self: This instance.
        """
        document: Document = parse("a=\n[1\n,2\n,]\nb\n{c=3}\n")
        self.assertEqual(len(document.get_root().get_entries()[0].get_value().get_elements()), 2)
        self.assertEqual(document.get_root().get_entries()[1].get_value().get_entries()[0].get_value().get_value(), 3)

    def test_generated_token_sequences_never_raise_internal_exceptions(self: Self) -> None:
        """
        Verify generated token sequences never raise internal exceptions.

        :param self: This instance.
        """
        generator = random.Random(20261122)
        spellings: list[str] = [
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
        # Exercise deterministic combinations of otherwise valid token spellings.
        for index in range(1000):
            parts: list[str] = []
            _: int
            # Build a bounded random sequence for the grammar robustness check.
            for _ in range(generator.randrange(1, 25)):
                parts.append(generator.choice(spellings))
            text: str = "".join(parts)
            with self.subTest(case=index):
                try:
                    document: Document = parse(text)
                except HoconSyntaxError:
                    continue
                self.assertEqual(document.get_root().to_data().get("node"), "Object")

    def test_dotted_and_optional_substitution_nodes(self: Self) -> None:
        """
        Verify dotted and optional substitution nodes.

        :param self: This instance.
        """
        elements: tuple[Value, ...] = (
            parse("x=[${patterns.token},${?key}]").get_root().get_entries()[0].get_value().get_elements()
        )
        self.assertEqual(elements[0].get_path(), ("patterns", "token"))
        self.assertFalse(elements[0].get_optional())
        self.assertTrue(elements[1].get_optional())

    def test_quoted_substitution_spelling_stays_literal(self: Self) -> None:
        """
        Verify quoted substitution spelling stays literal.

        :param self: This instance.
        """
        value: Value = parse('x="${literal}"').get_root().get_entries()[0].get_value()
        self.assertEqual(value.to_data().get("node"), "Literal")
        self.assertEqual(value.get_value(), "${literal}")

    def test_include_is_an_ordered_node_not_a_file_read(self: Self) -> None:
        """
        Verify include is an ordered node not a file read.

        :param self: This instance.
        """
        with patch("builtins.open", side_effect=AssertionError("Unexpected I/O")):
            document: Document = parse('a=1\ninclude "../config/defaults.hocon"\na=2', source_id="memory/main")
        self.assertEqual(document.get_root().get_entries()[1].to_data().get("node"), "Include")
        self.assertEqual(document.get_root().get_entries()[1].get_target(), "../config/defaults.hocon")
        self.assertEqual(document.get_span().get_source_id(), "memory/main")

    def test_nested_include_is_preserved(self: Self) -> None:
        """
        Verify nested include is preserved.

        :param self: This instance.
        """
        value: Value = parse('outer {include "defaults.hocon"\na=1}').get_root().get_entries()[0].get_value()
        self.assertEqual(value.get_entries()[0].to_data().get("node"), "Include")

    def test_missing_substitution_does_not_consult_environment(self: Self) -> None:
        """
        Verify missing substitution does not consult environment.

        :param self: This instance.
        """
        with patch.dict("os.environ", {"SECRET": "not-parser-input"}, clear=True):
            value: Value = parse("x=${SECRET}").get_root().get_entries()[0].get_value()
        self.assertEqual(value.to_data().get("node"), "Substitution")
        self.assertEqual(value.get_path(), ("SECRET",))

    def test_node_spans_cover_their_original_expressions(self: Self) -> None:
        """
        Verify node spans cover their original expressions.

        :param self: This instance.
        """
        text: str = '# header\nfunction = ${base}{description="override"}\n'
        document: Document = parse(text, source_id="example")
        entry: Entry = document.get_root().get_entries()[0]
        self.assertEqual(
            text[entry.get_span().get_start().get_offset(): entry.get_span().get_end().get_offset()],
            text.splitlines()[1],
        )
        self.assertEqual(entry.get_key().get_span().get_start().get_line(), 2)
        self.assertEqual(
            entry.get_value().get_parts()[1].get_span().get_start().get_column(),
            text.splitlines()[1].index("{description") + 1,
        )
        self.assertEqual(document.get_span().get_end().get_offset(), len(text))

    def test_ast_is_immutable_and_serializable(self: Self) -> None:
        """
        Verify ast is immutable and serializable.

        :param self: This instance.
        """
        document: Document = parse("a=1")
        with self.assertRaises(FrozenInstanceError):
            document.get_root().braced = True
        self.assertEqual(to_data(document).get("root").get("entries")[0].get("node"), "Assignment")

    def test_independent_parse_calls_do_not_share_state(self: Self) -> None:
        """
        Verify independent parse calls do not share state.

        :param self: This instance.
        """
        first: Document = parse("a=1", source_id="first")
        second: Document = parse("a=2", source_id="second")
        self.assertEqual(first.get_root().get_entries()[0].get_value().get_value(), 1)
        self.assertEqual(second.get_root().get_entries()[0].get_value().get_value(), 2)

    def test_nesting_limit_reports_a_syntax_error(self: Self) -> None:
        """
        Verify nesting limit reports a syntax error.

        :param self: This instance.
        """
        with self.assertRaisesRegex(HoconSyntaxError, "Maximum nesting depth"):
            parse("x=" + "[" * 20 + "1" + "]" * 20, max_depth=10)
        with self.assertRaisesRegex(HoconSyntaxError, "Maximum nesting depth"):
            parse("x=" + "[" * 200 + "1" + "]" * 200)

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
        cases: dict[str, str] = {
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
