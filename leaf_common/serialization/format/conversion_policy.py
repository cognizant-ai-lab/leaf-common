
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
from typing import Optional

from leaf_common.serialization.interface.dictionary_converter import DictionaryConverter
from leaf_common.serialization.interface.reference_pruner import ReferencePruner


class ConversionPolicy():
    """
    Common code for passing an object through a ReferencePruner and
    DictionaryConverter.
    """

    def __init__(self, reference_pruner: Optional[ReferencePruner] = None,
                 dictionary_converter: Optional[DictionaryConverter] = None,
                 pretty: bool = True) -> None:
        """
        Constructor.

        :param reference_pruner: A ReferencePruner implementation
                that knows how to prune/graft repeated references
                throughout the object hierarchy
        :param dictionary_converter: A DictionaryConverter implementation
                that knows how to convert from a dictionary to the object type
                in question.
        :param pretty: a boolean which says whether the output is to be
                nicely formatted or not.  Try for: indent=4, sort_keys=True
        """
        self._reference_pruner: ReferencePruner = reference_pruner
        self._dictionary_converter: DictionaryConverter = dictionary_converter
        self._pretty: bool = pretty

    def is_pretty(self) -> bool:
        """
        :return: Whether or not the output should be pretty
        """
        return self._pretty

    def convert_from_object(self, obj: Any) -> Dict[str, Any]:
        """
        :param obj: The object to convert into a pruned dictionary
        :return: a pruned dictionary representation of the object
        """

        # Prune the object of duplicate references
        pruned_obj: Any = obj
        if self._reference_pruner is not None:
            pruned_obj = self._reference_pruner.prune(obj)

        pruned_dict: Optional[Dict[str, Any]] = None
        if self._dictionary_converter is not None:
            pruned_dict = self._dictionary_converter.to_dict(pruned_obj)
        elif isinstance(pruned_obj, dict):
            pruned_dict = pruned_obj
        else:
            pruned_dict = pruned_obj.__dict__

        return pruned_dict

    def convert_to_object(self, pruned_dict: Dict[str, Any]) -> Any:
        """
        :param pruned_dict: The pruned dictionary that is to
                be converted back into the object.
                Can be None.
        :return: the deserialized object
        """

        # Assume the input is a pruned dictionary. Convert it back to an object
        pruned_obj: Any = None
        if self._dictionary_converter is not None:
            pruned_obj = self._dictionary_converter.from_dict(pruned_dict)
        else:
            # No DictionaryConverter
            pruned_obj = pruned_dict

        # Graft duplicate references back onto the object
        obj: Any = pruned_obj
        if self._reference_pruner is not None:
            obj = self._reference_pruner.graft(pruned_obj)

        return obj
