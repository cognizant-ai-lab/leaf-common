from typing import Any
from typing import Callable
from typing import Dict
from typing import FrozenSet
from typing import List
from typing import Optional
from typing import Self
from typing import Set
from typing import Tuple

from leaf_common.utils.hocon_parser.diagnostics import Span
from leaf_common.utils.hocon_parser.resolution.expression import Expression
from leaf_common.utils.hocon_parser.resolution.external_value import ExternalValue
from leaf_common.utils.hocon_parser.resolution.hocon_resolution_error import HoconResolutionError
from leaf_common.utils.hocon_parser.interfaces.lookup_result import LookupResult
from leaf_common.utils.hocon_parser.resolution.resolution_cycle_error import ResolutionCycleError
from leaf_common.utils.hocon_parser.resolution.resolved_value import ResolvedValue
from leaf_common.utils.hocon_parser.interfaces.substitution_provider import SubstitutionProvider
from leaf_common.utils.hocon_parser.resolution.value_operations import ValueOperations


class ResolutionSession:
    """Resolve one document, cache computed values, track earlier definitions, and report reference cycles."""

    _MISSING: object = object()

    def __init__(self: Self, root: Expression, provider: Optional[SubstitutionProvider], max_depth: int) -> None:
        """
        Create isolated evaluation state for a single resolution operation.

        :param self: This resolution session.
        :param root: Compiled root object.
        :param provider: Explicit external fallback source, or None.
        :param max_depth: Maximum nesting when evaluating expressions or building the output.
        """
        self._root: Expression = root
        self._provider: Optional[SubstitutionProvider] = provider
        self._max_depth: int = max_depth
        self._cache: Dict[Expression, ResolvedValue] = {}
        self._active: Set[Expression] = set()
        self._bindings: List[Tuple[List[str], Optional[Expression]]] = []

    def resolve(self: Self) -> Dict[str, Any]:
        """
        Build a new configuration dictionary without modifying input syntax or provider values.

        :param self: This resolution session.
        :return: Independent JSON-compatible configuration dictionary.
        :raises HoconResolutionError: A required value, type rule, cycle, or resource limit fails.
        """
        ancestors: FrozenSet[Expression] = frozenset()
        return self._materialize(self._root, ancestors)

    def _evaluate(self: Self, expression: Expression) -> ResolvedValue:
        """
        Evaluate and cache an operation, leaving object fields and array elements unevaluated until needed.

        :param self: This resolution session.
        :param expression: Operation to evaluate.
        :return: Scalar, object or array with deferred contents, or an explicit missing value.
        :raises HoconResolutionError: Evaluation exceeds its depth or a value rule fails.
        :raises ResolutionCycleError: The expression is already being evaluated.
        """
        cached: Optional[ResolvedValue] = self._cache.get(expression)
        if cached is not None:
            return cached
        span: Span = expression.get_span()
        if expression in self._active:
            raise ResolutionCycleError("Substitution cycle has no earlier value", span)
        if len(self._active) >= self._max_depth:
            raise HoconResolutionError("Maximum reference evaluation depth exceeded", span)
        self._active.add(expression)
        try:
            value: ResolvedValue = self._operation(expression)
            self._cache[expression] = value
            return value
        finally:
            self._active.remove(expression)

    def _operation(self: Self, expression: Expression) -> ResolvedValue:
        """
        Choose how to evaluate an expression based on its operation kind.

        :param self: This resolution session.
        :param expression: Operation and source metadata.
        :return: Evaluated operation value.
        :raises HoconResolutionError: The operation is invalid or a dependency fails.
        """
        kind: str = expression.get_kind()
        payload: Any = expression.get_payload()
        if kind in ("object", "array"):
            return ResolvedValue(kind, payload)
        text: str
        if kind == "literal":
            value, raw, style = payload
            text = raw
            if style in ("string", "multiline_string", "bare"):
                text = str(value)
            return ResolvedValue("scalar", value, text)
        handlers: Dict[str, Callable[[Expression], ResolvedValue]] = {
            "binding": self._binding,
            "merge": self._merge,
            "append": self._append,
            "substitution": self._reference,
            "concatenation": self._concatenation,
        }
        handler: Optional[Callable[[Expression], ResolvedValue]] = handlers.get(kind)
        if handler is None:
            span: Span = expression.get_span()
            raise HoconResolutionError(f"Unknown resolution operation: {kind}", span)
        return handler(expression)

    def _binding(self: Self, expression: Expression) -> ResolvedValue:
        """
        Resolve a potentially self-referential field against its previous definition.

        :param self: This resolution session.
        :param expression: Field path, previous expression, and current reference or concatenation.
        :return: Field value computed using its earlier definition when it refers to itself.
        :raises HoconResolutionError: The field cannot be resolved.
        """
        payload: Any = expression.get_payload()
        path, previous, value = payload
        binding: Tuple[List[str], Optional[Expression]] = (path, previous)
        self._bindings.append(binding)
        try:
            return self._evaluate(value)
        finally:
            self._bindings.pop()

    def _merge(self: Self, expression: Expression) -> ResolvedValue:
        """
        Apply a later definition, skipping earlier values when the later value replaces them.

        :param self: This resolution session.
        :param expression: Earlier and later field expressions.
        :return: Overridden or deeply merged value.
        :raises HoconResolutionError: A necessary field value fails resolution.
        """
        payload: Any = expression.get_payload()
        older, newer = payload
        right: ResolvedValue = self._evaluate(newer)
        if not right.is_missing() and right.get_kind() != "object":
            return right
        left: ResolvedValue = self._evaluate(older)
        return ValueOperations.merge(left, right)

    def _append(self: Self, expression: Expression) -> ResolvedValue:
        """
        Append an unevaluated element to an array, creating the array if it is absent.

        :param self: This resolution session.
        :param expression: Previous field expression and new element expression.
        :return: Array containing the appended element without flattening nested arrays.
        :raises HoconResolutionError: The previous value is present and is not an array.
        """
        payload: Any = expression.get_payload()
        older, item = payload
        previous: ResolvedValue = ResolvedValue("missing")
        if older is not None:
            previous = self._evaluate(older)
        if previous.is_missing():
            previous = ResolvedValue("array", [])
        if previous.get_kind() != "array":
            span: Span = expression.get_span()
            raise HoconResolutionError("+= requires an array as the previous value", span)
        elements: List[Any] = previous.get_payload()
        return ResolvedValue("array", elements + [item])

    def _concatenation(self: Self, expression: Expression) -> ResolvedValue:
        """
        Resolve adjacent parts before choosing string or collection concatenation.

        :param self: This resolution session.
        :param expression: Adjacent expressions and their exact separators.
        :return: Concatenated value or absent optional value.
        :raises HoconResolutionError: Parts fail resolution or have incompatible categories.
        """
        payload: Any = expression.get_payload()
        parts, separators = payload
        values: List[ResolvedValue] = []
        part: Expression
        resolved: ResolvedValue
        # Resolve each part while preserving its original position for scalar whitespace.
        for part in parts:
            resolved = self._evaluate(part)
            values.append(resolved)
        span: Span = expression.get_span()
        return ValueOperations.concatenate(values, separators, span)

    def _reference(self: Self, expression: Expression) -> ResolvedValue:
        """
        Look up configuration values before asking the supplied provider for a fallback.

        :param self: This resolution session.
        :param expression: Path, include scope, and optional flag.
        :return: Typed target value or missing optional value.
        :raises HoconResolutionError: A required target is absent or an external lookup fails.
        """
        payload: Any = expression.get_payload()
        path, scope, optional = payload
        candidates: List[List[str]] = [path]
        if scope:
            candidates = [scope + path, path]
        candidate: List[str]
        value: ResolvedValue
        # Included documents first see their insertion prefix, then the root configuration.
        for candidate in candidates:
            try:
                value = self._lookup(candidate)
            except ResolutionCycleError:
                if optional:
                    return ResolvedValue("missing")
                raise
            if not value.is_missing():
                return value
        external: Optional[ResolvedValue] = self._from_provider(path, expression)
        if external is not None:
            return external
        if optional:
            return ResolvedValue("missing")
        name: str = ".".join(path)
        span: Span = expression.get_span()
        raise HoconResolutionError(f"Unresolved or cyclic substitution ${{{name}}}", span)

    def _from_provider(self: Self, path: List[str], expression: Expression) -> Optional[ResolvedValue]:
        """
        Ask the supplied provider for a value that the configuration does not give.

        :param self: This resolution session.
        :param path: Absolute path of the reference.
        :param expression: Reference expression, used for diagnostics.
        :return: Typed value from the provider, or None when there is no provider or no value.
        :raises HoconResolutionError: The external lookup fails.
        """
        if self._provider is None:
            return None
        name: str = ".".join(path)
        span: Span = expression.get_span()
        result: LookupResult
        try:
            result = self._provider.lookup(path)
        except (OSError, UnicodeError, ValueError) as exc:
            raise HoconResolutionError(f"Substitution provider failed for {name}: {exc}", span) from exc
        if not result.is_found():
            return None
        external: Any = result.get_value()
        compiled: Expression = ExternalValue.compile(external, span)
        return self._evaluate(compiled)

    def _lookup(self: Self, path: List[str]) -> ResolvedValue:
        """
        Look up a path, using the nearest earlier definition for a field that refers to itself.

        :param self: This resolution session.
        :param path: Absolute path candidate.
        :return: Selected typed value or explicit missing value.
        :raises HoconResolutionError: A selected dependency fails resolution.
        """
        bindings: List[Tuple[List[str], Optional[Expression]]] = list(self._bindings)
        bindings.reverse()
        prefix: List[str]
        previous: Optional[Expression]
        length: int
        remainder: List[str]
        # Only an ancestor binding can alter a path; unrelated fields retain forward lookup.
        for prefix, previous in bindings:
            length = len(prefix)
            if path[:length] == prefix:
                if previous is None:
                    return ResolvedValue("missing")
                remainder = path[length:]
                return self._walk(previous, remainder)
        return self._walk(self._root, path)

    def _walk(self: Self, expression: Expression, path: List[str]) -> ResolvedValue:
        """
        Follow an object path without evaluating unrelated fields.

        :param self: This resolution session.
        :param expression: Starting expression.
        :param path: Remaining literal key segments.
        :return: Selected value or missing when a segment is not an object key.
        :raises HoconResolutionError: A necessary path component fails evaluation.
        """
        value: ResolvedValue = self._evaluate(expression)
        segment: str
        fields: Dict[str, Expression]
        child: Optional[Expression]
        # Objects are inspected one field at a time to avoid false sibling cycles.
        for segment in path:
            if value.get_kind() != "object":
                return ResolvedValue("missing")
            fields = value.get_payload()
            child = fields.get(segment)
            if child is None:
                return ResolvedValue("missing")
            value = self._evaluate(child)
        return value

    def _materialize(self: Self, expression: Expression, ancestors: FrozenSet[Expression]) -> Any:
        """
        Produce independent Python values and omit missing optional fields or elements.

        :param self: This resolution session.
        :param expression: Expression to evaluate and copy into the final output.
        :param ancestors: Expressions whose output containers are currently being built.
        :return: JSON-compatible value or the internal marker for a missing value.
        :raises HoconResolutionError: A value cannot be evaluated or the output exceeds the nesting limit.
        :raises ResolutionCycleError: A collection contains itself through substitutions.
        """
        span: Span = expression.get_span()
        if expression in ancestors:
            raise ResolutionCycleError("Substitution cycle in an object or array", span)
        if len(ancestors) >= self._max_depth:
            raise HoconResolutionError("Maximum materialization depth exceeded", span)
        value: ResolvedValue = self._evaluate(expression)
        if value.is_missing():
            return self._MISSING
        if value.get_kind() == "scalar":
            return value.get_payload()
        ancestors = ancestors | {expression}
        return self._collection(value, ancestors)

    def _collection(self: Self, value: ResolvedValue, ancestors: FrozenSet[Expression]) -> Any:
        """
        Build a dictionary or list from its child expressions, preserving their order.

        :param self: This resolution session.
        :param value: Object or array whose contents are not yet fully evaluated.
        :param ancestors: Containing expressions checked to detect objects or arrays that contain themselves.
        :return: Independent dictionary or list without missing optional values.
        :raises HoconResolutionError: A child fails resolution.
        """
        child: Expression
        item: Any
        payload: Any = value.get_payload()
        if value.get_kind() == "object":
            result: Dict[str, Any] = {}
            name: str
            # Omitted optional overrides leave their previous value through the merge operation.
            for name, child in payload.items():
                item = self._materialize(child, ancestors)
                if item is not self._MISSING:
                    result[name] = item
            return result
        items: List[Any] = []
        # Optional missing references remove array elements without introducing null placeholders.
        for child in payload:
            item = self._materialize(child, ancestors)
            if item is not self._MISSING:
                items.append(item)
        return items
