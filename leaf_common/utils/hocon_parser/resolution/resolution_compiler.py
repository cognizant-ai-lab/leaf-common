from typing import Any
from typing import Dict
from typing import List
from typing import Optional
from typing import Self
from typing import Tuple
from typing import cast

from leaf_common.utils.hocon_parser.ast import (
    Assignment, Concatenation, Document, Entry, Include, Key, Literal, Object, Substitution,
)
from leaf_common.utils.hocon_parser.diagnostics import Span
from leaf_common.utils.hocon_parser.parser import Parser
from leaf_common.utils.hocon_parser.resolution.expression import Expression
from leaf_common.utils.hocon_parser.resolution.hocon_resolution_error import HoconResolutionError
from leaf_common.utils.hocon_parser.interfaces.include_loader import IncludeLoader
from leaf_common.utils.hocon_parser.interfaces.include_source import IncludeSource
from leaf_common.utils.hocon_parser.interfaces.syntax_node import SyntaxNode


class ResolutionCompiler:
    """Load includes in source order and turn the syntax tree into deferred field computations."""

    def __init__(self: Self, loader: Optional[IncludeLoader], max_depth: int) -> None:
        """
        Create compilation state for one document resolution.

        :param self: This compiler.
        :param loader: Explicit include source, or None to reject include statements.
        :param max_depth: Maximum combined nesting of syntax and included documents.
        """
        self._loader: Optional[IncludeLoader] = loader
        self._max_depth: int = max_depth
        self._active: List[str] = []
        self._documents: Dict[str, Document] = {}
        self._include_count: int = 0

    def compile(self: Self, document: Document) -> Expression:
        """
        Compile the supplied document without modifying its syntax tree.

        :param self: This compiler.
        :param document: Root document with a stable logical or filesystem source identifier.
        :return: Root object expression containing fields from the document and its includes.
        :raises HoconResolutionError: Include loading, cycles, or resource limits prevent compilation.
        """
        span: Span = document.get_span()
        source_id: str = span.get_source_id()
        self._active = [source_id]
        root: Object = document.get_root()
        return self._value(root, [], [], 0)

    def _value(self: Self, node: SyntaxNode, path: List[str], scope: List[str], depth: int) -> Expression:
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
        span: Span = node.get_span()
        if depth >= self._max_depth:
            raise HoconResolutionError("Maximum resolution nesting depth exceeded", span)
        kind: str = node.get_node_type()
        payload: Any
        container: Object
        literal: Literal
        reference: Substitution
        if kind == "object":
            container = cast(Object, node)
            payload = self._object(container, path, scope, depth + 1)
        elif kind == "literal":
            literal = cast(Literal, node)
            payload = (literal.get_value(), literal.get_raw(), literal.get_style())
        elif kind == "substitution":
            reference = cast(Substitution, node)
            payload = (reference.get_path(), scope, reference.get_optional())
        elif kind in ("array", "concatenation"):
            payload = self._sequence(node, path, scope, depth + 1)
        else:
            raise HoconResolutionError(f"Unsupported resolution node: {kind}", span)
        return Expression(kind, payload, span)

    def _sequence(self: Self, node: SyntaxNode, path: List[str], scope: List[str], depth: int) -> Any:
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
        children: List[Expression] = []
        kind: str = node.get_node_type()
        ordered: List[Expression]
        entries: List[SyntaxNode] = node.get_children()
        child: SyntaxNode
        index: int
        child_path: List[str]
        compiled: Expression
        # Array elements do not define root-addressable fields; a private segment prevents accidental lookback.
        for index, child in enumerate(entries):
            child_path = path
            if kind == "array":
                child_path = path + [f"\0{index}"]
            compiled = self._value(child, child_path, scope, depth)
            children.append(compiled)
        ordered = list(children)
        if kind == "array":
            return ordered
        concatenation: Concatenation = cast(Concatenation, node)
        separators: List[str] = concatenation.get_separators()
        return ordered, separators

    def _object(
        self: Self, node: Object, path: List[str], scope: List[str], depth: int
    ) -> Dict[str, Expression]:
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
        fields: Dict[str, Expression] = {}
        entries: List[Entry] = node.get_entries()
        entry: SyntaxNode
        statement: Include
        included: Dict[str, Expression]
        assignment: Assignment
        name: str
        value: Expression
        previous: Optional[Expression]
        child_path: List[str]
        # Preserve include and duplicate-assignment ordering before evaluating any references.
        for entry in entries:
            if entry.get_node_type() == "include":
                statement = cast(Include, entry)
                included = self._include(statement, path, depth)
                # Merge included fields exactly where the include statement occurs.
                for name, value in included.items():
                    previous = fields.get(name)
                    fields[name] = Expression.combine(previous, value)
            else:
                assignment = cast(Assignment, entry)
                child_path, value = self._assign(assignment, path, scope, depth)
                self._record(fields, assignment, child_path, value)
        return fields

    def _assign(
        self: Self, assignment: Assignment, path: List[str], scope: List[str], depth: int
    ) -> Tuple[List[str], Expression]:
        """
        Compile the value of one assignment without applying its operator.

        :param self: This compiler.
        :param assignment: Assignment to compile.
        :param path: Absolute configuration path of the containing object.
        :param scope: Include insertion prefix.
        :param depth: Combined compilation depth.
        :return: Absolute path of the assigned field and its compiled value.
        :raises HoconResolutionError: The assigned value cannot be compiled.
        """
        key: Key = assignment.get_key()
        name: str = key.get_name()
        child: SyntaxNode = assignment.get_value()
        child_path: List[str] = path + [name]
        value: Expression = self._value(child, child_path, scope, depth)
        return child_path, value

    def _record(
        self: Self,
        fields: Dict[str, Expression],
        assignment: Assignment,
        child_path: List[str],
        value: Expression,
    ) -> None:
        """
        Apply the assignment operator and keep the override or append history of the key.

        :param self: This compiler.
        :param fields: Fields of the containing object, which this method changes.
        :param assignment: Assignment that supplies the operator and source location.
        :param child_path: Absolute path of the assigned field.
        :param value: Compiled value of the assignment.
        """
        name: str = child_path[-1]
        previous: Optional[Expression] = fields.get(name)
        operator: str = assignment.get_operator()
        appended: Tuple[Optional[Expression], Expression]
        bound: Tuple[List[str], None, Expression]
        value_span: Span
        entry_span: Span
        if operator == "+=":
            appended = (previous, value)
            entry_span = assignment.get_span()
            fields[name] = Expression("append", appended, entry_span)
            return
        if value.get_kind() in ("substitution", "concatenation"):
            value_span = value.get_span()
            bound = (child_path, None, value)
            value = Expression("binding", bound, value_span)
        fields[name] = Expression.combine(previous, value)

    def _check_cycle(self: Self, identity: str, span: Span) -> None:
        """
        Reject an include that is already open on the current expansion path.

        :param self: This compiler.
        :param identity: Canonical identity of the included document.
        :param span: Source location of the include statement.
        :raises HoconResolutionError: The identity is already being expanded.
        """
        if identity not in self._active:
            return
        names: List[str] = self._active + [identity]
        chain: str = " -> ".join(names)
        raise HoconResolutionError(f"Include cycle: {chain}", span)

    def _include(self: Self, node: Include, path: List[str], depth: int) -> Dict[str, Expression]:
        """
        Load an include, check for include cycles by source identifier, and build its field expressions.

        :param self: This compiler.
        :param node: Include statement identifying its referring source.
        :param path: Path where included fields are inserted and their references are first looked up.
        :param depth: Combined compilation depth.
        :return: Included fields compiled with their original source locations.
        :raises HoconResolutionError: No loader is selected, loading fails, or a cycle or limit is reached.
        """
        span: Span = node.get_span()
        target: str = node.get_target()
        if self._loader is None:
            raise HoconResolutionError("Include encountered without an include loader", span)
        self._include_count += 1
        if self._include_count > 1024:
            raise HoconResolutionError("Maximum include expansion count of 1024 exceeded", span)
        referring_id: str = span.get_source_id()
        source: IncludeSource
        try:
            source = self._loader.load(target, referring_id)
        except (OSError, UnicodeError, ValueError) as exc:
            raise HoconResolutionError(f"Cannot load include {target!r}: {exc}", span) from exc
        identity: str = source.get_source_id()
        if not identity:
            raise HoconResolutionError("Include loader returns an empty document identity", span)
        self._check_cycle(identity, span)
        document: Optional[Document] = self._documents.get(identity)
        included_text: str
        if document is None:
            included_text = source.get_text()
            document = Parser.from_text(included_text, source_id=identity)
            self._documents[identity] = document
        self._active.append(identity)
        root: Object
        expression: Expression
        try:
            root = document.get_root()
            expression = self._value(root, path, path, depth)
            return expression.get_payload()
        finally:
            self._active.pop()
