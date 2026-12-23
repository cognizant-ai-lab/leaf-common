import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from typing import Dict
from typing import List
from typing import Self
from unittest.mock import patch

from leaf_common.utils.hocon_parser.cli import main


class TestCli(unittest.TestCase):
    """Verify Cli behavior and public diagnostics."""

    def test_stdin_summary_marks_document_unresolved(self: Self) -> None:
        """
        Verify stdin summary marks document unresolved.

        :param self: This instance.
        """
        output: io.StringIO = io.StringIO()
        source: io.StringIO = io.StringIO("x=${name}")
        status: int = 1
        with patch("sys.stdin", source), contextlib.redirect_stdout(output):
            status = main(["--source-id", "memory/example"])
        self.assertEqual(status, 0)
        encoded: str = output.getvalue()
        result: Dict[str, Any] = json.loads(encoded)
        self.assertFalse(result.get("resolved"))
        counts: Dict[str, int] = result.get("counts")
        self.assertEqual(counts.get("Substitution"), 1)
        self.assertEqual(result.get("source_id"), "memory/example")

    def test_stdin_ast(self: Self) -> None:
        """
        Verify stdin ast.

        :param self: This instance.
        """
        output: io.StringIO = io.StringIO()
        source: io.StringIO = io.StringIO("a=1")
        status: int = 1
        with patch("sys.stdin", source), contextlib.redirect_stdout(output):
            status = main(["--ast"])
        self.assertEqual(status, 0)
        encoded: str = output.getvalue()
        result: Dict[str, Any] = json.loads(encoded)
        self.assertEqual(result.get("node"), "Document")

    def test_syntax_error_has_nonzero_exit_and_diagnostic(self: Self) -> None:
        """
        Verify syntax errors return a failure status and log their source location.

        :param self: This instance.
        """
        source: io.StringIO = io.StringIO("x=")
        status: int = 0
        with (patch("sys.stdin", source),
              self.assertLogs("leaf_common.utils.hocon_parser.cli", level="ERROR") as logs):
            status = main([])
        self.assertEqual(status, 1)
        recorded: str = str(logs)
        self.assertIn("<stdin>:1:3:", recorded)

    def test_missing_file_is_reported(self: Self) -> None:
        """
        Verify missing file is reported.

        :param self: This instance.
        """
        failure: FileNotFoundError = FileNotFoundError("missing source")
        status: int = 0
        with patch("leaf_common.utils.hocon_parser.cli.Path.read_text", side_effect=failure):
            with self.assertLogs("leaf_common.utils.hocon_parser.cli", level="ERROR") as logs:
                status = main(["missing.hocon"])
        self.assertEqual(status, 1)
        recorded: str = str(logs)
        self.assertIn("missing source", recorded)

    def test_resolution_requires_explicit_environment_selection(self: Self) -> None:
        """
        Verify environment fallback is opt-in for the resolution command.

        :param self: This test case.
        """
        output: io.StringIO = io.StringIO()
        source: io.StringIO = io.StringIO("a=${TOKEN}")
        status: int = 1
        with patch.dict("os.environ", {"TOKEN": "literal"}, clear=True):
            with patch("sys.stdin", source), contextlib.redirect_stdout(output):
                status = main(["--resolve", "--environment"])
        self.assertEqual(status, 0)
        encoded: str = output.getvalue()
        result: Dict[str, Any] = json.loads(encoded)
        self.assertEqual(result, {"a": "literal"})

    def test_adapter_options_require_resolution(self: Self) -> None:
        """
        Verify invalid flag combinations fail before accessing external sources.

        :param self: This test case.
        """
        combinations: List[List[str]] = [
            ["--environment"],
            ["--resolve", "--ast"],
            ["--resolve", "--include-policy", "root"],
        ]
        arguments: List[str]
        errors: io.StringIO
        # Each invalid option combination must produce a usage error.
        for arguments in combinations:
            errors = io.StringIO()
            with self.subTest(arguments=arguments), contextlib.redirect_stderr(errors):
                with self.assertRaises(SystemExit):
                    main(arguments)

    def test_filesystem_and_environment_resolution_together(self: Self) -> None:
        """
        Verify explicit CLI adapters resolve a real include and a controlled environment value.

        :param self: This test case.
        """
        output: io.StringIO = io.StringIO()
        source: io.StringIO = io.StringIO('include "defaults.hocon"\nhost=${HOST}')
        status: int = 1
        root: Path
        include_path: Path
        arguments: List[str]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            include_path = root / "defaults.hocon"
            include_path.write_text("port=8000", encoding="utf-8")
            arguments = ["--resolve", "--include-root", directory, "--environment"]
            with patch.dict("os.environ", {"HOST": "localhost"}, clear=True):
                with patch("sys.stdin", source):
                    with contextlib.redirect_stdout(output):
                        status = main(arguments)
        self.assertEqual(status, 0)
        encoded: str = output.getvalue()
        result: Dict[str, Any] = json.loads(encoded)
        self.assertEqual(result, {"port": 8000, "host": "localhost"})
