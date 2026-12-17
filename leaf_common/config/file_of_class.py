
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

from pathlib import Path
from os.path import expanduser
from typing import Optional


class FileOfClass:
    """
    Class which assists in getting absolute paths from a starting source file.
    Clients are expected to invoke with something like:
            FileOfClass(__file__, path_to_basis="../reacharound").
    """

    def __init__(self, source_file: str, path_to_basis: str = ".") -> None:
        """
        Constructor

        :param source_file: The source file which will be the starting point for relative paths.
        :param path_to_basis: An optional path to a relative basis, so as to be
                        able to find other relevant files in an absolute manner.
                        This is expected to be a single string of multiple degrees of
                        ".." (or "../..", etc).
                        The default is the directory of the source_file.
        """

        self.source_file: str = source_file
        self.path_to_basis: str = path_to_basis

    def get_file_path(self) -> Path:
        """
        :return: A pathlib Path pointing to the file of the source_file
        """
        return Path(self.source_file)

    def get_file(self) -> str:
        """
        :return: A string pointing to the absolute file path of the source_file
        """
        return str(self.get_file_path().resolve())

    def get_dir_path(self) -> Path:
        """
        :return: A pathlib Path pointing to the directory of the source_file
        """
        return Path(self.source_file).parent

    def get_basis_path(self) -> Path:
        """
        :return: The pathlib Path of the provided basis.
        """
        return self.get_dir_path() / self.path_to_basis

    def get_basis(self) -> str:
        """
        :return: The absolute file path of the provided basis.
        """
        return str(self.get_basis_path().resolve())

    def get_file_in_basis(self, filename: str) -> str:
        """
        Get the absolute path of a file in the basis.
        The file must resolve to a location in the basis.

        :param filename: The path of the file, relative to the basis.
        :return: An absolute path to a file that resides within the basis.
        :raises ValueError: If the resolved path is not in the basis,
                for example with ".." traversal or an absolute filename.
        """
        basis_path: Path = self.get_basis_path().resolve()
        file_path: Path = (basis_path / filename).resolve()
        if not file_path.is_relative_to(basis_path):
            raise ValueError(f"{filename} resolves to {file_path}, which is not under {basis_path}")
        return str(file_path)

    @staticmethod
    def check_file(filepath: Optional[str], basis: Optional[str] = "/") -> Optional[str]:
        """
        Used to quell Path Traversal vulnerabilities

        :param filepath: The filepath to verify. None is returned as None.
        :param basis: The directory under which the file must reside.
                Use "~" for the home directory of the user.
                The default is "/".
        :return: A fully resolved path if successful, or None if the filepath is None.
                Otherwise a ValueError will be thrown.
        :raises ValueError: If the basis is None, or if the file is not under the basis.
        """
        if filepath is None:
            return filepath

        if basis is None:
            raise ValueError("basis for file checking is None")

        # Resolve full paths
        # Incorrectly flagged as destination of Path Traversal 1, 2
        #   Reason: This is the method in which we are actually trying to do
        #           the path traversal check itself. CheckMarx does not recognize
        #           pathlib as a valid library with which to resolve these kinds
        #           of issues.
        test_abs_path: Path = Path(filepath).resolve()

        if basis == "~":
            # Special case if we are looking under user's home directory
            basis = expanduser("~")
        basis_abs_path: Path = Path(basis).resolve()

        # Compare path parts, not strings, so that a sibling directory
        # with the same prefix (/app/registries_private) does not pass.
        if not test_abs_path.is_relative_to(basis_abs_path):
            raise ValueError(f"{test_abs_path} must be under {basis_abs_path}")

        return str(test_abs_path)
