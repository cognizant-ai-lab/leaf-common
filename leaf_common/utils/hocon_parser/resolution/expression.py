from __future__ import annotations

from typing import Any
from typing import List
from typing import Optional
from typing import Self
from typing import Tuple

from leaf_common.utils.hocon_parser.diagnostics import Span


class Expression:
    """Describe a deferred computation and its source location."""

    def __init__(self: Self, kind: str, payload: Any, span: Span) -> None:
        """
        Constructor.

        :param kind: Operation name understood by the resolution session.
        :param payload: Input values, child expressions, or object fields owned by this expression.
        :param span: Source range for diagnostics.
        """
        self._kind: str = kind
        self._payload: Any = payload
        self._span: Span = span

    def get_kind(self: Self) -> str:
        """
        Return the operation category.

        :param self: This deferred computation.
        :return: Operation name understood by the resolution session.
        """
        return self._kind

    def get_payload(self: Self) -> Any:
        """
        Return the inputs to the computation without evaluating them.

        :param self: This deferred computation.
        :return: Input values, child expressions, or object fields owned by this expression.
        """
        return self._payload

    def get_span(self: Self) -> Span:
        """
        Return the source location of the operation.

        :param self: This deferred computation.
        :return: Source range for diagnostics.
        """
        return self._span

    @staticmethod
    def combine(older: Optional[Expression], newer: Expression) -> Expression:
        """
        Combine field definitions in order and link self-references to their earlier definition.

        :param older: Previous field expression, or None for a new field.
        :param newer: Overriding field expression with any local merge history.
        :return: Combined expression that keeps non-object values from merging objects across them.
        """
        kind: str = newer.get_kind()
        payload: Any = newer.get_payload()
        span: Span = newer.get_span()
        left: Expression
        right: Expression
        combined: Optional[Expression]
        previous: Optional[Expression]
        item: Expression
        path: List[str]
        value: Expression
        appended: Tuple[Optional[Expression], Expression]
        bound: Tuple[List[str], Optional[Expression], Expression]
        merged: Tuple[Expression, Expression]
        if kind == "merge":
            left, right = payload
            combined = Expression.combine(older, left)
            return Expression.combine(combined, right)
        if kind == "append":
            previous, item = payload
            if previous is not None:
                previous = Expression.combine(older, previous)
            else:
                previous = older
            appended = (previous, item)
            return Expression("append", appended, span)
        if kind == "binding":
            path, _, value = payload
            bound = (path, older, value)
            newer = Expression("binding", bound, span)
        if older is None:
            return newer
        merged = (older, newer)
        return Expression("merge", merged, span)
