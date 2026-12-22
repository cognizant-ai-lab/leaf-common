from dataclasses import dataclass
from typing import Self


@dataclass(frozen=True, slots=True)
class IncludeSource:
    """Carry source text and a stable identity for diagnostics, relative loading, and cycle detection."""

    source_id: str
    text: str

    def get_source_id(self: Self) -> str:
        """
        Return the stable identity of the included document.

        :param self: This source result.
        :return: Nonempty canonical document identifier.
        """
        return self.source_id

    def get_text(self: Self) -> str:
        """
        Return HOCON source text without opening any resource.

        :param self: This source result.
        :return: Decoded source text.
        """
        return self.text
