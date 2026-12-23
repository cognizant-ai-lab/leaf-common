from collections import Counter
from typing import Any
from typing import Dict
from typing import Iterator
from typing import List
from typing import Optional
from typing import Tuple

from leaf_common.utils.hocon_parser.ast import Document
from leaf_common.utils.hocon_parser.diagnostics import Position
from leaf_common.utils.hocon_parser.diagnostics import Span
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
        root: SyntaxNode = document.get_root()
        stack: List[SyntaxNode] = [root]
        node: SyntaxNode
        children: List[SyntaxNode]
        tail: Iterator[SyntaxNode]
        # Visit the most recent node first to keep source order.
        while stack:
            node = stack.pop()
            yield node
            children = node.get_children()
            tail = reversed(children)
            stack.extend(tail)

    @staticmethod
    def inspect_document(document: Document) -> Dict[str, Any]:
        """
        Count syntax nodes and report compatibility decisions.

        :param document: Parsed document to inspect.
        :return: Counts, includes, warnings, and an unresolved status flag.
        """
        counts: Counter[str] = Counter()
        warnings: List[Dict[str, Any]] = []
        includes: List[Dict[str, Any]] = []
        Inspection.collect(document, counts, includes, warnings)
        document_span: Span = document.get_span()
        source_id: str = document_span.get_source_id()
        pairs: Any = counts.items()
        count_items: List[Tuple[str, int]] = sorted(pairs)
        sorted_counts: Dict[str, int] = dict(count_items)
        return {
            "source_id": source_id,
            "counts": sorted_counts,
            "includes": includes,
            "warnings": warnings,
            "resolved": False,
        }

    @staticmethod
    def collect(
        document: Document,
        counts: Counter[str],
        includes: List[Dict[str, Any]],
        warnings: List[Dict[str, Any]],
    ) -> None:
        """
        Walk the document and record node counts, include facts, and warnings.

        :param document: Parsed document to inspect.
        :param counts: Node-category counts that this method adds to.
        :param includes: Include facts that this method adds to.
        :param warnings: Compatibility warnings that this method adds to.
        """
        nodes: Iterator[SyntaxNode] = Inspection.walk(document)
        node: SyntaxNode
        node_class: type
        name: str
        facts: Dict[str, Any]
        include_fact: Optional[Dict[str, Any]]
        category: str
        message: Optional[str]
        warning: Dict[str, Any]
        # Collect public node facts without concrete-class dispatch.
        for node in nodes:
            node_class = type(node)
            name = node_class.__name__
            counts[name] = counts.get(name, 0) + 1
            facts = node.get_inspection()
            include_fact = facts.get("include")
            if include_fact is not None:
                includes.append(include_fact)
            if "optional" in facts:
                category = "RequiredSubstitution"
                if facts.get("optional"):
                    category = "OptionalSubstitution"
                counts[category] = counts.get(category, 0) + 1
                if facts.get("dotted"):
                    counts["DottedSubstitution"] = counts.get("DottedSubstitution", 0) + 1
            message = facts.get("message")
            if message is not None:
                warning = Inspection.warning(node, facts, message)
                warnings.append(warning)

    @staticmethod
    def warning(node: SyntaxNode, facts: Dict[str, Any], message: str) -> Dict[str, Any]:
        """
        Build one compatibility warning with the source location of its node.

        :param node: Syntax node that reports the warning.
        :param facts: Inspection facts of the node.
        :param message: Explanation given by the node.
        :return: Warning code, source location, and message.
        """
        span: Span = node.get_span()
        start: Position = span.get_start()
        line: int = start.get_line()
        column: int = start.get_column()
        code: Optional[str] = facts.get("code")
        return {"code": code, "line": line, "column": column, "message": message}

    @staticmethod
    def to_data(value: SyntaxNode) -> Dict[str, Any]:
        """
        Serialize a syntax node through its public serialization interface.

        :param value: Syntax node to serialize.
        :return: JSON-compatible fields with explicit node tags.
        """
        return value.to_data()


walk = Inspection.walk
inspect_document = Inspection.inspect_document
to_data = Inspection.to_data
