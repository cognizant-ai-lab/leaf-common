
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
from typing import IO
from typing import List
from typing import Optional

from os.path import join

from leaf_common.persistence.interface.persistence_mechanism import PersistenceMechanism
from leaf_common.serialization.interface.file_extension_provider import FileExtensionProvider


class AbstractPersistenceMechanism(PersistenceMechanism):
    """
    Abstract class for a particular mechanism of persistence.

    Implementations should only need to override the two methods:
        open_source_for_read(read_to_fileobj)
        open_dest_for_write(send_from_fileobj)
    """

    def __init__(self, folder: str, base_name: str, must_exist: bool = True) -> None:
        """
        Constructor

        :param folder: directory where file is stored
        :param base_name: base file name for persistence
        :param must_exist: Default True.  When False, if the file does
                not exist upon restore() no exception is raised.
                When True, an exception is raised.
        """

        super().__init__()

        self.folder: str = folder
        self.base_name: str = base_name
        self._must_exist: bool = must_exist

    def open_source_for_read(self, read_to_fileobj: IO,
                             file_extension_provider: Optional[FileExtensionProvider] = None,
                             file_reference: Optional[str] = None) -> Any:
        """
        See PersistenceMechanism.open_source_for_read() for details.
        """
        raise NotImplementedError

    def open_dest_for_write(self, send_from_fileobj: IO,
                            file_extension_provider: Optional[FileExtensionProvider] = None,
                            file_reference: Optional[str] = None) -> IO:
        """
        See PersistenceMechanism.open_source_for_read() for details.
        """
        raise NotImplementedError

    def must_exist(self) -> bool:
        """
        :return: False if its OK for a file not to exist.
                 True if a file must exist.
        """
        return self._must_exist

    def get_path(self, file_extension_provider: Optional[FileExtensionProvider] = None,
                 file_reference: Optional[str] = None) -> str:
        """
        :param file_extension_provider:
                An implementation of the FileExtensionProvider interface
                which is often related to the Serialization implementation.
        :param file_reference: An optional file reference string to override
                any file settings fixed at construct time. Default of None
                indicates to resort to implementation's fixed file reference
                settings.
        :return: the full path of the entity to store
        """
        # First determine the path from any fixed settings
        fixed_settings_path: str = self.folder
        if self.base_name is not None:
            fixed_settings_path = join(self.folder, self.base_name)

        file_extension: str = ""
        if file_extension_provider is not None:
            provided_extension: str | List[str] = file_extension_provider.get_file_extension()
            if isinstance(provided_extension, list):
                # A list holds all valid extensions. Use the first one to make the path.
                if len(provided_extension) > 0:
                    file_extension = provided_extension[0]
            else:
                file_extension = provided_extension

        path: str = fixed_settings_path + file_extension

        # Examine the optional file reference to see which fixed pieces
        # we need to adopt
        if file_reference is not None:

            file_reference_path: str = file_reference
            if not file_reference.startswith("/"):
                # Not an Absolute path. Use our folder
                file_reference_path = join(self.folder, file_reference)

            if not file_reference_path.endswith(file_extension):
                # No file extension, only basename. Use ours
                file_reference_path = file_reference_path + file_extension

            path = file_reference_path

        return path
