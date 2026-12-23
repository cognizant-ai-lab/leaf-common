import unittest
from typing import Any
from typing import Dict
from typing import List
from typing import Self
from unittest.mock import Mock, patch

from leaf_common.utils.hocon_parser import HoconResolutionError, Resolver, parse
from leaf_common.utils.hocon_parser.ast import Document
from leaf_common.utils.hocon_parser.substitution import EnvironmentSubstitutionProvider
from leaf_common.utils.hocon_parser.interfaces.include_loader import IncludeLoader
from leaf_common.utils.hocon_parser.include_loaders.mapping_include_loader import MappingIncludeLoader
from leaf_common.utils.hocon_parser.substitution.mapping_substitution_provider import MappingSubstitutionProvider
from leaf_common.utils.hocon_parser.interfaces.substitution_provider import SubstitutionProvider


class TestResolver(unittest.TestCase):
    """Verify resolved values, include ordering, lazy merging, and explicit external boundaries."""

    def test_forward_typed_and_mutual_sibling_references(self: Self) -> None:
        """
        Verify forward typed and mutual sibling references.

        :param self: This test case.
        """
        resolver: Resolver = Resolver()
        value: Dict[str, Any] = resolver.loads("copy=${object}\nobject={a=${other.d}, b=3}\nother={c=${object.b},d=4}")
        self.assertEqual(value, {"copy": {"a": 4, "b": 3}, "object": {"a": 4, "b": 3}, "other": {"c": 3, "d": 4}})

    def test_missing_optional_values_and_null_are_distinct(self: Self) -> None:
        """
        Verify missing optional values and null are distinct.

        :param self: This test case.
        """
        resolver: Resolver = Resolver()
        value: Dict[str, Any] = resolver.loads("a=1\na=${?missing}\nb=${?missing}\nc=null\nitems=[${?missing},null,2]")
        self.assertEqual(value, {"a": 1, "c": None, "items": [None, 2]})
        other: Resolver = Resolver()
        empty: Dict[str, Any] = other.loads("a=${?x}${?y}")
        self.assertEqual(empty, {})

    def test_config_precedes_environment_and_null_blocks_fallback(self: Self) -> None:
        """
        Verify config precedes environment and null blocks fallback.

        :param self: This test case.
        """
        provider: EnvironmentSubstitutionProvider = EnvironmentSubstitutionProvider(
            {"x": "external", "y": "external"}
        )
        resolver: Resolver = Resolver(substitution_provider=provider)
        value: Dict[str, Any] = resolver.loads("x=null\ny=config\na=${x}\nb=${y}")
        self.assertEqual(value, {"x": None, "y": "config", "a": None, "b": "config"})

    def test_scalar_concatenation_preserves_spelling_and_whitespace(self: Self) -> None:
        """
        Verify scalar concatenation preserves spelling and whitespace.

        :param self: This test case.
        """
        resolver: Resolver = Resolver()
        value: Dict[str, Any] = resolver.loads('n=1e3\na=${n}" ms"\nb=true "=" null\nc=${?missing}  "x"')
        self.assertEqual(value, {"n": 1000.0, "a": "1e3 ms", "b": "true = null", "c": "  x"})

    def test_collection_concatenation_and_type_errors(self: Self) -> None:
        """
        Verify collection concatenation and type errors.

        :param self: This test case.
        """
        resolver: Resolver = Resolver()
        value: Dict[str, Any] = resolver.loads("a=[1] ${?absent} [2]\nb={x=1} {y=2}")
        self.assertEqual(value, {"a": [1, 2], "b": {"x": 1, "y": 2}})
        text: str
        mixed: Resolver
        # Each mixed category must fail instead of being coerced to a string.
        for text in ("a={} []", 'a="x" {}', 'a=[] " " []'):
            with self.subTest(text=text), self.assertRaisesRegex(HoconResolutionError, "Cannot concatenate"):
                mixed = Resolver()
                mixed.loads(text)

    def test_deep_merge_and_scalar_barrier(self: Self) -> None:
        """
        Verify deep merge and scalar barrier.

        :param self: This test case.
        """
        resolver: Resolver = Resolver()
        value: Dict[str, Any] = resolver.loads("a={b={x=1}}\na={b={y=2}}\na={c=3}\nz={x=1}\nz=null\nz={y=2}")
        self.assertEqual(value, {"a": {"b": {"x": 1, "y": 2}, "c": 3}, "z": {"y": 2}})

    def test_self_references_use_prior_definition(self: Self) -> None:
        """
        Verify self references use prior definition.

        :param self: This test case.
        """
        cases: Dict[str, Any] = {
            'a=1\na=${a}"2"\na=${a}"3"': {"a": "123"},
            "a=[1]\na=${a}[2]": {"a": [1, 2]},
            "a=${?a}foo": {"a": "foo"},
            'a={b=1}\na={b=${a.b}"2"}': {"a": {"b": "12"}},
            "a={x={c=1}}\na=${a.x}\na={x=2}": {"a": {"x": 2, "c": 1}},
        }
        text: str
        expected: Any
        resolver: Resolver
        value: Dict[str, Any]
        # Cover scalar, array, nested-field, and dotted lookback independently.
        for text, expected in cases.items():
            with self.subTest(text=text):
                resolver = Resolver()
                value = resolver.loads(text)
                self.assertEqual(value, expected)

    def test_cycles_and_missing_required_values_report_source(self: Self) -> None:
        """
        Verify cycles and missing required values report source.

        :param self: This test case.
        """
        text: str
        cyclic: Resolver
        # Both immediate reference loops and self-containing collections must fail deterministically.
        for text in ("a=${a}", "a=${b}\nb=${a}", "a={b=${a}}", "a=[${a}]", "a=${missing}"):
            with self.subTest(text=text), self.assertRaisesRegex(HoconResolutionError, "memory/main:.*(cyclic|cycle)"):
                cyclic = Resolver()
                cyclic.loads(text, source_id="memory/main")
        resolver: Resolver = Resolver()
        value: Dict[str, Any] = resolver.loads("a=${?a}")
        self.assertEqual(value, {})

    def test_scalar_override_hides_unresolved_history(self: Self) -> None:
        """
        Verify scalar override hides unresolved history.

        :param self: This test case.
        """
        first: Resolver = Resolver()
        missing: Dict[str, Any] = first.loads("a=${missing}\na=42")
        self.assertEqual(missing, {"a": 42})
        second: Resolver = Resolver()
        looping: Dict[str, Any] = second.loads("a=${a}\na=42")
        self.assertEqual(looping, {"a": 42})

    def test_array_append_and_invalid_string_append(self: Self) -> None:
        """
        Verify array append and invalid string append.

        :param self: This test case.
        """
        resolver: Resolver = Resolver()
        value: Dict[str, Any] = resolver.loads("a += 1\na += [2]\na += ${?absent}")
        self.assertEqual(value, {"a": [1, [2]]})
        invalid: Resolver = Resolver()
        with self.assertRaisesRegex(HoconResolutionError, r"\+= requires an array"):
            invalid.loads('a="original"\na += "new"')

    def test_include_order_scope_root_fallback_and_forward_reference(self: Self) -> None:
        """
        Verify include order scope root fallback and forward reference.

        :param self: This test case.
        """
        sources: Dict[str, str] = {
            "defaults": "a=1\nb=${later}",
            "nested": "copy=${x}\nfallback=${global}\nx=2",
        }
        loader: MappingIncludeLoader = MappingIncludeLoader(sources)
        resolver: Resolver = Resolver(loader)
        text: str = 'a=0\ninclude "defaults"\na=3\nlater=4\nglobal=5\ngroup {include "nested"\nx=7}'
        result: Dict[str, Any] = resolver.loads(text)
        expected: Dict[str, Any] = {
            "a": 3,
            "b": 4,
            "later": 4,
            "global": 5,
            "group": {"copy": 7, "fallback": 5, "x": 7},
        }
        self.assertEqual(result, expected)

    def test_include_append_retains_preceding_fields(self: Self) -> None:
        """
        Verify include append retains preceding fields.

        :param self: This test case.
        """
        loader: MappingIncludeLoader = MappingIncludeLoader({"extras": "a += 2\na += 3"})
        resolver: Resolver = Resolver(loader)
        value: Dict[str, Any] = resolver.loads('a=[1]\ninclude "extras"')
        self.assertEqual(value, {"a": [1, 2, 3]})

    def test_no_implicit_io_or_environment(self: Self) -> None:
        """
        Verify no implicit io or environment.

        :param self: This test case.
        """
        value: Dict[str, Any]
        with patch("builtins.open", side_effect=AssertionError("unexpected file access")):
            offline: Resolver = Resolver()
            value = offline.loads("a=1")
        self.assertEqual(value, {"a": 1})
        with patch.dict("os.environ", {"secret": "not-selected"}, clear=True):
            isolated: Resolver = Resolver()
            value = isolated.loads("a=${?secret}")
        self.assertEqual(value, {})
        unloaded: Resolver = Resolver()
        with self.assertRaisesRegex(HoconResolutionError, "without an include loader"):
            unloaded.loads('include "defaults"')

    def test_provider_strings_are_not_reparsed_and_typed_values_stay_typed(self: Self) -> None:
        """
        Verify provider strings are not reparsed and typed values stay typed.

        :param self: This test case.
        """
        values: Dict[str, Any] = {"x": {"items": [1, None]}, "literal": "${secret}", "flag": False}
        provider: MappingSubstitutionProvider = MappingSubstitutionProvider(values)
        resolver: Resolver = Resolver(substitution_provider=provider)
        result: Dict[str, Any] = resolver.loads("a=${x}\nb=${literal}\nc=${flag}")
        expected: Dict[str, Any] = {"a": {"items": [1, None]}, "b": "${secret}", "c": False}
        self.assertEqual(result, expected)

    def test_provider_and_loader_failures_retain_context(self: Self) -> None:
        """
        Verify provider and loader failures retain context.

        :param self: This test case.
        """
        provider: Mock = Mock(spec=SubstitutionProvider)
        provider.lookup.side_effect = OSError("provider unavailable")
        failing_provider: Resolver = Resolver(substitution_provider=provider)
        with self.assertRaisesRegex(HoconResolutionError, "main:1:3:.*provider unavailable"):
            failing_provider.loads("x=${key}", source_id="main")
        loader: Mock = Mock(spec=IncludeLoader)
        loader.load.side_effect = PermissionError("denied")
        failing_loader: Resolver = Resolver(loader)
        with self.assertRaisesRegex(HoconResolutionError, "main:1:1:.*denied"):
            failing_loader.loads('include "x"', source_id="main")

    def test_resolver_reuse_has_no_cross_call_state_or_output_aliasing(self: Self) -> None:
        """
        Verify resolver reuse has no cross call state or output aliasing.

        :param self: This test case.
        """
        resolver: Resolver = Resolver()
        document: Document = parse("a={x=[1]}\nb=${a}")
        first: Dict[str, Any] = resolver.resolve(document)
        nested: Dict[str, Any] = first.get("a")
        elements: List[Any] = nested.get("x")
        elements.append(2)
        self.assertEqual(first.get("b"), {"x": [1]})
        second: Dict[str, Any] = resolver.resolve(document)
        self.assertEqual(second, {"a": {"x": [1]}, "b": {"x": [1]}})

    def test_resolution_limits_and_invalid_options(self: Self) -> None:
        """
        Verify resolution limits and invalid options.

        :param self: This test case.
        """
        shallow: Resolver = Resolver(max_depth=3)
        with self.assertRaisesRegex(HoconResolutionError, "depth"):
            shallow.loads("a={b={c={d=1}}}")
        with self.assertRaises(ValueError):
            Resolver(max_depth=0)
        with self.assertRaises(ValueError):
            Resolver(max_depth=129)
