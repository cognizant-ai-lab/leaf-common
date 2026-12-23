import math
import re
from typing import FrozenSet
from typing import List
from typing import Optional
from typing import Self
from typing import Union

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

    _IDENTIFIER: re.Pattern = re.compile("[A-Za-z_][A-Za-z_0-9-]*\\Z")
    _NUMBER: re.Pattern = re.compile("-?(?:0|[1-9][0-9]*)(?:\\.[0-9]+)?(?:[eE][+-]?[0-9]+)?\\Z")
    _ATOMS: FrozenSet[TokenKind] = frozenset(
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
        self.text: str = text
        self.source_id: str = source_id
        self.max_depth: int = max_depth
        self.tokens: List[Token] = tokenize(text, source_id=source_id)
        self.index: int = 0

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
        begin: Position = start.get_start()
        finish: Position = end.get_end()
        return Span(self.source_id, begin, finish)

    def _error(self: Self, message: str, token: Optional[Token] = None) -> HoconSyntaxError:
        """
        Create a syntax error at a supplied token or the current token.

        :param self: This instance.
        :param message: Diagnostic explanation of the invalid input.
        :param token: Offending token, or None to use the next token.
        :return: Syntax error ready to raise.
        """
        offender: Optional[Token] = token
        if offender is None:
            offender = self._peek()
        span: Span = offender.get_span()
        return HoconSyntaxError(message, span)

    def _newlines(self: Self) -> bool:
        """
        Consume consecutive newline tokens.

        :param self: This instance.
        :return: True if at least one newline is consumed.
        """
        found: bool = False
        token: Token = self._peek()
        kind: TokenKind = token.get_kind()
        # Consume one newline token for each pass.
        while kind == TokenKind.NEWLINE:
            self._take()
            found = True
            token = self._peek()
            kind = token.get_kind()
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
        token: Token = self._peek()
        kind: TokenKind = token.get_kind()
        if kind == TokenKind.LEFT_BRACKET:
            raise self._error("Root arrays are outside the supported subset")
        braced: bool = kind == TokenKind.LEFT_BRACE
        root: Object = self._object(1, braced=braced)
        self._newlines()
        token = self._peek()
        kind = token.get_kind()
        if kind != TokenKind.EOF:
            raise self._error("Unexpected content after the root object")
        end_span: Span = token.get_span()
        end: Position = end_span.get_end()
        start: Position = Position(0, 1, 1)
        span: Span = Span(self.source_id, start, end)
        return Document(root, span)

    def _separator(self: Self, closing: TokenKind) -> None:
        """
        Consume a comma or newline between entries and validate the delimiter.

        :param self: This instance.
        :param closing: Expected closing token after the final entry.
        :raises HoconSyntaxError: Missing delimiter or repeated comma.
        """
        closing_name: str = str(closing)
        token: Token = self._peek()
        kind: TokenKind = token.get_kind()
        if kind == TokenKind.COMMA:
            self._take()
            self._newlines()
            token = self._peek()
            kind = token.get_kind()
            if kind == TokenKind.COMMA:
                raise self._error("Repeated commas are not allowed")
        elif self._newlines():
            token = self._peek()
            kind = token.get_kind()
            if kind == TokenKind.COMMA:
                self._take()
                self._newlines()
        elif kind != closing:
            raise self._error(f"Expected a comma, newline, or {closing_name!r}")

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
        token: Token = self._peek()
        start: Span = token.get_span()
        if braced:
            self._take()
        closing: TokenKind = TokenKind.EOF
        if braced:
            closing = TokenKind.RIGHT_BRACE
        self._newlines()
        entries: List[Entry] = []
        kind: TokenKind
        value: str
        entry: Entry
        # Read one entry for each pass until the closing token.
        while True:
            token = self._peek()
            kind = token.get_kind()
            if kind == closing:
                break
            if kind == TokenKind.EOF:
                raise self._error("Unterminated object; expected '}'")
            value = token.get_value()
            if kind == TokenKind.BARE and value == "include":
                entry = self._include()
            else:
                entry = self._assignment(depth)
            entries.append(entry)
            self._separator(closing)
        end_token: Token = self._take()
        end: Span = end_token.get_span()
        span: Span = self._span(start, end)
        ordered: List[Entry] = list(entries)
        return Object(ordered, braced, span)

    def _include(self: Self) -> Include:
        """
        Parse an include target without opening the referenced document.

        :param self: This instance.
        :return: Unresolved include node.
        :raises HoconSyntaxError: Unsupported include target or modifier.
        """
        start_token: Token = self._take()
        start: Span = start_token.get_span()
        target: Token = self._peek()
        kind: TokenKind = target.get_kind()
        if kind != TokenKind.STRING:
            raise self._error('Only include "logical/path.hocon" is supported; include modifiers are unsupported')
        self._take()
        name: str = target.get_value()
        if not name or "://" in name or "*" in name or "?" in name:
            raise self._error(
                "Include targets must be non-empty logical names without URL schemes or wildcards", target
            )
        target_span: Span = target.get_span()
        span: Span = self._span(start, target_span)
        return Include(name, span)

    def _assignment(self: Self, depth: int) -> Assignment:
        """
        Parse a literal key, assignment operator, and syntax value.

        :param self: This instance.
        :param depth: Current object or array nesting depth.
        :return: Assignment preserving its operator and value.
        :raises HoconSyntaxError: Invalid key, operator, or value.
        """
        token: Token = self._take()
        kind: TokenKind = token.get_kind()
        name: str = token.get_value()
        key_span: Span = token.get_span()
        identifier: Optional[re.Match] = self._IDENTIFIER.fullmatch(name)
        key: Key
        if kind == TokenKind.STRING:
            key = Key(name, True, key_span)
        elif kind == TokenKind.BARE and identifier is not None:
            key = Key(name, False, key_span)
        else:
            raise self._error(
                "Expected a quoted key or simple identifier; dotted assignment keys are unsupported", token
            )
        self._newlines()
        operator: Token = self._peek()
        operator_kind: TokenKind = operator.get_kind()
        value: Value
        value_span: Span
        span: Span
        if operator_kind == TokenKind.LEFT_BRACE:
            value = self._value(depth)
            value_span = value.get_span()
            span = self._span(key_span, value_span)
            return Assignment(key, "shorthand", value, span)
        if operator_kind not in (TokenKind.COLON, TokenKind.EQUALS, TokenKind.APPEND):
            raise self._error("Expected ':', '=', '+=', or '{' after the key")
        self._take()
        self._newlines()
        value = self._value(depth)
        value_span = value.get_span()
        span = self._span(key_span, value_span)
        operator_text: str = operator.get_value()
        return Assignment(key, operator_text, value, span)

    def _array(self: Self, depth: int) -> Array:
        """
        Parse array values in source order.

        :param self: This instance.
        :param depth: Current object or array nesting depth.
        :return: Array of ordered syntax values.
        :raises HoconSyntaxError: Malformed or unterminated array.
        """
        self._depth(depth)
        start_token: Token = self._take()
        start: Span = start_token.get_span()
        self._newlines()
        elements: List[Value] = []
        token: Token
        kind: TokenKind
        element: Value
        # Read one element for each pass until the closing bracket.
        while True:
            token = self._peek()
            kind = token.get_kind()
            if kind == TokenKind.RIGHT_BRACKET:
                break
            if kind == TokenKind.EOF:
                raise self._error("Unterminated array; expected ']'")
            element = self._value(depth)
            elements.append(element)
            self._separator(TokenKind.RIGHT_BRACKET)
        end_token: Token = self._take()
        end: Span = end_token.get_span()
        span: Span = self._span(start, end)
        ordered: List[Value] = list(elements)
        return Array(ordered, span)

    def _value(self: Self, depth: int) -> Value:
        """
        Parse adjacent atoms and retain their exact separating text.

        :param self: This instance.
        :param depth: Current object or array nesting depth.
        :return: One value or a concatenation of adjacent values.
        :raises HoconSyntaxError: Missing or malformed value.
        """
        token: Token = self._peek()
        kind: TokenKind = token.get_kind()
        if kind not in self._ATOMS:
            raise self._error("Expected a value")
        atom: Value = self._atom(depth)
        parts: List[Value] = [atom]
        separators: List[str] = []
        gap: str
        # Join one adjacent atom for each pass and keep the text between them.
        while True:
            token = self._peek()
            kind = token.get_kind()
            if kind not in self._ATOMS:
                break
            gap = self._gap(parts[-1], token)
            separators.append(gap)
            atom = self._atom(depth)
            parts.append(atom)
        if len(parts) == 1:
            return parts[0]
        head: Value = parts[0]
        tail: Value = parts[-1]
        first: Span = head.get_span()
        last: Span = tail.get_span()
        span: Span = self._span(first, last)
        ordered: List[Value] = list(parts)
        gaps: List[str] = list(separators)
        return Concatenation(ordered, gaps, span)

    def _gap(self: Self, previous: Value, token: Token) -> str:
        """
        Return the exact source text between a parsed value and the next token.

        :param self: This parser.
        :param previous: Value that ends before the gap.
        :param token: Token that starts after the gap.
        :return: Original text that separates the two.
        """
        previous_span: Span = previous.get_span()
        previous_end: Position = previous_span.get_end()
        start_offset: int = previous_end.get_offset()
        next_span: Span = token.get_span()
        next_start: Position = next_span.get_start()
        stop_offset: int = next_start.get_offset()
        return self.text[start_offset: stop_offset]

    def _atom(self: Self, depth: int) -> Value:
        """
        Parse a single object, array, substitution, or primitive literal.

        :param self: This instance.
        :param depth: Current object or array nesting depth.
        :return: One syntax value.
        :raises HoconSyntaxError: Malformed substitution, nested value, or numeric literal.
        """
        token: Token = self._peek()
        kind: TokenKind = token.get_kind()
        if kind == TokenKind.LEFT_BRACE:
            return self._object(depth + 1)
        if kind == TokenKind.LEFT_BRACKET:
            return self._array(depth + 1)
        self._take()
        if kind == TokenKind.SUBSTITUTION:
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
        parser: Parser = Parser(text, source_id=source_id, max_depth=max_depth)
        return parser.parse()

    def _reference(self: Self, token: Token) -> Substitution:
        """
        Parse a simple or dotted substitution path.

        :param self: This parser.
        :param token: Substitution token containing the raw path.
        :return: Unresolved reference node.
        :raises HoconSyntaxError: The reference path uses unsupported syntax.
        """
        value: str = token.get_value()
        optional: bool = value.startswith("?")
        raw_path: str = value
        if optional:
            raw_path = value[1:]
        trimmed: str = raw_path.strip()
        path: List[str] = trimmed.split(".")
        part: str
        identifier: Optional[re.Match]
        # Validate each path segment before preserving the unresolved reference.
        for part in path:
            identifier = self._IDENTIFIER.fullmatch(part)
            if identifier is None:
                raise self._error(
                    "Substitutions require a simple or dotted identifier; quoted paths are unsupported", token
                )
        span: Span = token.get_span()
        return Substitution(path, optional, span)

    def _primitive(self: Self, token: Token) -> Literal:
        """
        Decode a primitive token while preserving its original spelling.

        :param self: This parser.
        :param token: String, number, boolean, null, or bare token.
        :return: Typed literal node.
        :raises HoconSyntaxError: A numeric literal exceeds supported limits.
        """
        kind: TokenKind = token.get_kind()
        value: str = token.get_value()
        raw: str = token.get_raw()
        span: Span = token.get_span()
        style: str = str(kind)
        if kind in (TokenKind.STRING, TokenKind.MULTILINE_STRING):
            return Literal(value, style, raw, span)
        if value in ("true", "false"):
            flag: bool = value == "true"
            return Literal(flag, "boolean", raw, span)
        if value == "null":
            return Literal(None, "null", raw, span)
        numeric: Optional[re.Match] = self._NUMBER.fullmatch(value)
        if numeric is not None:
            return self._number(token, value, raw, span)
        return Literal(value, "bare", raw, span)

    def _number(self: Self, token: Token, value: str, raw: str, span: Span) -> Literal:
        """
        Decode a numeric literal and reject values outside the supported range.

        :param self: This parser.
        :param token: Numeric token used to report the source location.
        :param value: Decoded numeric spelling.
        :param raw: Original source spelling.
        :param span: Source range of the token.
        :return: Numeric literal node.
        :raises HoconSyntaxError: A numeric literal exceeds supported limits.
        """
        is_float: bool = False
        number: Union[int, float] = 0
        character: str
        # Decimal and exponent markers select floating-point conversion.
        for character in ".eE":
            if character in value:
                is_float = True
        try:
            if is_float:
                number = float(value)
            else:
                number = int(value)
        except ValueError as exc:
            raise self._error("Numeric literal exceeds supported limits", token) from exc
        if is_float and not math.isfinite(number):
            raise self._error("Numeric literal is outside the finite float range", token)
        return Literal(number, "number", raw, span)


parse = Parser.from_text
