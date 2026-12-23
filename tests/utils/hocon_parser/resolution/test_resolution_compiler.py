import unittest
from typing import Any
from typing import Dict
from typing import Self

from leaf_common.utils.hocon_parser import HoconResolutionError, HoconSyntaxError, Resolver
from leaf_common.utils.hocon_parser.include_loaders.mapping_include_loader import MappingIncludeLoader


class TestResolutionCompiler(unittest.TestCase):
    """Verify include expansion boundaries through the public resolution entry point."""

    def test_include_cycles_use_normalized_identities(self: Self) -> None:
        """
        Verify include cycles use normalized identities.

        :param self: This test case.
        """
        loader: MappingIncludeLoader = MappingIncludeLoader({"a": 'include "sub/../b"', "b": 'include "a"'})
        resolver: Resolver = Resolver(loader)
        with self.assertRaisesRegex(HoconResolutionError, "Include cycle: a -> b -> a"):
            resolver.loads('include "b"', source_id="a")

    def test_repeated_includes_are_not_cycles(self: Self) -> None:
        """
        Verify repeated includes are not cycles.

        :param self: This test case.
        """
        loader: MappingIncludeLoader = MappingIncludeLoader({"a": "x=1"})
        resolver: Resolver = Resolver(loader)
        value: Dict[str, Any] = resolver.loads('include "a"\ninclude "a"')
        self.assertEqual(value, {"x": 1})

    def test_included_syntax_errors_keep_child_source_locations(self: Self) -> None:
        """
        Verify included syntax errors keep child source locations.

        :param self: This test case.
        """
        loader: MappingIncludeLoader = MappingIncludeLoader({"bad": "x="})
        resolver: Resolver = Resolver(loader)
        with self.assertRaisesRegex(HoconSyntaxError, "bad:1:3:"):
            resolver.loads('include "bad"')

    def test_include_depth_limit(self: Self) -> None:
        """
        Verify include depth limit.

        :param self: This test case.
        """
        sources: Dict[str, str] = {}
        index: int
        # Acyclic include chains must still respect the configured combined nesting limit.
        for index in range(10):
            sources[str(index)] = f'include "{index + 1}"'
        sources["10"] = "x=1"
        loader: MappingIncludeLoader = MappingIncludeLoader(sources)
        resolver: Resolver = Resolver(loader, max_depth=5)
        with self.assertRaisesRegex(HoconResolutionError, "depth"):
            resolver.loads('include "0"')
