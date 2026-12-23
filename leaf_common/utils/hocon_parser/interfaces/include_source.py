from typing import Self


class IncludeSource:
    """Carry source text and a stable identity for diagnostics, relative loading, and cycle detection."""

    def __init__(self: Self, source_id: str, text: str) -> None:
        """
        Constructor.

        :param source_id: Nonempty canonical document identifier.
        :param text: Decoded source text.
        """
        self._source_id: str = source_id
        self._text: str = text

    def get_source_id(self: Self) -> str:
        """
        Return the stable identity of the included document.

        :param self: This source result.
        :return: Nonempty canonical document identifier.
        """
        return self._source_id

    def get_text(self: Self) -> str:
        """
        Return HOCON source text without opening any resource.

        :param self: This source result.
        :return: Decoded source text.
        """
        return self._text
