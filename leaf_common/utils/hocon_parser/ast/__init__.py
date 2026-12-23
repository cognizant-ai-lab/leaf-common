from typing import TypeAlias
from typing import Union

from leaf_common.utils.hocon_parser.ast.array import Array
from leaf_common.utils.hocon_parser.ast.assignment import Assignment
from leaf_common.utils.hocon_parser.ast.concatenation import Concatenation
from leaf_common.utils.hocon_parser.ast.document import Document
from leaf_common.utils.hocon_parser.ast.include import Include
from leaf_common.utils.hocon_parser.ast.key import Key
from leaf_common.utils.hocon_parser.ast.literal import Literal
from leaf_common.utils.hocon_parser.ast.object import Object
from leaf_common.utils.hocon_parser.ast.substitution import Substitution

Value: TypeAlias = Union[Literal, Substitution, Concatenation, Array, Object]
Entry: TypeAlias = Union[Assignment, Include]

__all__ = [
    "Key",
    "Literal",
    "Substitution",
    "Concatenation",
    "Array",
    "Assignment",
    "Include",
    "Object",
    "Document",
    "Value",
    "Entry",
]
