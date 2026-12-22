from enum import StrEnum


class TokenKind(StrEnum):
    """Name the lexical categories accepted by the syntax parser."""

    STRING = "string"
    MULTILINE_STRING = "multiline_string"
    BARE = "bare"
    SUBSTITUTION = "substitution"
    NEWLINE = "newline"
    LEFT_BRACE = "{"
    RIGHT_BRACE = "}"
    LEFT_BRACKET = "["
    RIGHT_BRACKET = "]"
    LEFT_PAREN = "("
    RIGHT_PAREN = ")"
    COMMA = ","
    COLON = ":"
    EQUALS = "="
    APPEND = "+="
    EOF = "eof"
