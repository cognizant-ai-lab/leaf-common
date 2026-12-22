import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, Self
from unittest.mock import patch

from leaf_common.utils.hocon_parser.cli import main


class TestCli(unittest.TestCase):
    """Verify Cli behavior and public diagnostics."""

    def test_stdin_summary_marks_document_unresolved(self: Self) -> None:
        """
        Verify stdin summary marks document unresolved.

        :param self: This instance.
        """
        output = io.StringIO()
        with patch("sys.stdin", io.StringIO("x=${name}")), contextlib.redirect_stdout(output):
            self.assertEqual(main(["--source-id", "memory/example"]), 0)
        result: dict[str, Any] = json.loads(output.getvalue())
        self.assertFalse(result.get("resolved"))
        self.assertEqual(result.get("counts").get("Substitution"), 1)
        self.assertEqual(result.get("source_id"), "memory/example")

    def test_stdin_ast(self: Self) -> None:
        """
        Verify stdin ast.

        :param self: This instance.
        """
        output = io.StringIO()
        with patch("sys.stdin", io.StringIO("a=1")), contextlib.redirect_stdout(output):
            self.assertEqual(main(["--ast"]), 0)
        self.assertEqual(json.loads(output.getvalue()).get("node"), "Document")

    def test_syntax_error_has_nonzero_exit_and_diagnostic(self: Self) -> None:
        """
        Verify syntax errors return a failure status and log their source location.

        :param self: This instance.
        """
        with (patch("sys.stdin", io.StringIO("x=")),
              self.assertLogs("leaf_common.utils.hocon_parser.cli", level="ERROR") as logs):
            self.assertEqual(main([]), 1)
        self.assertIn("<stdin>:1:3:", str(logs))

    def test_missing_file_is_reported(self: Self) -> None:
        """
        Verify missing file is reported.

        :param self: This instance.
        """
        with patch("leaf_common.utils.hocon_parser.cli.Path.read_text",
                   side_effect=FileNotFoundError("missing source")):
            with self.assertLogs("leaf_common.utils.hocon_parser.cli", level="ERROR") as logs:
                self.assertEqual(main(["missing.hocon"]), 1)
        self.assertIn("missing source", str(logs))

    def test_resolution_requires_explicit_environment_selection(self: Self) -> None:
        """
        Verify environment fallback is opt-in for the resolution command.

        :param self: This test case.
        """
        output = io.StringIO()
        with patch.dict("os.environ", {"TOKEN": "literal"}, clear=True):
            with patch("sys.stdin", io.StringIO("a=${TOKEN}")), contextlib.redirect_stdout(output):
                self.assertEqual(main(["--resolve", "--environment"]), 0)
        self.assertEqual(json.loads(output.getvalue()), {"a": "literal"})

    def test_adapter_options_require_resolution(self: Self) -> None:
        """
        Verify invalid flag combinations fail before accessing external sources.

        :param self: This test case.
        """
        arguments: list[str]
        # Each invalid option combination must produce a usage error.
        for arguments in (["--environment"], ["--resolve", "--ast"], ["--resolve", "--include-policy", "root"]):
            with self.subTest(arguments=arguments), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    main(arguments)

    def test_filesystem_and_environment_resolution_together(self: Self) -> None:
        """
        Verify explicit CLI adapters resolve a real include and a controlled environment value.

        :param self: This test case.
        """
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "defaults.hocon").write_text("port=8000", encoding="utf-8")
            output = io.StringIO()
            with patch.dict("os.environ", {"HOST": "localhost"}, clear=True):
                with patch("sys.stdin", io.StringIO('include "defaults.hocon"\nhost=${HOST}')):
                    with contextlib.redirect_stdout(output):
                        self.assertEqual(main(["--resolve", "--include-root", directory, "--environment"]), 0)
            self.assertEqual(json.loads(output.getvalue()), {"port": 8000, "host": "localhost"})
