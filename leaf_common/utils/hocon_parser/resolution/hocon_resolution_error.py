from dataclasses import dataclass
from typing import Self

from leaf_common.utils.hocon_parser.diagnostics.span import Span


@dataclass(eq=False)
class HoconResolutionError(ValueError):
    """Report include or value-resolution errors with a logical source range and actionable message."""

    message: str
    span: Span

    def __post_init__(self: Self) -> None:
        """
        Initialize the exception message from the supplied diagnostic fields.

        :param self: This resolution error.
        """
        super().__init__(
            f"{self.span.get_source_id()}:{self.span.get_start().get_line()}:"
            f"{self.span.get_start().get_column()}: {self.message}"
        )

    def get_message(self: Self) -> str:
        """
        Return the explanation without its location prefix.

        :param self: This resolution error.
        :return: Diagnostic explanation of the invalid input.
        """
        return self.message

    def get_span(self: Self) -> Span:
        """
        Return the location associated with this error.

        :param self: This resolution error.
        :return: Source range of the offending expression.
        """
        return self.span
