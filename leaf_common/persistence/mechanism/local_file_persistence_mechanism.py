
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
from typing import IO
from typing import Optional

from io import StringIO
from logging import getLogger
from logging import Logger
from os import makedirs
from os.path import dirname

from leaf_common.persistence.mechanism.abstract_persistence_mechanism \
    import AbstractPersistenceMechanism
from leaf_common.serialization.interface.file_extension_provider \
    import FileExtensionProvider


class LocalFilePersistenceMechanism(AbstractPersistenceMechanism):
    """
    Implementation of AbstractPersistenceMechanism which
    saves objects to a local file.
    """

    def open_source_for_read(self, read_to_fileobj: IO,
                             file_extension_provider: Optional[FileExtensionProvider] = None,
                             file_reference: Optional[str] = None) -> IO:
        """
        :param read_to_fileobj: A fileobj into which we will put all data
                            read in from the persisted instance.
        :param file_extension_provider:
                An implementation of the FileExtensionProvider interface
                which is often related to the Serialization implementation.
        :param file_reference: An optional file reference string to override
                any file settings fixed at construct time. Default of None
                indicates to resort to implementation's fixed file reference
                settings.
        :return: Either:
            1. None, indicating that the file desired does not exist.
            2. Some fileobj opened and ready to receive data which this class
                will fill and close in the restore() method.  Callers must
                use some form of copy() to get the all the data into any
                buffers backing the read_to_fileobj.
            3. The value 1, indicating to the parent class that the file exists,
               and the read_to_fileobj has been already filled with data by
               this call.
        """
        path: str = self.get_path(file_extension_provider, file_reference)
        logger: Logger = getLogger(__name__)
        logger.info("Reading %s", str(path))

        fileobj: Optional[IO] = None
        try:
            # pylint: disable=consider-using-with
            fileobj = open(path, 'rb')
        except FileNotFoundError as ex:
            if self.must_exist():
                raise ex

        # CheckMarx false-positive.  This is flagged as an Improper Resource Shutdown or Release
        # This is simply how the contract works with these classes.
        # We return a fileobj so a higher-level abstract API can close it.
        return fileobj

    def open_dest_for_write(self, send_from_fileobj: IO,
                            file_extension_provider: Optional[FileExtensionProvider] = None,
                            file_reference: Optional[str] = None) -> IO:
        """
        :param send_from_fileobj: A fileobj from which we will get all data
                            written out to the persisted instance.
        :param file_extension_provider:
                An implementation of the FileExtensionProvider interface
                which is often related to the Serialization implementation.
        :param file_reference: An optional file reference string to override
                any file settings fixed at construct time. Default of None
                indicates to resort to implementation's fixed file reference
                settings.
        :return: the fileobj representing the local file, indicating to the
                parent class that the send_from_fileobj has not yet been filled
                with data by this call.
        """
        path: str = self.get_path(file_extension_provider, file_reference)
        logger: Logger = getLogger(__name__)
        logger.info("Writing %s", str(path))

        dirs: str = dirname(path)
        makedirs(dirs, exist_ok=True)

        # Allow for string or bytes as input
        writestyle: str = "wb"
        if isinstance(send_from_fileobj, StringIO):
            writestyle = "w"

        return open(path, writestyle)
