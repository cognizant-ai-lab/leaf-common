from collections import Counter
from collections.abc import Iterator
from typing import Any

from leaf_common.utils.hocon_parser.ast import Document
from leaf_common.utils.hocon_parser.diagnostics import Position
from leaf_common.utils.hocon_parser.interfaces.syntax_node import SyntaxNode


class Inspection:
    """Inspect syntax through node interfaces without evaluating configuration values."""

    @staticmethod
    def walk(document: Document) -> Iterator[SyntaxNode]:
        """
        Walk structural nodes in source order without location metadata.

        :param document: Parsed document to traverse.
        :return: Iterator over root and descendant syntax nodes.
        """
        stack: list[SyntaxNode] = [document.get_root()]
        while stack:
            node: SyntaxNode = stack.pop()
            yield node
            stack.extend(reversed(node.get_children()))

    @staticmethod
    def inspect_document(document: Document) -> dict[str, Any]:
        """
        Count syntax nodes and report compatibility decisions.

        :param document: Parsed document to inspect.
        :return: Counts, includes, warnings, and an unresolved status flag.
        """
        counts: Counter[str] = Counter()
        warnings: list[dict[str, Any]] = []
        includes: list[dict[str, Any]] = []
        node: SyntaxNode
        # Collect public node facts without concrete-class dispatch.
        for node in Inspection.walk(document):
            name: str = type(node).__name__
            counts[name] = counts.get(name, 0) + 1
            facts: dict[str, Any] = node.get_inspection()
            include_fact: dict[str, Any] | None = facts.get("include")
            if include_fact is not None:
                includes.append(include_fact)
            if "optional" in facts:
                category: str = "OptionalSubstitution" if facts.get("optional") else "RequiredSubstitution"
                counts[category] = counts.get(category, 0) + 1
                if facts.get("dotted"):
                    counts["DottedSubstitution"] = counts.get("DottedSubstitution", 0) + 1
            if facts.get("message") is not None:
                start: Position = node.get_span().get_start()
                warnings.append(
                    {
                        "code": facts.get("code"),
                        "line": start.get_line(),
                        "column": start.get_column(),
                        "message": facts.get("message"),
                    }
                )
        return {
            "source_id": document.get_span().get_source_id(),
            "counts": dict(sorted(counts.items())),
            "includes": includes,
            "warnings": warnings,
            "resolved": False,
        }

    @staticmethod
    def to_data(value: SyntaxNode) -> dict[str, Any]:
        """
        Serialize a syntax node through its public serialization interface.

        :param value: Syntax node to serialize.
        :return: JSON-compatible fields with explicit node tags.
        """
        return value.to_data()


walk = Inspection.walk
inspect_document = Inspection.inspect_document
to_data = Inspection.to_data
