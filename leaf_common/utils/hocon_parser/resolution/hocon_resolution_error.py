from typing import Self

from leaf_common.utils.hocon_parser.diagnostics.position import Position
from leaf_common.utils.hocon_parser.diagnostics.span import Span


class HoconResolutionError(ValueError):
    """Report include or value-resolution errors with a logical source range and actionable message."""

    def __init__(self: Self, message: str, span: Span) -> None:
        """
        Constructor.

        :param message: Diagnostic explanation of the invalid input.
        :param span: Source range of the offending expression.
        """
        self._message: str = message
        self._span: Span = span
        source_id: str = span.get_source_id()
        start: Position = span.get_start()
        line: int = start.get_line()
        column: int = start.get_column()
        text: str = f"{source_id}:{line}:{column}: {message}"
        super().__init__(text)

    def get_message(self: Self) -> str:
        """
        Return the explanation without its location prefix.

        :param self: This resolution error.
        :return: Diagnostic explanation of the invalid input.
        """
        return self._message

    def get_span(self: Self) -> Span:
        """
        Return the location associated with this error.

        :param self: This resolution error.
        :return: Source range of the offending expression.
        """
        return self._span
