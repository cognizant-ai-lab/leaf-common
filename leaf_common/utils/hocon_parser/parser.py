import math
import re
from typing import Self

from leaf_common.utils.hocon_parser.ast import (
    Array,
    Assignment,
    Concatenation,
    Document,
    Entry,
    Include,
    Key,
    Literal,
    Object,
    Substitution,
    Value,
)
from leaf_common.utils.hocon_parser.diagnostics import HoconSyntaxError, Position, Span
from leaf_common.utils.hocon_parser.lexer import tokenize
from leaf_common.utils.hocon_parser.tokens import Token, TokenKind


class Parser:
    """Recursive-descent parser for the documented stage-one syntax contract."""

    _IDENTIFIER = re.compile("[A-Za-z_][A-Za-z_0-9-]*\\Z")
    _NUMBER = re.compile("-?(?:0|[1-9][0-9]*)(?:\\.[0-9]+)?(?:[eE][+-]?[0-9]+)?\\Z")
    _ATOMS = frozenset(
        {
            TokenKind.STRING,
            TokenKind.MULTILINE_STRING,
            TokenKind.BARE,
            TokenKind.SUBSTITUTION,
            TokenKind.LEFT_BRACE,
            TokenKind.LEFT_BRACKET,
        }
    )

    def __init__(self: Self, text: str, *, source_id: str = "<string>", max_depth: int = 128) -> None:
        """
        Initialize parsing state and validate the nesting limit.

        :param self: This instance.
        :param text: Source text already in memory.
        :param source_id: Logical identifier used only in diagnostics.
        :param max_depth: Maximum nesting depth, from 1 through 128.
        :raises HoconSyntaxError: Malformed lexical input.
        :raises ValueError: The nesting limit is outside 1 through 128.
        """
        if not 1 <= max_depth <= 128:
            raise ValueError("max_depth must be between 1 and 128")
        self.text = text
        self.source_id = source_id
        self.max_depth = max_depth
        self.tokens = tokenize(text, source_id=source_id)
        self.index = 0

    def _peek(self: Self) -> Token:
        """
        Return the next token without consuming it.

        :param self: This instance.
        :return: Next token without changing parser state.
        """
        return self.tokens[self.index]

    def _take(self: Self) -> Token:
        """
        Consume the next token while retaining the EOF sentinel.

        :param self: This instance.
        :return: Consumed token, or the persistent EOF sentinel.
        """
        token: Token = self._peek()
        if token.get_kind() != TokenKind.EOF:
            self.index += 1
        return token

    def _span(self: Self, start: Span, end: Span) -> Span:
        """
        Combine the start and end of two source ranges.

        :param self: This instance.
        :param start: Source range supplying the inclusive start.
        :param end: Exclusive ending offset or source range.
        :return: Combined source range.
        """
        return Span(self.source_id, start.get_start(), end.get_end())

    def _error(self: Self, message: str, token: Token | None = None) -> HoconSyntaxError:
        """
        Create a syntax error at a supplied token or the current token.

        :param self: This instance.
        :param message: Diagnostic explanation of the invalid input.
        :param token: Offending token, or None to use the next token.
        :return: Syntax error ready to raise.
        """
        return HoconSyntaxError(message, (token or self._peek()).get_span())

    def _newlines(self: Self) -> bool:
        """
        Consume consecutive newline tokens.

        :param self: This instance.
        :return: True if at least one newline is consumed.
        """
        found = False
        while self._peek().get_kind() == TokenKind.NEWLINE:
            self._take()
            found = True
        return found

    def _depth(self: Self, depth: int) -> None:
        """
        Reject nesting beyond the configured limit.

        :param self: This instance.
        :param depth: Current object or array nesting depth.
        :raises HoconSyntaxError: Nesting exceeds the configured limit.
        """
        if depth > self.max_depth:
            raise self._error(f"Maximum nesting depth of {self.max_depth} exceeded")

    def parse(self: Self) -> Document:
        """
        Parse the root object without loading includes or resolving references.

        :param self: This instance.
        :return: Document with ordered, unresolved syntax nodes.
        :raises HoconSyntaxError: Malformed or unsupported syntax.
        """
        self._newlines()
        if self._peek().get_kind() == TokenKind.LEFT_BRACKET:
            raise self._error("Root arrays are outside the supported subset")
        root: Object = self._object(1, braced=self._peek().get_kind() == TokenKind.LEFT_BRACE)
        self._newlines()
        if self._peek().get_kind() != TokenKind.EOF:
            raise self._error("Unexpected content after the root object")
        return Document(root, Span(self.source_id, Position(0, 1, 1), self._peek().get_span().get_end()))

    def _separator(self: Self, closing: TokenKind) -> None:
        """
        Consume a comma or newline between entries and validate the delimiter.

        :param self: This instance.
        :param closing: Expected closing token after the final entry.
        :raises HoconSyntaxError: Missing delimiter or repeated comma.
        """
        if self._peek().get_kind() == TokenKind.COMMA:
            self._take()
            self._newlines()
            if self._peek().get_kind() == TokenKind.COMMA:
                raise self._error("Repeated commas are not allowed")
        elif self._newlines():
            if self._peek().get_kind() == TokenKind.COMMA:
                self._take()
                self._newlines()
        elif self._peek().get_kind() != closing:
            raise self._error(f"Expected a comma, newline, or {str(closing)!r}")

    def _object(self: Self, depth: int, *, braced: bool = True) -> Object:
        """
        Parse ordered object entries without merging duplicate keys.

        :param self: This instance.
        :param depth: Current object or array nesting depth.
        :param braced: Whether explicit braces enclose this object.
        :return: Object with ordered entries.
        :raises HoconSyntaxError: Malformed or unterminated object.
        """
        self._depth(depth)
        start: Span = self._peek().get_span()
        if braced:
            self._take()
        closing: TokenKind = TokenKind.RIGHT_BRACE if braced else TokenKind.EOF
        self._newlines()
        entries: list[Entry] = []
        while self._peek().get_kind() != closing:
            if self._peek().get_kind() == TokenKind.EOF:
                raise self._error("Unterminated object; expected '}'")
            if self._peek().get_kind() == TokenKind.BARE and self._peek().get_value() == "include":
                entries.append(self._include())
            else:
                entries.append(self._assignment(depth))
            self._separator(closing)
        end: Span = self._take().get_span()
        return Object(tuple(entries), braced, self._span(start, end))

    def _include(self: Self) -> Include:
        """
        Parse an include target without opening the referenced document.

        :param self: This instance.
        :return: Unresolved include node.
        :raises HoconSyntaxError: Unsupported include target or modifier.
        """
        start: Span = self._take().get_span()
        target: Token = self._peek()
        if target.get_kind() != TokenKind.STRING:
            raise self._error('Only include "logical/path.hocon" is supported; include modifiers are unsupported')
        self._take()
        if (
            not target.get_value()
            or "://" in target.get_value()
            or "*" in target.get_value()
            or ("?" in target.get_value())
        ):
            raise self._error(
                "Include targets must be non-empty logical names without URL schemes or wildcards", target
            )
        return Include(target.get_value(), self._span(start, target.get_span()))

    def _assignment(self: Self, depth: int) -> Assignment:
        """
        Parse a literal key, assignment operator, and syntax value.

        :param self: This instance.
        :param depth: Current object or array nesting depth.
        :return: Assignment preserving its operator and value.
        :raises HoconSyntaxError: Invalid key, operator, or value.
        """
        token: Token = self._take()
        key: Key
        if token.get_kind() == TokenKind.STRING:
            key = Key(token.get_value(), True, token.get_span())
        elif token.get_kind() == TokenKind.BARE and self._IDENTIFIER.fullmatch(token.get_value()):
            key = Key(token.get_value(), False, token.get_span())
        else:
            raise self._error(
                "Expected a quoted key or simple identifier; dotted assignment keys are unsupported", token
            )
        self._newlines()
        operator: Token = self._peek()
        value: Value
        if operator.get_kind() == TokenKind.LEFT_BRACE:
            value = self._value(depth)
            return Assignment(key, "shorthand", value, self._span(key.get_span(), value.get_span()))
        if operator.get_kind() not in (TokenKind.COLON, TokenKind.EQUALS, TokenKind.APPEND):
            raise self._error("Expected ':', '=', '+=', or '{' after the key")
        self._take()
        self._newlines()
        value = self._value(depth)
        return Assignment(key, operator.get_value(), value, self._span(key.get_span(), value.get_span()))

    def _array(self: Self, depth: int) -> Array:
        """
        Parse array values in source order.

        :param self: This instance.
        :param depth: Current object or array nesting depth.
        :return: Array of ordered syntax values.
        :raises HoconSyntaxError: Malformed or unterminated array.
        """
        self._depth(depth)
        start: Span = self._take().get_span()
        self._newlines()
        elements: list[Value] = []
        while self._peek().get_kind() != TokenKind.RIGHT_BRACKET:
            if self._peek().get_kind() == TokenKind.EOF:
                raise self._error("Unterminated array; expected ']'")
            elements.append(self._value(depth))
            self._separator(TokenKind.RIGHT_BRACKET)
        end: Span = self._take().get_span()
        return Array(tuple(elements), self._span(start, end))

    def _value(self: Self, depth: int) -> Value:
        """
        Parse adjacent atoms and retain their exact separating text.

        :param self: This instance.
        :param depth: Current object or array nesting depth.
        :return: One value or a concatenation of adjacent values.
        :raises HoconSyntaxError: Missing or malformed value.
        """
        if self._peek().get_kind() not in self._ATOMS:
            raise self._error("Expected a value")
        parts: list[Value] = [self._atom(depth)]
        separators: list[str] = []
        while self._peek().get_kind() in self._ATOMS:
            separators.append(
                self.text[
                    parts[-1].get_span().get_end().get_offset(): self._peek().get_span().get_start().get_offset()
                ]
            )
            parts.append(self._atom(depth))
        if len(parts) == 1:
            return parts[0]
        return Concatenation(tuple(parts), tuple(separators), self._span(parts[0].get_span(), parts[-1].get_span()))

    def _atom(self: Self, depth: int) -> Value:
        """
        Parse a single object, array, substitution, or primitive literal.

        :param self: This instance.
        :param depth: Current object or array nesting depth.
        :return: One syntax value.
        :raises HoconSyntaxError: Malformed substitution, nested value, or numeric literal.
        """
        token: Token = self._peek()
        if token.get_kind() == TokenKind.LEFT_BRACE:
            return self._object(depth + 1)
        if token.get_kind() == TokenKind.LEFT_BRACKET:
            return self._array(depth + 1)
        self._take()
        if token.get_kind() == TokenKind.SUBSTITUTION:
            return self._reference(token)
        return self._primitive(token)

    @staticmethod
    def from_text(text: str, *, source_id: str = "<string>", max_depth: int = 128) -> Document:
        """
        Parse in-memory text into an immutable syntax tree.

        :param text: Source text already in memory.
        :param source_id: Logical identifier used only in diagnostics.
        :param max_depth: Maximum nesting depth, from 1 through 128.
        :return: Parsed syntax document.
        :raises HoconSyntaxError: Malformed or unsupported syntax.
        :raises ValueError: The nesting limit is outside 1 through 128.
        """
        return Parser(text, source_id=source_id, max_depth=max_depth).parse()

    def _reference(self: Self, token: Token) -> Substitution:
        """
        Parse a simple or dotted substitution path.

        :param self: This parser.
        :param token: Substitution token containing the raw path.
        :return: Unresolved reference node.
        :raises HoconSyntaxError: The reference path uses unsupported syntax.
        """
        optional: bool = token.get_value().startswith("?")
        raw_path: str = token.get_value()[1:] if optional else token.get_value()
        path: tuple[str, ...] = tuple(raw_path.strip().split("."))
        part: str
        # Validate each path segment before preserving the unresolved reference.
        for part in path:
            if not self._IDENTIFIER.fullmatch(part):
                raise self._error(
                    "Substitutions require a simple or dotted identifier; quoted paths are unsupported", token
                )
        return Substitution(path, optional, token.get_span())

    def _primitive(self: Self, token: Token) -> Literal:
        """
        Decode a primitive token while preserving its original spelling.

        :param self: This parser.
        :param token: String, number, boolean, null, or bare token.
        :return: Typed literal node.
        :raises HoconSyntaxError: A numeric literal exceeds supported limits.
        """
        if token.get_kind() in (TokenKind.STRING, TokenKind.MULTILINE_STRING):
            return Literal(token.get_value(), str(token.get_kind()), token.get_raw(), token.get_span())
        if token.get_value() in ("true", "false"):
            return Literal(token.get_value() == "true", "boolean", token.get_raw(), token.get_span())
        if token.get_value() == "null":
            return Literal(None, "null", token.get_raw(), token.get_span())
        if self._NUMBER.fullmatch(token.get_value()):
            try:
                is_float = False
                character: str
                # Decimal and exponent markers select floating-point conversion.
                for character in ".eE":
                    if character in token.get_value():
                        is_float = True
                number: int | float = float(token.get_value()) if is_float else int(token.get_value())
            except ValueError as exc:
                raise self._error("Numeric literal exceeds supported limits", token) from exc
            if is_float and (not math.isfinite(number)):
                raise self._error("Numeric literal is outside the finite float range", token)
            return Literal(number, "number", token.get_raw(), token.get_span())
        return Literal(token.get_value(), "bare", token.get_raw(), token.get_span())


parse = Parser.from_text
