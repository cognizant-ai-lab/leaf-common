import json
from typing import Any
from typing import Dict
from typing import List
from typing import Optional
from typing import Self

from leaf_common.utils.hocon_parser.diagnostics import HoconSyntaxError, Position, Span
from leaf_common.utils.hocon_parser.tokens import Token, TokenKind


class Lexer:
    """A single-use lexer. Newlines remain tokens because HOCON uses them as separators."""

    _PUNCTUATION = {
        "{": TokenKind.LEFT_BRACE,
        "}": TokenKind.RIGHT_BRACE,
        "[": TokenKind.LEFT_BRACKET,
        "]": TokenKind.RIGHT_BRACKET,
        "(": TokenKind.LEFT_PAREN,
        ")": TokenKind.RIGHT_PAREN,
        ",": TokenKind.COMMA,
        ":": TokenKind.COLON,
        "=": TokenKind.EQUALS,
    }
    _FORBIDDEN = set('$"\\`^?!@*&()')

    def __init__(self: Self, text: str, source_id: str = "<string>") -> None:
        """
        Initialize a single-use lexer over supplied text.

        :param self: This instance.
        :param text: Source text already in memory.
        :param source_id: Logical identifier used only in diagnostics.
        """
        self.text: str = text
        self.source_id: str = source_id
        self.offset: int = 0
        self.line: int = 1
        self.column: int = 1

    def _position(self: Self) -> Position:
        """
        Capture the current character offset and line coordinates.

        :param self: This instance.
        :return: Current immutable source position.
        """
        return Position(self.offset, self.line, self.column)

    def _advance(self: Self, end: int) -> None:
        """
        Advance source coordinates while counting CRLF as one line ending.

        :param self: This instance.
        :param end: Exclusive ending offset or source range.
        """
        char: str
        # Count one character for each pass over the consumed range.
        while self.offset < end:
            char = self.text[self.offset]
            if char == "\r":
                self.line += 1
                self.column = 1
            elif char == "\n":
                if self.offset == 0 or self.text[self.offset - 1] != "\r":
                    self.line += 1
                self.column = 1
            else:
                self.column += 1
            self.offset += 1

    def _emit(self: Self, kind: TokenKind, end: int, value: Optional[str] = None) -> Token:
        """
        Consume source text and create a token with its source range.

        :param self: This instance.
        :param kind: Lexical category for the emitted token.
        :param end: Exclusive ending offset or source range.
        :param value: Decoded value, or None to retain the original spelling.
        :return: Token containing spelling, decoded value, and source range.
        """
        start: Position = self._position()
        raw: str = self.text[self.offset: end]
        self._advance(end)
        stop: Position = self._position()
        span: Span = Span(self.source_id, start, stop)
        decoded: str = raw
        if value is not None:
            decoded = value
        return Token(kind, raw, decoded, span)

    def _error(self: Self, message: str) -> HoconSyntaxError:
        """
        Create a syntax error at the current source position.

        :param self: This instance.
        :param message: Diagnostic explanation of the invalid input.
        :return: Syntax error ready to raise.
        """
        position: Position = self._position()
        span: Span = Span(self.source_id, position, position)
        return HoconSyntaxError(message, span)

    def _quoted(self: Self) -> Token:
        """
        Decode one JSON-style quoted string.

        :param self: This instance.
        :return: Decoded string token.
        :raises HoconSyntaxError: Malformed or unterminated quoted text.
        """
        end: int = self.offset + 1
        char: str
        raw: str
        value: str
        details: Dict[str, Any]
        reason: Optional[str]
        error: HoconSyntaxError
        # Read one character for each pass until the closing quote.
        while end < len(self.text):
            char = self.text[end]
            if char in "\r\n":
                raise self._error("Unterminated quoted string; use triple quotes for multiline text")
            if char == '"':
                raw = self.text[self.offset: end + 1]
                try:
                    value = json.loads(raw)
                except json.JSONDecodeError as exc:
                    details = vars(exc)
                    reason = details.get("msg")
                    error = self._error(f"Invalid quoted string: {reason}")
                    raise error from exc
                return self._emit(TokenKind.STRING, end + 1, value)
            if char == "\\":
                if end + 1 < len(self.text) and self.text[end + 1] in "\r\n":
                    raise self._error("Backslash line continuation is not supported")
                end += 2
            else:
                end += 1
        raise self._error("Unterminated quoted string")

    def _multiline(self: Self) -> Token:
        """
        Read raw triple-quoted text using the final three closing quotes.

        :param self: This instance.
        :return: Raw multiline-string token.
        :raises HoconSyntaxError: Unterminated triple-quoted text.
        """
        closing: int = self.text.find('"""', self.offset + 3)
        if closing < 0:
            raise self._error("Unterminated triple-quoted string")
        end: int = closing + 3
        while end < len(self.text) and self.text[end] == '"':
            end += 1
        return self._emit(TokenKind.MULTILINE_STRING, end, self.text[self.offset + 3: end - 3])

    def _substitution(self: Self) -> Token:
        """
        Read substitution text without evaluating the reference.

        :param self: This instance.
        :return: Unresolved substitution token.
        :raises HoconSyntaxError: Nested, multiline, or unterminated substitution.
        """
        end: int = self.text.find("}", self.offset + 2)
        if end < 0:
            raise self._error("Unterminated substitution")
        value: str = self.text[self.offset + 2: end]
        if "{" in value or "\n" in value or "\r" in value:
            raise self._error("Nested or multiline substitutions are not supported")
        return self._emit(TokenKind.SUBSTITUTION, end + 1, value)

    def _bare(self: Self) -> Token:
        """
        Read an unquoted token until a delimiter or comment.

        :param self: This instance.
        :return: Unquoted token.
        :raises HoconSyntaxError: Unsupported unquoted character.
        """
        end: int = self.offset
        char: str
        # Read one character for each pass until a boundary.
        while end < len(self.text):
            char = self.text[end]
            if self._is_bare_boundary(char, end):
                break
            if ord(char) < 32:
                raise self._error("Control characters are not supported in unquoted text")
            end += 1
        if end == self.offset:
            raise self._error(f"Unexpected character {self.text[self.offset]!r}")
        return self._emit(TokenKind.BARE, end)

    def tokenize(self: Self) -> List[Token]:
        """
        Return tokens ending with EOF, excluding comments and horizontal whitespace.

        :param self: This instance.
        :return: Immutable token sequence including EOF.
        :raises HoconSyntaxError: Malformed or unsupported lexical input.
        """
        tokens: List[Token] = []
        char: str
        end: int
        token: Token
        punctuation: Optional[TokenKind]
        # Read one lexical item for each pass over the remaining text.
        while self.offset < len(self.text):
            char = self.text[self.offset]
            if char in "\r\n":
                end = self._newline_end()
                token = self._emit(TokenKind.NEWLINE, end)
                tokens.append(token)
            elif char.isspace() or char == "\ufeff":
                self._advance(self.offset + 1)
            elif char == "#" or self.text.startswith("//", self.offset):
                self._skip_comment()
            elif self.text.startswith('"""', self.offset):
                token = self._multiline()
                tokens.append(token)
            elif char == '"':
                token = self._quoted()
                tokens.append(token)
            elif self.text.startswith("${", self.offset):
                token = self._substitution()
                tokens.append(token)
            elif self.text.startswith("+=", self.offset):
                token = self._emit(TokenKind.APPEND, self.offset + 2)
                tokens.append(token)
            else:
                punctuation = self._PUNCTUATION.get(char)
                if punctuation is not None:
                    token = self._emit(punctuation, self.offset + 1)
                else:
                    token = self._bare()
                tokens.append(token)
        token = self._emit(TokenKind.EOF, self.offset)
        tokens.append(token)
        return list(tokens)

    @staticmethod
    def from_text(text: str, *, source_id: str = "<string>") -> List[Token]:
        """
        Tokenize in-memory text without opening the source identifier.

        :param text: Source text already in memory.
        :param source_id: Logical identifier used only in diagnostics.
        :return: Immutable token sequence including EOF.
        :raises HoconSyntaxError: Malformed or unsupported lexical input.
        """
        lexer: Lexer = Lexer(text, source_id)
        return lexer.tokenize()

    def _newline_end(self: Self) -> int:
        """
        Find the end of the line ending at the current position.

        :param self: This lexer.
        :return: Exclusive ending offset, counting CRLF as one line ending.
        """
        if self.text.startswith("\r\n", self.offset):
            return self.offset + 2
        return self.offset + 1

    def _skip_comment(self: Self) -> None:
        """
        Move the read position past a comment.

        :param self: This lexer.
        """
        end: int = self.offset
        # A comment continues to the end of the line.
        while end < len(self.text) and self.text[end] not in "\r\n":
            end += 1
        self._advance(end)

    def _is_bare_boundary(self: Self, char: str, offset: int) -> bool:
        """
        Identify whitespace, punctuation, or comment prefixes ending bare text.

        :param self: This lexer.
        :param char: Character at the candidate boundary.
        :param offset: Character offset used to recognize multi-character delimiters.
        :return: True when the current bare token must stop.
        """
        delimiter: bool = char in self._PUNCTUATION or char in self._FORBIDDEN or char in "\ufeff#"
        comment: bool = self.text.startswith("//", offset)
        append: bool = self.text.startswith("+=", offset)
        return char.isspace() or delimiter or comment or append


tokenize = Lexer.from_text
