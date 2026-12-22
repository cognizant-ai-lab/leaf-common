import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

from leaf_common.utils.hocon_parser.inspection import Inspection
from leaf_common.utils.hocon_parser.parser import parse
from leaf_common.utils.hocon_parser.substitution.environment_substitution_provider import (
    EnvironmentSubstitutionProvider,
)
from leaf_common.utils.hocon_parser.include_loaders.fallback_include_loader import FallbackIncludeLoader
from leaf_common.utils.hocon_parser.include_loaders.filesystem_include_loader import FilesystemIncludeLoader
from leaf_common.utils.hocon_parser.interfaces.include_loader import IncludeLoader
from leaf_common.utils.hocon_parser.resolution.resolver import Resolver


class Cli:
    """Provide explicit command-line boundaries for syntax inspection and optional value resolution."""

    @staticmethod
    def main(argv: list[str] | None = None) -> int:
        """
        Read one source and write syntax information or a resolved dictionary as JSON.

        :param argv: Command arguments, or None to read process arguments.
        :return: Zero on success, or one on a syntax, resolution, or input error.
        :raises SystemExit: Command-line arguments are invalid.
        """
        arguments = argparse.ArgumentParser(
            description="Inspect HOCON syntax or explicitly resolve configuration values."
        )
        arguments.add_argument("path", nargs="?", default="-", help="Input UTF-8 file, or - for stdin (default)")
        arguments.add_argument("--source-id", help="Source identity used for diagnostics and relative includes")
        arguments.add_argument("--ast", action="store_true", help="Print the full unresolved syntax tree")
        arguments.add_argument("--resolve", action="store_true", help="Print the resolved configuration dictionary")
        arguments.add_argument("--include-root", help="Explicit filesystem root for includes")
        arguments.add_argument(
            "--include-policy",
            choices=("relative", "root", "relative-then-root"),
            help="Include lookup policy; defaults to relative",
        )
        arguments.add_argument("--environment", action="store_true", help="Enable environment substitution fallback")
        options: dict[str, Any] = vars(arguments.parse_args(argv))
        Cli.validate_options(arguments, options)
        path: str = options.get("path", "-")
        source_id: str = options.get("source_id") or ("<stdin>" if path == "-" else path)
        try:
            if options.get("resolve") and path != "-" and not options.get("source_id"):
                source_id = str(Path(path).resolve())
            text: str = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
            document = parse(text, source_id=source_id)
            data: dict[str, Any]
            if options.get("resolve"):
                data = Cli.create_resolver(options).resolve(document)
            else:
                data = Inspection.to_data(document) if options.get("ast") else Inspection.inspect_document(document)
        except (OSError, ValueError, UnicodeError) as exc:
            logging.getLogger(__name__).error("%s", exc)
            return 1
        sys.stdout.write(json.dumps(data, indent=2, ensure_ascii=True, allow_nan=False) + "\n")
        return 0

    @staticmethod
    def validate_options(arguments: argparse.ArgumentParser, options: dict[str, Any]) -> None:
        """
        Reject conflicting options or adapter flags outside explicit resolution mode.

        :param arguments: Argument parser used to report CLI usage errors.
        :param options: Parsed command-line values.
        :raises SystemExit: Flags are incompatible or lack required resolution options.
        """
        if options.get("ast") and options.get("resolve"):
            arguments.error("--ast and --resolve cannot be combined")
        if not options.get("resolve") and (
            options.get("include_root") or options.get("include_policy") or options.get("environment")
        ):
            arguments.error("Include and environment options require --resolve")
        if options.get("include_policy") and not options.get("include_root"):
            arguments.error("--include-policy requires --include-root")

    @staticmethod
    def create_resolver(options: dict[str, Any]) -> Resolver:
        """
        Construct only the external adapters explicitly selected by CLI flags.

        :param options: Validated command-line options.
        :return: Resolver with optional filesystem and environment adapters.
        :raises OSError: The configured include root is inaccessible.
        """
        loader: IncludeLoader | None = None
        root: str | None = options.get("include_root")
        if root:
            policy: str = options.get("include_policy") or "relative"
            loader = FilesystemIncludeLoader(root, relative_to_source=policy != "root")
            if policy == "relative-then-root":
                loader = FallbackIncludeLoader((loader, FilesystemIncludeLoader(root, relative_to_source=False)))
        provider = EnvironmentSubstitutionProvider() if options.get("environment") else None
        return Resolver(loader, provider)


main = Cli.main
