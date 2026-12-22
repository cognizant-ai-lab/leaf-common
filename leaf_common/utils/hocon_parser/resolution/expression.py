from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Self

from leaf_common.utils.hocon_parser.diagnostics import Span


@dataclass(frozen=True, slots=True, eq=False)
class Expression:
    """Describe a deferred computation and its source location."""

    kind: str
    payload: Any
    span: Span

    def get_kind(self: Self) -> str:
        """
        Return the operation category.

        :param self: This deferred computation.
        :return: Operation name understood by the resolution session.
        """
        return self.kind

    def get_payload(self: Self) -> Any:
        """
        Return the inputs to the computation without evaluating them.

        :param self: This deferred computation.
        :return: Input values, child expressions, or object fields owned by this expression.
        """
        return self.payload

    def get_span(self: Self) -> Span:
        """
        Return the source location of the operation.

        :param self: This deferred computation.
        :return: Source range for diagnostics.
        """
        return self.span

    @staticmethod
    def combine(older: Expression | None, newer: Expression) -> Expression:
        """
        Combine field definitions in order and link self-references to their earlier definition.

        :param older: Previous field expression, or None for a new field.
        :param newer: Overriding field expression with any local merge history.
        :return: Combined expression that keeps non-object values from merging objects across them.
        """
        if newer.get_kind() == "merge":
            left, right = newer.get_payload()
            return Expression.combine(Expression.combine(older, left), right)
        if newer.get_kind() == "append":
            previous, item = newer.get_payload()
            previous = Expression.combine(older, previous) if previous is not None else older
            return Expression("append", (previous, item), newer.get_span())
        if newer.get_kind() == "binding":
            path, _, value = newer.get_payload()
            newer = Expression("binding", (path, older, value), newer.get_span())
        if older is None:
            return newer
        return Expression("merge", (older, newer), newer.get_span())
