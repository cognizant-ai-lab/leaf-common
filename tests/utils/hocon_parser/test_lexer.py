import unittest
from typing import Self

from leaf_common.utils.hocon_parser import HoconSyntaxError, tokenize
from leaf_common.utils.hocon_parser.tokens import Token, TokenKind


class TestLexer(unittest.TestCase):
    """Verify Lexer behavior and public diagnostics."""

    def test_comments_are_not_recognized_inside_strings(self: Self) -> None:
        """
        Verify comments are not recognized inside strings.

        :param self: This instance.
        """
        tokens: tuple[Token, ...] = tokenize('a = "https://example/#fragment" # outside\nb = "//literal" // outside\n')
        strings: list[str] = []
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
        token: Token = tokenize(text)[0]
        self.assertEqual(token.get_kind(), TokenKind.MULTILINE_STRING)
        self.assertEqual(token.get_value(), text[3:-3])

    def test_escaped_quote_does_not_end_string(self: Self) -> None:
        """
        Verify escaped quote does not end string.

        :param self: This instance.
        """
        token: Token = tokenize('"say \\"hi\\"; regex \\\\s+; newline \\n; unicode \\u263a"')[0]
        self.assertEqual(token.get_value(), 'say "hi"; regex \\s+; newline \n; unicode ☺')

    def test_final_three_quotes_close_a_multiline_string(self: Self) -> None:
        """
        Verify final three quotes close a multiline string.

        :param self: This instance.
        """
        count: int
        # Cover the distinct closing-quote run lengths.
        for count in (3, 4, 5):
            with self.subTest(quotes=count):
                token: Token = tokenize('"""text' + '"' * count)[0]
                self.assertEqual(token.get_value(), "text" + '"' * (count - 3))

    def test_newline_tokens_and_unicode_character_positions(self: Self) -> None:
        """
        Verify newline tokens and unicode character positions.

        :param self: This instance.
        """
        text: str = '# note\r\na="☕"\r\nb=2\n'
        tokens: tuple[Token, ...] = tokenize(text, source_id="memory/main.conf")
        b: Token | None = None
        token: Token
        # Check token content and locations without relying on concrete node classes.
        for token in tokens:
            if token.get_raw() == "b":
                b: Token | None = token
                break
        self.assertIsNotNone(b)
        self.assertEqual((b.get_span().get_start().get_line(), b.get_span().get_start().get_column()), (3, 1))
        self.assertEqual(b.get_span().get_start().get_offset(), text.index("b="))
        self.assertEqual(b.get_span().get_source_id(), "memory/main.conf")
        self.assertEqual(tokens[-1].get_span().get_start().get_offset(), len(text))
        self.assertEqual(tokens[-1].get_span().get_start().get_line(), 4)

    def test_spans_slice_original_spelling(self: Self) -> None:
        """
        Verify spans slice original spelling.

        :param self: This instance.
        """
        text: str = '\ufeff a="x\\n"\n b=${?name}\n c="""two\nlines"""'
        token: Token
        # Check token content and locations without relying on concrete node classes.
        for token in tokenize(text):
            with self.subTest(token=token.get_kind()):
                self.assertEqual(
                    text[token.get_span().get_start().get_offset(): token.get_span().get_end().get_offset()],
                    token.get_raw(),
                )

    def test_empty_input_has_eof(self: Self) -> None:
        """
        Verify empty input has eof.

        :param self: This instance.
        """
        tokens: tuple[Token, ...] = tokenize("")
        self.assertEqual(len(tokens), 1)
        self.assertEqual(tokens[0].get_kind(), TokenKind.EOF)
        self.assertEqual(tokens[0].get_span().get_start().get_line(), 1)

    def test_lexical_failures_have_source_locations(self: Self) -> None:
        """
        Verify lexical failures have source locations.

        :param self: This instance.
        """
        cases: list[str] = [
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
