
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

from typing import Optional

from leaf_common.persistence.factory.abstract_persistence \
    import AbstractPersistence
from leaf_common.persistence.interface.persistence_mechanism \
    import PersistenceMechanism
from leaf_common.serialization.format.hocon_serialization_format \
    import HoconSerializationFormat
from leaf_common.serialization.interface.serialization_format \
    import SerializationFormat
from leaf_common.serialization.interface.dictionary_converter \
    import DictionaryConverter
from leaf_common.serialization.interface.reference_pruner \
    import ReferencePruner


class HoconPersistence(AbstractPersistence):
    """
    Implementation of the AbstractPersistence class which
    saves Hocon data for an object via some persistence mechanism.
    """

    # pylint: disable=too-many-arguments,too-many-positional-arguments
    def __init__(self, persistence_mechanism: PersistenceMechanism,
                 use_file_extension: Optional[str] = None,
                 reference_pruner: Optional[ReferencePruner] = None,
                 dictionary_converter: Optional[DictionaryConverter] = None, pretty: bool = True,
                 sanitize_keys: bool = False) -> None:
        """
        Constructor

        :param persistence_mechanism: the PersistenceMechanism to use
                for storage
        :param use_file_extension: Use the provided string instead of the
                standard file extension for the format. Default is None,
                indicating the standard file extension for the format should
                be used.
        :param reference_pruner: a ReferencePruner implementation
                that knows how to prune/graft repeated references
                throughout the object hierarchy
        :param dictionary_converter: A DictionaryConverter implementation
                that knows how to convert from a dictionary to the object type
                in question.
        :param pretty: a boolean which says whether the Hocon (output as JSON)
                is to be nicely formatted or not.  indent=4, sort_keys=True
        :param sanitize_keys: When True, restore() removes the quotation
                marks that pyhocon embeds in keys containing forbidden
                characters such as "." and ":" (e.g. "llama3.1").
                See the HoconSerializationFormat constructor for details.
                Default is False, preserving existing behavior.
        """

        super().__init__(persistence_mechanism,
                         use_file_extension=use_file_extension)
        self._serialization: SerializationFormat = HoconSerializationFormat(
            reference_pruner=reference_pruner,
            dictionary_converter=dictionary_converter,
            pretty=pretty,
            sanitize_keys=sanitize_keys)

    def get_serialization_format(self) -> SerializationFormat:
        """
        :return: The SerializationFormat instance to be used in persist()
                 and restore()
        """
        return self._serialization

    def get_file_extension(self) -> str:
        """
        :return: A string representing a file extension for the
                serialization method, including the ".",
                *or* a list of these strings that are considered valid
                file extensions.
        """
        return self._serialization.get_file_extension()
