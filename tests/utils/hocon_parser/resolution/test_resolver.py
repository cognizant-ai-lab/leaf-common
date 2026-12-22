import unittest
from typing import Any, Self
from unittest.mock import Mock, patch

from leaf_common.utils.hocon_parser import HoconResolutionError, Resolver, parse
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
        value = Resolver().loads("copy=${object}\nobject={a=${other.d}, b=3}\nother={c=${object.b},d=4}")
        self.assertEqual(value, {"copy": {"a": 4, "b": 3}, "object": {"a": 4, "b": 3}, "other": {"c": 3, "d": 4}})

    def test_missing_optional_values_and_null_are_distinct(self: Self) -> None:
        """
        Verify missing optional values and null are distinct.

        :param self: This test case.
        """
        value = Resolver().loads("a=1\na=${?missing}\nb=${?missing}\nc=null\nitems=[${?missing},null,2]")
        self.assertEqual(value, {"a": 1, "c": None, "items": [None, 2]})
        self.assertEqual(Resolver().loads("a=${?x}${?y}"), {})

    def test_config_precedes_environment_and_null_blocks_fallback(self: Self) -> None:
        """
        Verify config precedes environment and null blocks fallback.

        :param self: This test case.
        """
        resolver = Resolver(substitution_provider=EnvironmentSubstitutionProvider({"x": "external", "y": "external"}))
        self.assertEqual(
            resolver.loads("x=null\ny=config\na=${x}\nb=${y}"), {"x": None, "y": "config", "a": None, "b": "config"}
        )

    def test_scalar_concatenation_preserves_spelling_and_whitespace(self: Self) -> None:
        """
        Verify scalar concatenation preserves spelling and whitespace.

        :param self: This test case.
        """
        value = Resolver().loads('n=1e3\na=${n}" ms"\nb=true "=" null\nc=${?missing}  "x"')
        self.assertEqual(value, {"n": 1000.0, "a": "1e3 ms", "b": "true = null", "c": "  x"})

    def test_collection_concatenation_and_type_errors(self: Self) -> None:
        """
        Verify collection concatenation and type errors.

        :param self: This test case.
        """
        self.assertEqual(Resolver().loads("a=[1] ${?absent} [2]\nb={x=1} {y=2}"), {"a": [1, 2], "b": {"x": 1, "y": 2}})
        text: str
        # Each mixed category must fail instead of being coerced to a string.
        for text in ("a={} []", 'a="x" {}', 'a=[] " " []'):
            with self.subTest(text=text), self.assertRaisesRegex(HoconResolutionError, "Cannot concatenate"):
                Resolver().loads(text)

    def test_deep_merge_and_scalar_barrier(self: Self) -> None:
        """
        Verify deep merge and scalar barrier.

        :param self: This test case.
        """
        value = Resolver().loads("a={b={x=1}}\na={b={y=2}}\na={c=3}\nz={x=1}\nz=null\nz={y=2}")
        self.assertEqual(value, {"a": {"b": {"x": 1, "y": 2}, "c": 3}, "z": {"y": 2}})

    def test_self_references_use_prior_definition(self: Self) -> None:
        """
        Verify self references use prior definition.

        :param self: This test case.
        """
        cases: dict[str, Any] = {
            'a=1\na=${a}"2"\na=${a}"3"': {"a": "123"},
            "a=[1]\na=${a}[2]": {"a": [1, 2]},
            "a=${?a}foo": {"a": "foo"},
            'a={b=1}\na={b=${a.b}"2"}': {"a": {"b": "12"}},
            "a={x={c=1}}\na=${a.x}\na={x=2}": {"a": {"x": 2, "c": 1}},
        }
        text: str
        expected: Any
        # Cover scalar, array, nested-field, and dotted lookback independently.
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(Resolver().loads(text), expected)

    def test_cycles_and_missing_required_values_report_source(self: Self) -> None:
        """
        Verify cycles and missing required values report source.

        :param self: This test case.
        """
        text: str
        # Both immediate reference loops and self-containing collections must fail deterministically.
        for text in ("a=${a}", "a=${b}\nb=${a}", "a={b=${a}}", "a=[${a}]", "a=${missing}"):
            with self.subTest(text=text), self.assertRaisesRegex(HoconResolutionError, "memory/main:.*(cyclic|cycle)"):
                Resolver().loads(text, source_id="memory/main")
        self.assertEqual(Resolver().loads("a=${?a}"), {})

    def test_scalar_override_hides_unresolved_history(self: Self) -> None:
        """
        Verify scalar override hides unresolved history.

        :param self: This test case.
        """
        self.assertEqual(Resolver().loads("a=${missing}\na=42"), {"a": 42})
        self.assertEqual(Resolver().loads("a=${a}\na=42"), {"a": 42})

    def test_array_append_and_invalid_string_append(self: Self) -> None:
        """
        Verify array append and invalid string append.

        :param self: This test case.
        """
        self.assertEqual(Resolver().loads("a += 1\na += [2]\na += ${?absent}"), {"a": [1, [2]]})
        with self.assertRaisesRegex(HoconResolutionError, r"\+= requires an array"):
            Resolver().loads('a="original"\na += "new"')

    def test_include_order_scope_root_fallback_and_forward_reference(self: Self) -> None:
        """
        Verify include order scope root fallback and forward reference.

        :param self: This test case.
        """
        loader = MappingIncludeLoader({"defaults": "a=1\nb=${later}", "nested": "copy=${x}\nfallback=${global}\nx=2"})
        result = Resolver(loader).loads(
            'a=0\ninclude "defaults"\na=3\nlater=4\nglobal=5\ngroup {include "nested"\nx=7}'
        )
        self.assertEqual(result, {"a": 3, "b": 4, "later": 4, "global": 5, "group": {"copy": 7, "fallback": 5, "x": 7}})

    def test_include_append_retains_preceding_fields(self: Self) -> None:
        """
        Verify include append retains preceding fields.

        :param self: This test case.
        """
        resolver = Resolver(MappingIncludeLoader({"extras": "a += 2\na += 3"}))
        self.assertEqual(resolver.loads('a=[1]\ninclude "extras"'), {"a": [1, 2, 3]})

    def test_no_implicit_io_or_environment(self: Self) -> None:
        """
        Verify no implicit io or environment.

        :param self: This test case.
        """
        with patch("builtins.open", side_effect=AssertionError("unexpected file access")):
            self.assertEqual(Resolver().loads("a=1"), {"a": 1})
        with patch.dict("os.environ", {"secret": "not-selected"}, clear=True):
            self.assertEqual(Resolver().loads("a=${?secret}"), {})
        with self.assertRaisesRegex(HoconResolutionError, "without an include loader"):
            Resolver().loads('include "defaults"')

    def test_provider_strings_are_not_reparsed_and_typed_values_stay_typed(self: Self) -> None:
        """
        Verify provider strings are not reparsed and typed values stay typed.

        :param self: This test case.
        """
        resolver = Resolver(
            substitution_provider=MappingSubstitutionProvider(
                {"x": {"items": [1, None]}, "literal": "${secret}", "flag": False}
            )
        )
        self.assertEqual(
            resolver.loads("a=${x}\nb=${literal}\nc=${flag}"), {"a": {"items": [1, None]}, "b": "${secret}", "c": False}
        )

    def test_provider_and_loader_failures_retain_context(self: Self) -> None:
        """
        Verify provider and loader failures retain context.

        :param self: This test case.
        """
        provider = Mock(spec=SubstitutionProvider)
        provider.lookup.side_effect = OSError("provider unavailable")
        with self.assertRaisesRegex(HoconResolutionError, "main:1:3:.*provider unavailable"):
            Resolver(substitution_provider=provider).loads("x=${key}", source_id="main")
        loader = Mock(spec=IncludeLoader)
        loader.load.side_effect = PermissionError("denied")
        with self.assertRaisesRegex(HoconResolutionError, "main:1:1:.*denied"):
            Resolver(loader).loads('include "x"', source_id="main")

    def test_resolver_reuse_has_no_cross_call_state_or_output_aliasing(self: Self) -> None:
        """
        Verify resolver reuse has no cross call state or output aliasing.

        :param self: This test case.
        """
        resolver = Resolver()
        document = parse("a={x=[1]}\nb=${a}")
        first = resolver.resolve(document)
        first.get("a").get("x").append(2)
        self.assertEqual(first.get("b"), {"x": [1]})
        self.assertEqual(resolver.resolve(document), {"a": {"x": [1]}, "b": {"x": [1]}})

    def test_resolution_limits_and_invalid_options(self: Self) -> None:
        """
        Verify resolution limits and invalid options.

        :param self: This test case.
        """
        with self.assertRaisesRegex(HoconResolutionError, "depth"):
            Resolver(max_depth=3).loads("a={b={c={d=1}}}")
        with self.assertRaises(ValueError):
            Resolver(max_depth=0)
        with self.assertRaises(ValueError):
            Resolver(max_depth=129)
