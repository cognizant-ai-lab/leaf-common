from collections.abc import Mapping, Sequence
from typing import Optional
from typing import Self
from typing import Union

type ConfigurationValue = (
    Optional[Union[str, int, float, bool, Mapping[str, ConfigurationValue], Sequence[ConfigurationValue]]]
)


class LookupResult:
    """Distinguish an absent substitution from a present value, including explicit null."""

    def __init__(self: Self, found: bool, value: ConfigurationValue = None) -> None:
        """
        Constructor.

        :param found: True for a present value, including None or an empty string.
        :param value: JSON-compatible value; meaningful only when is_found returns True.
        """
        self._found: bool = found
        self._value: ConfigurationValue = value

    def is_found(self: Self) -> bool:
        """
        Report whether the provider finds the requested path.

        :param self: This lookup result.
        :return: True for a present value, including None or an empty string.
        """
        return self._found

    def get_value(self: Self) -> ConfigurationValue:
        """
        Return the provider value without interpreting its content as HOCON.

        :param self: This lookup result.
        :return: JSON-compatible value; meaningful only when is_found returns True.
        """
        return self._value
