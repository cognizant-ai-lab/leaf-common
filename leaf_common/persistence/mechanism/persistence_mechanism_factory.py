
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

from logging import getLogger
from logging import Logger

from leaf_common.persistence.mechanism.local_file_persistence_mechanism \
    import LocalFilePersistenceMechanism
from leaf_common.persistence.mechanism.persistence_mechanisms \
    import PersistenceMechanisms
from leaf_common.persistence.interface.persistence_mechanism \
    import PersistenceMechanism
from leaf_common.persistence.mechanism.s3_file_persistence_mechanism \
    import S3FilePersistenceMechanism


class PersistenceMechanismFactory():
    """
    Factory class for PersistenceMechanisms.
    Given:
    1. a string specifying persistence mechanism type
    2. a "folder" passed from the caller
    3. a "base_name" passed from the caller
            (i.e. file name without ".<extension>")

    ... the create_persistence_mechanism() method will dish out the correct
        PersistenceMechanism implementation.
    """

    def __init__(self, bucket_base: str = "", key_base: str = "", must_exist: bool = True,
                 object_type: str = "object") -> None:
        """
        Constructor.

        :param bucket_base:  The bucket base for S3 storage
        :param key_base:  The key (folder) base for S3 storage
        :param must_exist: Default True.  When False, if the file does
                not exist upon restore() no exception is raised.
                When True, an exception is raised.
        :param object_type: A string describing what kind of object
                is to be persisted.
        """
        self.bucket_base: str = bucket_base
        self.key_base: str = key_base
        self.must_exist: bool = must_exist
        self.object_type: str = object_type
        self.fallback: str = PersistenceMechanisms.NULL

    def create_persistence_mechanism(self, folder: str, base_name: str,
                                     persistence_mechanism: Optional[str] = None,
                                     must_exist: Optional[bool] = None) -> PersistenceMechanism:
        """
        :param folder: Directory/Folder of where the persisted
                    file should reside.
        :param base_name: File name for the persisted file.
        :param persistence_mechanism: a string description of the persistence
                mechanism desired.
        :param must_exist: Default None.  When False, if the file does
                not exist upon restore() no exception is raised.
                When True, an exception is raised.
        :return: a new PersistenceMechanism given all the specifications
        """

        use_must_exist: bool = must_exist
        if must_exist is None:
            use_must_exist = self.must_exist

        use_persistence_mechanism: str = self._resolve_persistence_type(
            persistence_mechanism)

        persistence_mechanism_instance: Optional[PersistenceMechanism] = None
        if use_persistence_mechanism is None or \
                use_persistence_mechanism.lower() == PersistenceMechanisms.NULL:
            persistence_mechanism_instance = None
        elif use_persistence_mechanism.lower() == PersistenceMechanisms.LOCAL:
            persistence_mechanism_instance = LocalFilePersistenceMechanism(
                folder, base_name,
                must_exist=use_must_exist)
        elif use_persistence_mechanism.lower() == PersistenceMechanisms.S3:
            persistence_mechanism_instance = S3FilePersistenceMechanism(
                folder, base_name,
                must_exist=use_must_exist,
                bucket_base=self.bucket_base,
                key_base=self.key_base)
        else:
            message: str = "Don't know persistence mechanism '%s' for type '%s'."
            logger: Logger = getLogger(__name__)
            logger.warning(message, str(use_persistence_mechanism),
                           str(self.object_type))
            persistence_mechanism_instance = None

        return persistence_mechanism_instance

    def _resolve_persistence_type(self, persistence_mechanism: str) -> str:
        """
        :param persistence_mechanism: a string description of the
                    persistence mechanism desired.
                    If None, use the persistence mechanism in the fallback
                    Otherwise, use the override in this argument
        :return: a tuple of (persistence mechanism, serialization format)
        """

        # Find the Persistence Mechanism type to use
        use_persistence_mechanism: str = self._find_persistence_mechanism(
            persistence_mechanism)
        if use_persistence_mechanism is None:
            # None found for argument, use fallback
            message: str = "Don't know persistence mechanism '%s' for type '%s'." + \
                        " Using fallback %s."
            logger: Logger = getLogger(__name__)
            logger.warning(message, str(persistence_mechanism),
                           str(self.object_type), str(self.fallback))
            use_persistence_mechanism = self.fallback

        return use_persistence_mechanism

    def _find_persistence_mechanism(self, persistence_mechanism: str) -> str:
        """
        :param persistence_mechanism: The string name of the
                persistence mechanism to use.
        :return: The matching cannonical string for the persistence mechanism
                if it is found in the list of PERSISTENCE_MECHANISMS.
                None otherwise.
        """

        # Figure out the Persistence Mechanism specified in the argument
        found_persistence_mechanism: Optional[str] = None
        if persistence_mechanism is not None:
            # Match the argument against each known mechanism, ignoring case.
            for mechanism in PersistenceMechanisms.PERSISTENCE_MECHANISMS:
                use_mechanism: str = mechanism
                if persistence_mechanism.lower() == use_mechanism.lower():
                    found_persistence_mechanism = use_mechanism

        return found_persistence_mechanism
