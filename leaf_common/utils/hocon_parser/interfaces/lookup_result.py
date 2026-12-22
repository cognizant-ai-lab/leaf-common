from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Self

type ConfigurationValue = (
    str | int | float | bool | None | Mapping[str, ConfigurationValue] | Sequence[ConfigurationValue]
)


@dataclass(frozen=True, slots=True)
class LookupResult:
    """Distinguish an absent substitution from a present value, including explicit null."""

    found: bool
    value: ConfigurationValue = None

    def is_found(self: Self) -> bool:
        """
        Report whether the provider finds the requested path.

        :param self: This lookup result.
        :return: True for a present value, including None or an empty string.
        """
        return self.found

    def get_value(self: Self) -> ConfigurationValue:
        """
        Return the provider value without interpreting its content as HOCON.

        :param self: This lookup result.
        :return: JSON-compatible value; meaningful only when is_found returns True.
        """
        return self.value
