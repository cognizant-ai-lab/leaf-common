from typing import Any, Self, cast

from leaf_common.utils.hocon_parser.ast import (
    Assignment, Concatenation, Document, Include, Literal, Object, Substitution,
)
from leaf_common.utils.hocon_parser.parser import Parser
from leaf_common.utils.hocon_parser.resolution.expression import Expression
from leaf_common.utils.hocon_parser.resolution.hocon_resolution_error import HoconResolutionError
from leaf_common.utils.hocon_parser.interfaces.include_loader import IncludeLoader
from leaf_common.utils.hocon_parser.interfaces.include_source import IncludeSource
from leaf_common.utils.hocon_parser.interfaces.syntax_node import SyntaxNode


class ResolutionCompiler:
    """Load includes in source order and turn the syntax tree into deferred field computations."""

    def __init__(self: Self, loader: IncludeLoader | None, max_depth: int) -> None:
        """
        Create compilation state for one document resolution.

        :param self: This compiler.
        :param loader: Explicit include source, or None to reject include statements.
        :param max_depth: Maximum combined nesting of syntax and included documents.
        """
        self._loader = loader
        self._max_depth = max_depth
        self._active: list[str] = []
        self._documents: dict[str, Document] = {}
        self._include_count = 0

    def compile(self: Self, document: Document) -> Expression:
        """
        Compile the supplied document without modifying its syntax tree.

        :param self: This compiler.
        :param document: Root document with a stable logical or filesystem source identifier.
        :return: Root object expression containing fields from the document and its includes.
        :raises HoconResolutionError: Include loading, cycles, or resource limits prevent compilation.
        """
        self._active = [document.get_span().get_source_id()]
        return self._value(document.get_root(), (), (), 0)

    def _value(self: Self, node: SyntaxNode, path: tuple[str, ...], scope: tuple[str, ...], depth: int) -> Expression:
        """
        Compile one syntax node while retaining reference scope and source positions.

        :param self: This compiler.
        :param node: Syntax value to compile.
        :param path: Absolute configuration path of the containing value.
        :param scope: Include insertion prefix used before root reference lookup.
        :param depth: Current combined syntax and include nesting.
        :return: Deferred computation for the supplied value.
        :raises HoconResolutionError: Nesting exceeds the limit or the node category is unsupported.
        """
        if depth >= self._max_depth:
            raise HoconResolutionError("Maximum resolution nesting depth exceeded", node.get_span())
        kind: str = node.get_node_type()
        payload: Any
        if kind == "object":
            payload = self._object(cast(Object, node), path, scope, depth + 1)
        elif kind == "literal":
            literal = cast(Literal, node)
            payload = (literal.get_value(), literal.get_raw(), literal.get_style())
        elif kind == "substitution":
            reference = cast(Substitution, node)
            payload = (reference.get_path(), scope, reference.get_optional())
        elif kind in ("array", "concatenation"):
            payload = self._sequence(node, path, scope, depth + 1)
        else:
            raise HoconResolutionError(f"Unsupported resolution node: {kind}", node.get_span())
        return Expression(kind, payload, node.get_span())

    def _sequence(self: Self, node: SyntaxNode, path: tuple[str, ...], scope: tuple[str, ...], depth: int) -> Any:
        """
        Compile array elements or concatenation parts in source order.

        :param self: This compiler.
        :param node: Array or concatenation node.
        :param path: Containing configuration path.
        :param scope: Include insertion prefix.
        :param depth: Combined compilation depth.
        :return: Child expressions and, for concatenation, original separators.
        :raises HoconResolutionError: Child compilation fails.
        """
        children: list[Expression] = []
        child: SyntaxNode
        index: int
        # Array elements do not define root-addressable fields; a private segment prevents accidental lookback.
        for index, child in enumerate(node.get_children()):
            child_path: tuple[str, ...] = path + (f"\0{index}",) if node.get_node_type() == "array" else path
            children.append(self._value(child, child_path, scope, depth))
        if node.get_node_type() == "array":
            return tuple(children)
        return tuple(children), cast(Concatenation, node).get_separators()

    def _object(
        self: Self, node: Object, path: tuple[str, ...], scope: tuple[str, ...], depth: int
    ) -> dict[str, Expression]:
        """
        Compile assignments and splice included object fields at their source position.

        :param self: This compiler.
        :param node: Object containing ordered entries.
        :param path: Absolute configuration path of this object.
        :param scope: Existing include insertion prefix.
        :param depth: Combined compilation depth.
        :return: Fields retaining ordered override and append history.
        :raises HoconResolutionError: An include or nested value cannot be compiled.
        """
        fields: dict[str, Expression] = {}
        entry: SyntaxNode
        # Preserve include and duplicate-assignment ordering before evaluating any references.
        for entry in node.get_entries():
            if entry.get_node_type() == "include":
                included: dict[str, Expression] = self._include(cast(Include, entry), path, depth)
                name: str
                value: Expression
                # Merge included fields exactly where the include statement occurs.
                for name, value in included.items():
                    fields[name] = Expression.combine(fields.get(name), value)
            else:
                assignment = cast(Assignment, entry)
                name = assignment.get_key().get_name()
                value = self._value(assignment.get_value(), path + (name,), scope, depth)
                previous: Expression | None = fields.get(name)
                if assignment.get_operator() == "+=":
                    value = Expression("append", (previous, value), assignment.get_span())
                    fields[name] = value
                else:
                    if value.get_kind() in ("substitution", "concatenation"):
                        value = Expression("binding", (path + (name,), None, value), value.get_span())
                    fields[name] = Expression.combine(previous, value)
        return fields

    def _include(self: Self, node: Include, path: tuple[str, ...], depth: int) -> dict[str, Expression]:
        """
        Load an include, check for include cycles by source identifier, and build its field expressions.

        :param self: This compiler.
        :param node: Include statement identifying its referring source.
        :param path: Path where included fields are inserted and their references are first looked up.
        :param depth: Combined compilation depth.
        :return: Included fields compiled with their original source locations.
        :raises HoconResolutionError: No loader is selected, loading fails, or a cycle or limit is reached.
        """
        if self._loader is None:
            raise HoconResolutionError("Include encountered without an include loader", node.get_span())
        self._include_count += 1
        if self._include_count > 1024:
            raise HoconResolutionError("Maximum include expansion count of 1024 exceeded", node.get_span())
        try:
            source: IncludeSource = self._loader.load(node.get_target(), node.get_span().get_source_id())
        except (OSError, UnicodeError, ValueError) as exc:
            raise HoconResolutionError(f"Cannot load include {node.get_target()!r}: {exc}", node.get_span()) from exc
        identity: str = source.get_source_id()
        if not identity:
            raise HoconResolutionError("Include loader returns an empty document identity", node.get_span())
        if identity in self._active:
            chain: str = " -> ".join(self._active + [identity])
            raise HoconResolutionError(f"Include cycle: {chain}", node.get_span())
        document: Document | None = self._documents.get(identity)
        if document is None:
            document = Parser.from_text(source.get_text(), source_id=identity)
            self._documents[identity] = document
        self._active.append(identity)
        try:
            expression: Expression = self._value(document.get_root(), path, path, depth)
            return expression.get_payload()
        finally:
            self._active.pop()
