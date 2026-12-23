import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any
from typing import Dict
from typing import List
from typing import Optional

from leaf_common.utils.hocon_parser.ast import Document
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
    def main(argv: Optional[List[str]] = None) -> int:
        """
        Read one source and write syntax information or a resolved dictionary as JSON.

        :param argv: Command arguments, or None to read process arguments.
        :return: Zero on success, or one on a syntax, resolution, or input error.
        :raises SystemExit: Command-line arguments are invalid.
        """
        arguments: argparse.ArgumentParser = Cli.create_parser()
        parsed: argparse.Namespace = arguments.parse_args(argv)
        options: Dict[str, Any] = vars(parsed)
        Cli.validate_options(arguments, options)
        logger: logging.Logger = logging.getLogger(__name__)
        path: str = options.get("path", "-")
        source_id: str = Cli.create_source_id(options, path)
        input_path: Path
        text: str
        document: Document
        data: Dict[str, Any]
        try:
            if path == "-":
                text = sys.stdin.read()
            else:
                input_path = Path(path)
                text = input_path.read_text(encoding="utf-8")
            document = parse(text, source_id=source_id)
            data = Cli.produce(document, options)
        except (OSError, ValueError, UnicodeError) as exc:
            logger.error("%s", exc)
            return 1
        encoded: str = json.dumps(data, indent=2, ensure_ascii=True, allow_nan=False)
        sys.stdout.write(encoded + "\n")
        return 0

    @staticmethod
    def create_source_id(options: Dict[str, Any], path: str) -> str:
        """
        Select the identity used for diagnostics and relative include lookup.

        :param options: Parsed command-line values.
        :param path: Input file name, or - for stdin.
        :return: Given identity, the canonical file path, or the stdin marker.
        :raises OSError: The input file path cannot be resolved.
        """
        given: Optional[str] = options.get("source_id")
        if given:
            return given
        if path == "-":
            return "<stdin>"
        if not options.get("resolve"):
            return path
        input_path: Path = Path(path)
        canonical: Path = input_path.resolve()
        return str(canonical)

    @staticmethod
    def produce(document: Document, options: Dict[str, Any]) -> Dict[str, Any]:
        """
        Resolve the document or report its syntax, as the options select.

        :param document: Parsed document.
        :param options: Validated command-line options.
        :return: Resolved configuration, the full syntax tree, or a syntax summary.
        :raises OSError: The configured include root is inaccessible.
        :raises HoconResolutionError: Resolution fails.
        """
        resolver: Resolver
        if options.get("resolve"):
            resolver = Cli.create_resolver(options)
            return resolver.resolve(document)
        if options.get("ast"):
            return Inspection.to_data(document)
        return Inspection.inspect_document(document)

    @staticmethod
    def create_parser() -> argparse.ArgumentParser:
        """
        Declare every command-line option accepted by the syntax checker.

        :return: Argument parser for the command line.
        """
        description: str = "Inspect HOCON syntax or explicitly resolve configuration values."
        arguments: argparse.ArgumentParser = argparse.ArgumentParser(description=description)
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
        return arguments

    @staticmethod
    def validate_options(arguments: argparse.ArgumentParser, options: Dict[str, Any]) -> None:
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
    def create_resolver(options: Dict[str, Any]) -> Resolver:
        """
        Construct only the external adapters explicitly selected by CLI flags.

        :param options: Validated command-line options.
        :return: Resolver with optional filesystem and environment adapters.
        :raises OSError: The configured include root is inaccessible.
        """
        loader: Optional[IncludeLoader] = None
        root: Optional[str] = options.get("include_root")
        policy: str = ""
        root_loader: Optional[FilesystemIncludeLoader] = None
        provider: Optional[EnvironmentSubstitutionProvider] = None
        if root:
            policy = options.get("include_policy") or "relative"
            loader = FilesystemIncludeLoader(root, relative_to_source=policy != "root")
            if policy == "relative-then-root":
                root_loader = FilesystemIncludeLoader(root, relative_to_source=False)
                loader = FallbackIncludeLoader([loader, root_loader])
        if options.get("environment"):
            provider = EnvironmentSubstitutionProvider()
        return Resolver(loader, provider)


main = Cli.main
