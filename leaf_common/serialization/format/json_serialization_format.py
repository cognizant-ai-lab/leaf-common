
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
from typing import IO
from typing import Optional

from io import BytesIO
from json import dumps
from json import load
from os import SEEK_SET

from leaf_common.serialization.format.conversion_policy import ConversionPolicy
from leaf_common.serialization.interface.dictionary_converter import DictionaryConverter
from leaf_common.serialization.interface.reference_pruner import ReferencePruner
from leaf_common.serialization.interface.serialization_format import SerializationFormat


class JsonSerializationFormat(SerializationFormat):
    """
    An implementation of the Serialization interface which provides
    JSON Serializer and a Deserializer implementations under one roof.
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
        self.conversion_policy: ConversionPolicy = ConversionPolicy(
            reference_pruner=reference_pruner,
            dictionary_converter=dictionary_converter,
            pretty=pretty)

    def from_object(self, obj: Any) -> IO:
        """
        :param obj: The object to serialize
        :return: an open file-like object for streaming the serialized
                bytes.  Any file cursors should be set to the beginning
                of the data (ala seek to the beginning).
        """

        pruned_dict: Dict[str, Any] = self.conversion_policy.convert_from_object(obj)

        # See if JSON should be pretty or not
        indent: Optional[int] = None
        sort_keys: bool = False
        if self.conversion_policy.is_pretty():
            indent = 4
            sort_keys = True

        # Now convert the pruned dictionary to JSON
        json_str: str = dumps(pruned_dict, indent=indent, sort_keys=sort_keys)

        # Make a file-like object out of the JSON string
        byte_array: bytearray = bytearray(json_str, 'utf-8')
        fileobj: BytesIO = BytesIO(byte_array)
        fileobj.seek(0, SEEK_SET)

        return fileobj

    def to_object(self, fileobj: IO) -> Any:
        """
        :param fileobj: The file-like object to deserialize.
                It is expected that the file-like object be open and be
                pointing at the beginning of the data (ala seek to the
                beginning).

                After calling this method, the seek pointer will be at the end
                of the data. Closing of the fileobj is left to the caller.
        :return: the deserialized object
        """

        pruned_dict: Optional[Dict[str, Any]] = None
        if fileobj is not None:
            # Load the JSON into a dictionary
            pruned_dict = load(fileobj)

        obj: Any = self.conversion_policy.convert_to_object(pruned_dict)
        return obj

    def get_file_extension(self) -> str:
        """
        :return: A string representing a file extension for the
                serialization method, including the ".".
        """
        return ".json"
