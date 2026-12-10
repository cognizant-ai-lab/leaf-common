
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

from leaf_common.persistence.easy.abstract_easy_persistence \
    import AbstractEasyPersistence
from leaf_common.serialization.format.serialization_formats \
    import SerializationFormats
from leaf_common.serialization.interface.dictionary_converter \
    import DictionaryConverter


class EasyJsonPersistence(AbstractEasyPersistence):
    """
    A superclass for concrete Persistence implementation needs
    where a dictionary is to be persisted in JSON format.
    A bunch of common defaults are set up and some common
    extra behaviors on persist() and restore() are implemented.
    """

    # pylint: disable=too-many-arguments,too-many-positional-arguments
    def __init__(self, base_name: Optional[str] = None, folder: str = ".", must_exist: bool = False,
                 object_type: str = "dict", dictionary_converter: Optional[DictionaryConverter] = None,
                 use_file_extension: Optional[str] = None,
                 full_ref: Optional[str] = None) -> None:
        """
        Constructor.

        :param base_name: The base name of the file.
                This does *not* include the ".json" extension.
        :param folder: The folder in which the file is to be persisted.
        :param must_exist: Default False.  When True, an error is
                raised when the file does not exist upon restore()
                When False, the lack of a file to restore from is
                ignored and a dictionary value of None is returned
        :param object_type: A string indicating the type of object to be
                persisted. "dict" by default.
        :param dictionary_converter: An implementation of a DictionaryConverter
                to use when converting the JSON to/from a dictionary.
                Default value of None implies that a
                PassThroughDictionaryConverter will be used, which does not
                modify the dictionary at all.
        :param use_file_extension: Use the provided string instead of the
                standard file extension for the format. Default is None,
                indicating the standard file extension for the format should
                be used.
        :param full_ref: A full file reference to be broken apart into
                consituent pieces for purposes of persistence.
        """

        super().__init__(SerializationFormats.JSON,
                         base_name=base_name,
                         folder=folder,
                         must_exist=must_exist,
                         object_type=object_type,
                         dictionary_converter=dictionary_converter,
                         use_file_extension=use_file_extension,
                         full_ref=full_ref)
