
# Copyright © 2026 Cognizant Technology Solutions Corp, www.cognizant.com.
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

from os.path import expanduser
from os.path import join
from pathlib import Path
from shutil import rmtree
from tempfile import mkdtemp
from typing import Any
from typing import Callable
from typing import List
from unittest import TestCase

from leaf_common.config.file_of_class import FileOfClass


class TestFileOfClass(TestCase):
    """
    Tests the path containment checks in FileOfClass.get_file_in_basis()
    and FileOfClass.check_file().
    """

    def setUp(self) -> None:
        """
        Make a temporary directory tree:
            <tmp>/app/source.py
            <tmp>/app/registries/
            <tmp>/app/registries_private/
        """
        self.root: Path = Path(mkdtemp()).resolve()
        # Remove the directory tree when the test is done.
        self.addCleanup(rmtree, self.root)
        self.app_dir: Path = self.root / "app"
        self.registries_dir: Path = self.app_dir / "registries"
        self.private_dir: Path = self.app_dir / "registries_private"
        self.registries_dir.mkdir(parents=True)
        self.private_dir.mkdir(parents=True)
        self.source_file: str = str(self.app_dir / "source.py")

    def test_get_file_in_basis_allows_contained_paths(self) -> None:
        """
        Make sure that paths inside the basis resolve.
        """
        file_of_class: FileOfClass = FileOfClass(self.source_file, path_to_basis="registries")

        self.assertEqual(file_of_class.get_file_in_basis("hello_world.hocon"),
                         str(self.registries_dir / "hello_world.hocon"))
        self.assertEqual(file_of_class.get_file_in_basis("basic/sub_net.hocon"),
                         str(self.registries_dir / "basic" / "sub_net.hocon"))
        self.assertEqual(file_of_class.get_file_in_basis("basic/../hello_world.hocon"),
                         str(self.registries_dir / "hello_world.hocon"))
        self.assertEqual(file_of_class.get_file_in_basis("."), str(self.registries_dir))

    def test_get_file_in_basis_allows_dotdot_in_basis(self) -> None:
        """
        Make sure that ".." in path_to_basis still works, because the basis is resolved first.
        """
        source_file: str = str(self.registries_dir / "source.py")
        file_of_class: FileOfClass = FileOfClass(source_file, path_to_basis="../registries_private")

        self.assertEqual(file_of_class.get_file_in_basis("secret.hocon"),
                         str(self.private_dir / "secret.hocon"))

    def test_get_file_in_basis_rejects_escapes(self) -> None:
        """
        Make sure that traversal, absolute paths and sibling directories are rejected.
        """
        file_of_class: FileOfClass = FileOfClass(self.source_file, path_to_basis="registries")
        bad_names: List[str] = [
            "..",
            "../source.py",
            "../registries_private/secret.hocon",
            "basic/../../source.py",
            "/etc/passwd",
            "/tmp/evil.hocon",
            str(self.private_dir / "secret.hocon"),
        ]

        # Each bad name must raise a ValueError.
        bad_name: str
        for bad_name in bad_names:
            with self.subTest(bad_name=bad_name):
                with self.assertRaises(ValueError):
                    file_of_class.get_file_in_basis(bad_name)

    def test_get_file_in_basis_rejects_symlink_escape(self) -> None:
        """
        Make sure that a symlink in the basis to a file outside of the basis is rejected.
        """
        outside_file: Path = self.root / "outside.hocon"
        outside_file.write_text("{}", encoding="utf-8")
        link: Path = self.registries_dir / "link.hocon"
        link.symlink_to(outside_file)
        file_of_class: FileOfClass = FileOfClass(self.source_file, path_to_basis="registries")

        with self.assertRaises(ValueError):
            file_of_class.get_file_in_basis("link.hocon")

    def test_check_file_allows_contained_paths(self) -> None:
        """
        Make sure that check_file() returns the resolved path for a file under the basis.
        """
        good_file: str = join(str(self.registries_dir), "basic", "net.hocon")

        self.assertEqual(FileOfClass.check_file(good_file, str(self.registries_dir)), good_file)
        self.assertEqual(FileOfClass.check_file(good_file, "/"), good_file)

    def test_check_file_rejects_sibling_directory(self) -> None:
        """
        Make sure that a sibling directory with the same name prefix is rejected.
        """
        sibling_file: str = str(self.private_dir / "secret.hocon")

        with self.assertRaises(ValueError):
            FileOfClass.check_file(sibling_file, str(self.registries_dir))

    def test_check_file_rejects_traversal(self) -> None:
        """
        Make sure that ".." traversal out of the basis is rejected.
        """
        bad_file: str = join(str(self.registries_dir), "..", "source.py")

        with self.assertRaises(ValueError):
            FileOfClass.check_file(bad_file, str(self.registries_dir))

    def test_check_file_home_directory(self) -> None:
        """
        Make sure that the "~" basis means the home directory of the user.
        """
        home: Path = Path(expanduser("~")).resolve()
        home_file: str = str(home / "some_file.txt")

        self.assertEqual(FileOfClass.check_file(home_file, "~"), home_file)

    def test_check_file_none_values(self) -> None:
        """
        Make sure that a None filepath passes through and that a None basis is rejected.
        """
        self.assertIsNone(FileOfClass.check_file(None, "/"))
        with self.assertRaises(ValueError):
            FileOfClass.check_file("/etc/passwd", None)

    def test_check_file_requires_basis(self) -> None:
        """
        Make sure that the basis argument is required.
        """
        # An untyped reference lets this test make the bad call on purpose.
        check_file: Callable[..., Any] = FileOfClass.check_file
        with self.assertRaises(TypeError):
            # pylint: disable=no-value-for-parameter
            check_file("/etc/passwd")
