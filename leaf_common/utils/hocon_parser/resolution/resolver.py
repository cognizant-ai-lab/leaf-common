from typing import Any, Self

from leaf_common.utils.hocon_parser.ast import Document
from leaf_common.utils.hocon_parser.parser import Parser
from leaf_common.utils.hocon_parser.resolution.hocon_resolution_error import HoconResolutionError
from leaf_common.utils.hocon_parser.interfaces.include_loader import IncludeLoader
from leaf_common.utils.hocon_parser.resolution.resolution_compiler import ResolutionCompiler
from leaf_common.utils.hocon_parser.resolution.resolution_session import ResolutionSession
from leaf_common.utils.hocon_parser.interfaces.substitution_provider import SubstitutionProvider


class Resolver:
    """Resolve parsed HOCON through explicitly injected include and substitution interfaces."""

    def __init__(
        self: Self,
        include_loader: IncludeLoader | None = None,
        substitution_provider: SubstitutionProvider | None = None,
        max_depth: int = 128,
    ) -> None:
        """
        Configure resolution without opening files or reading the environment.

        :param self: This reusable resolver.
        :param include_loader: Explicit source of included documents; None rejects includes.
        :param substitution_provider: Explicit fallback after configuration lookup; None disables external lookup.
        :param max_depth: Maximum compilation, evaluation, or output nesting, from 1 through 128.
        :raises ValueError: The configured limit is outside its supported range.
        """
        if not 1 <= max_depth <= 128:
            raise ValueError("max_depth must be between 1 and 128")
        self._include_loader = include_loader
        self._substitution_provider = substitution_provider
        self._max_depth = max_depth

    def resolve(self: Self, document: Document) -> dict[str, Any]:
        """
        Resolve a document using fresh compilation and evaluation state.

        :param self: This reusable resolver.
        :param document: Immutable parsed document with its logical source identity.
        :return: Independent configuration dictionary containing resolved JSON-compatible values.
        :raises HoconSyntaxError: An included document contains invalid syntax.
        :raises HoconResolutionError: Loading, required references, types, cycles, or limits fail.
        """
        try:
            root = ResolutionCompiler(self._include_loader, self._max_depth).compile(document)
            return ResolutionSession(root, self._substitution_provider, self._max_depth).resolve()
        except RecursionError as exc:
            raise HoconResolutionError("Resolution exceeds the Python recursion limit", document.get_span()) from exc

    def loads(self: Self, text: str, *, source_id: str = "<string>") -> dict[str, Any]:
        """
        Parse supplied text and resolve its values through the configured interfaces.

        :param self: This reusable resolver.
        :param text: HOCON text already in memory.
        :param source_id: Identity used by include adapters and source diagnostics.
        :return: Resolved configuration dictionary.
        :raises HoconSyntaxError: Root or included text contains invalid syntax.
        :raises HoconResolutionError: Resolution fails.
        """
        return self.resolve(Parser.from_text(text, source_id=source_id))
