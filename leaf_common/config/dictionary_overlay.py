
# Copyright © 2019-2026 Cognizant Technology Solutions Corp, www.cognizant.com.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# END COPYRIGHT
from typing import Any
from typing import Dict
from typing import List
from typing import Optional
from typing import Set


class DictionaryOverlay():
    """
    Policy class assisting with deep dictionary updates.
    """

    def overlay(self, basis: Dict[str, Any], overlay: Dict[str, Any],
                allow_overlay_only_items: bool = True) -> Dict[str, Any]:
        """
        :param basis: The basis dictionary to be overlayed.
                        Unmodified on exit.
        :param overlay: The overlay dictionary.
                        Unmodified on exit.
        :param allow_overlay_only_items:
                             True, if we allow some keys from "overlay"
                                   not to be present in "basis",
                             False otherwise. In this case, if such keys are found,
                             we raise ValueError exception.
        :return: A new dictionary whose keys are the union of all
                keys between the two dictionaries and whose values
                favor the contents of the overlay dictionary.
                In the case where values in both the basis and overlay
                are both dictionaries, this method recurses.
        """

        overlay_only_items: Set[str] = set()
        result: Dict[str, Any] = self._do_overlay(basis, overlay, overlay_only_items, '')
        # Now, let's check if we had items present in "overlay"
        # but not in "basis" dictionary.
        # If YES - always print out warning message;
        # and if we don't allow overlay-only items, raise an exception.
        if len(overlay_only_items) > 0 and not allow_overlay_only_items:
            separator: str = ", "
            overlay_only_list: List[str] = sorted(list(overlay_only_items))
            message: str = separator.join(overlay_only_list)
            raise ValueError(f"overlay items not present in basis: {message}")
        return result

    def _do_overlay(self, basis: Dict[str, Any], overlay: Dict[str, Any],
                    overlay_only_items: Set[str], items_prefix: str) -> Dict[str, Any]:
        """
        :param basis: The basis dictionary to be overlayed.
                        Unmodified on exit.
        :param overlay: The overlay dictionary.
                        Unmodified on exit.
        :param overlay_only_items: set of dictionary keys
                                found in "overlay" but not in "basis".
                                This could be modified on exit.
        :param items_prefix: for keys to be put in "overlay_only_items",
                             prefix them with "items_prefix" for better diagnostics.
        :return: A new dictionary whose keys are the union of all
                keys between the two dictionaries and whose values
                favor the contents of the overlay dictionary.
                In the case where values in both the basis and overlay
                are both dictionaries, this method recurses.
        """

        # Preliminary argument checking
        if basis is None and overlay is None:
            return None

        use_basis: Dict[str, Any] = basis
        if basis is None:
            use_basis = {}

        if not isinstance(use_basis, dict):
            raise ValueError("basis is not a dictionary")

        use_overlay: Dict[str, Any] = overlay
        if overlay is None:
            use_overlay = {}

        if not isinstance(use_overlay, dict):
            raise ValueError("overlay is not a dictionary")

        # Do not modify any incoming arguments
        result: Dict[str, Any] = {}
        result.update(use_basis)

        key: Optional[str] = None
        for key in use_overlay.keys():

            # Any key we do not have, we just copy over the value from overlay.
            if key not in use_basis.keys():
                result[key] = use_overlay[key]
                add_key: str = items_prefix + key
                overlay_only_items.add(add_key)
                continue

            basis_value: Any = use_basis.get(key)
            overlay_value: Any = use_overlay.get(key)

            if basis_value is not None and overlay_value is not None:
                # Adjust overlay value type here:
                # if "basis" contains say A = 3 and overlay contains A = '3',
                # we try to convert overlay string to numeric type
                # by parsing it. This takes care of situation
                # when overlay value comes from environment variable,
                # which is always a string.
                overlay_value: Any = self._convert_overlay_value(basis_value, overlay_value)

            # By default, the result value for the key will be the overlay
            # value itself.
            result_value: Any = overlay_value

            # ... except if both values are dictionaries.
            # In that case, recurse.
            if isinstance(basis_value, dict) and \
               isinstance(overlay_value, dict):
                result_value = self._do_overlay(basis_value,
                                                overlay_value,
                                                overlay_only_items,
                                                f"{items_prefix}{key}.")

            result[key] = result_value

        return result

    def _convert_overlay_value(self, basis_value: Any, overlay_value: Any) -> Any:
        """
        Given basis value from configuration and overlay value
        we need to replace it with, convert overlay value if necessary.
        If overlay value is a string and target basis value
        is numeric/boolean, we expect the overlay string to represent
        the correct value and parse it accordingly.

        :param basis_value: basis configuration value
        :param overlay_value: value taken from configuration overlay
        :return: converted overlay value to override basis value
                 in configuration.
        """

        use_value: Any = overlay_value
        if isinstance(overlay_value, str):
            string_value: str = overlay_value
            if isinstance(basis_value, bool):
                use_value = bool(string_value.strip().lower() == 'true')
            elif isinstance(basis_value, int):
                use_value = int(float(string_value))
            elif isinstance(basis_value, float):
                use_value = float(string_value)
        return use_value
