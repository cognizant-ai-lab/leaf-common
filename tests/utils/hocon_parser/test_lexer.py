import unittest
from typing import List
from typing import Optional
from typing import Self
from typing import Tuple

from leaf_common.utils.hocon_parser import HoconSyntaxError, tokenize
from leaf_common.utils.hocon_parser.diagnostics import Position, Span
from leaf_common.utils.hocon_parser.tokens import Token, TokenKind


class TestLexer(unittest.TestCase):
    """Verify Lexer behavior and public diagnostics."""

    def test_comments_are_not_recognized_inside_strings(self: Self) -> None:
        """
        Verify comments are not recognized inside strings.

        :param self: This instance.
        """
        tokens: List[Token] = tokenize('a = "https://example/#fragment" # outside\nb = "//literal" // outside\n')
        strings: List[str] = []
        token: Token
        # Check token content and locations without relying on concrete node classes.
        for token in tokens:
            if token.get_kind() == TokenKind.STRING:
                strings.append(token.get_value())
        self.assertEqual(strings, ["https://example/#fragment", "//literal"])

    def test_triple_string_is_raw_and_may_contain_syntax(self: Self) -> None:
        """
        Verify triple string is raw and may contain syntax.

        :param self: This instance.
        """
        text: str = '"""line\n${not_a_reference} # not a comment\n\\n "quote" { a=1 }"""'
        tokens: List[Token] = tokenize(text)
        token: Token = tokens[0]
        self.assertEqual(token.get_kind(), TokenKind.MULTILINE_STRING)
        self.assertEqual(token.get_value(), text[3:-3])

    def test_escaped_quote_does_not_end_string(self: Self) -> None:
        """
        Verify escaped quote does not end string.

        :param self: This instance.
        """
        tokens: List[Token] = tokenize('"say \\"hi\\"; regex \\\\s+; newline \\n; unicode \\u263a"')
        token: Token = tokens[0]
        self.assertEqual(token.get_value(), 'say "hi"; regex \\s+; newline \n; unicode ☺')

    def test_final_three_quotes_close_a_multiline_string(self: Self) -> None:
        """
        Verify final three quotes close a multiline string.

        :param self: This instance.
        """
        count: int
        text: str
        tokens: List[Token]
        token: Token
        # Cover the distinct closing-quote run lengths.
        for count in (3, 4, 5):
            with self.subTest(quotes=count):
                text = '"""text' + '"' * count
                tokens = tokenize(text)
                token = tokens[0]
                self.assertEqual(token.get_value(), "text" + '"' * (count - 3))

    def test_newline_tokens_and_unicode_character_positions(self: Self) -> None:
        """
        Verify newline tokens and unicode character positions.

        :param self: This instance.
        """
        text: str = '# note\r\na="☕"\r\nb=2\n'
        tokens: List[Token] = tokenize(text, source_id="memory/main.conf")
        b: Optional[Token] = None
        token: Token
        # Check token content and locations without relying on concrete node classes.
        for token in tokens:
            if token.get_raw() == "b":
                b = token
                break
        self.assertIsNotNone(b)
        span: Span = b.get_span()
        start: Position = span.get_start()
        location: Tuple[int, int] = (start.get_line(), start.get_column())
        self.assertEqual(location, (3, 1))
        self.assertEqual(start.get_offset(), text.index("b="))
        self.assertEqual(span.get_source_id(), "memory/main.conf")
        last: Token = tokens[-1]
        last_span: Span = last.get_span()
        last_start: Position = last_span.get_start()
        self.assertEqual(last_start.get_offset(), len(text))
        self.assertEqual(last_start.get_line(), 4)

    def test_spans_slice_original_spelling(self: Self) -> None:
        """
        Verify spans slice original spelling.

        :param self: This instance.
        """
        text: str = '\ufeff a="x\\n"\n b=${?name}\n c="""two\nlines"""'
        tokens: List[Token] = tokenize(text)
        token: Token
        span: Span
        start: Position
        end: Position
        covered: str
        # Check token content and locations without relying on concrete node classes.
        for token in tokens:
            with self.subTest(token=token.get_kind()):
                span = token.get_span()
                start = span.get_start()
                end = span.get_end()
                covered = text[start.get_offset(): end.get_offset()]
                self.assertEqual(covered, token.get_raw())

    def test_empty_input_has_eof(self: Self) -> None:
        """
        Verify empty input has eof.

        :param self: This instance.
        """
        tokens: List[Token] = tokenize("")
        self.assertEqual(len(tokens), 1)
        token: Token = tokens[0]
        self.assertEqual(token.get_kind(), TokenKind.EOF)
        span: Span = token.get_span()
        start: Position = span.get_start()
        self.assertEqual(start.get_line(), 1)

    def test_lexical_failures_have_source_locations(self: Self) -> None:
        """
        Verify lexical failures have source locations.

        :param self: This instance.
        """
        cases: List[str] = [
            '"unterminated',
            '"bad\\q"',
            '"a\nb"',
            '"a\\\nb"',
            '"""unterminated',
            "${missing",
            "${a${b}}",
            "${a\nb}",
            "a=@",
            "a=`bad`",
            'a="\x01"',
        ]
        text: str
        # Exercise each documented syntax case independently.
        for text in cases:
            with self.subTest(text=text):
                with self.assertRaisesRegex(HoconSyntaxError, "bad.conf:1:"):
                    tokenize(text, source_id="bad.conf")
