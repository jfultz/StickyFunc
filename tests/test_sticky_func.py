"""Unit tests for StickyFunc.

Run from the repository root with:

    python -m unittest discover -s tests -v

The tests run outside Sublime Text against a small fake `View` (see FakeView)
that implements just the parts of Sublime's API the plugin uses. They check the
plugin's own logic: choosing the first fully visible line, deciding whether the
function header is off screen, extracting and cleaning the header text, the
annotation HTML, and the click-to-jump behaviour. They do NOT check that
Sublime's syntax definitions mark functions with `meta.function`; that needs a
real editor (use "StickyFunc: Debug" to inspect a view).
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import sublime_stub  # noqa: E402  (installs fake sublime modules)
import sticky_func  # noqa: E402

Region = sublime_stub.Region

LINE_H = 20  # fake pixels per line


class FakeSelection:
    def __init__(self):
        self.regions = [Region(0)]

    def clear(self):
        self.regions = []

    def add(self, region):
        self.regions.append(region)


class FakeViewSettings:
    def __init__(self, data):
        self.data = data

    def get(self, name, default=None):
        return self.data.get(name, default)


class FakeView:
    """A text buffer with fixed-height, non-wrapping lines.

    functions: (first_row, last_row) pairs; each is a `meta.function` scope from
    the first non-blank character of first_row to the end of last_row.
    A `{` counts as `punctuation.section.block.begin` unless it directly follows
    an identifier character (so the `{` in `a{1}` does not, while a `{` after a
    space, `)` or newline does).
    """

    def __init__(self, text, functions=(), top=0.0, view_settings=None):
        self.text = text
        self.lines = text.split("\n")
        self.starts = []
        pos = 0
        for line in self.lines:
            self.starts.append(pos)
            pos += len(line) + 1
        self.ranges = []
        for first, last in functions:
            a = self.starts[first] + (len(self.lines[first]) -
                                      len(self.lines[first].lstrip()))
            b = self.starts[last] + len(self.lines[last])
            self.ranges.append((a, b))
        self.y = top * LINE_H
        self._settings = FakeViewSettings(view_settings or {})
        self._sel = FakeSelection()
        self.viewport_calls = []
        self.status = {}
        self.regions = {}

    # -- text -------------------------------------------------------------
    def size(self):
        return len(self.text)

    def substr(self, region):
        return self.text[region.a:region.b]

    def rowcol(self, pt):
        row = self.text.count("\n", 0, pt)
        return row, pt - self.starts[row]

    def text_point(self, row, col):
        return self.starts[row] + col

    def line(self, pt):
        row = self.rowcol(pt)[0]
        start = self.starts[row]
        return Region(start, start + len(self.lines[row]))

    def find(self, pattern, start, _flags=0):
        idx = self.text.find(pattern, start)
        return Region(-1, -1) if idx == -1 else Region(idx, idx + len(pattern))

    # -- scopes -----------------------------------------------------------
    def _range_at(self, pt):
        for a, b in self.ranges:
            if a <= pt < b:
                return Region(a, b)
        return None

    def match_selector(self, pt, selector):
        if selector == "source":
            return True
        if selector == "meta.function":
            return self._range_at(pt) is not None
        if selector == "punctuation.section.block.begin":
            if pt >= len(self.text) or self.text[pt] != "{":
                return False
            prev = self.text[pt - 1] if pt > 0 else "\n"
            return not (prev.isalnum() or prev == "_")
        return False

    def expand_to_scope(self, pt, selector):
        return self._range_at(pt) if selector == "meta.function" else None

    # -- layout -----------------------------------------------------------
    def viewport_position(self):
        return (0, self.y)

    def set_viewport_position(self, pos, animate=True):
        self.viewport_calls.append((pos, animate))

    def layout_to_text(self, xy):
        row = int(xy[1] // LINE_H)
        row = max(0, min(row, len(self.lines) - 1))
        return self.starts[row]

    def text_to_layout(self, pt):
        return (0, self.rowcol(pt)[0] * LINE_H)

    # -- misc view API ----------------------------------------------------
    def settings(self):
        return self._settings

    def sel(self):
        return self._sel

    def set_status(self, key, value):
        self.status[key] = value

    def erase_status(self, key):
        self.status.pop(key, None)

    def add_regions(self, key, regions, scope="", flags=0, annotations=None,
                    annotation_color="", on_navigate=None, **_kw):
        self.regions[key] = {
            "regions": regions,
            "annotations": annotations,
            "color": annotation_color,
            "on_navigate": on_navigate,
        }

    def erase_regions(self, key):
        self.regions.pop(key, None)


CPP = "\n".join([
    "#include <x>",                       # 0
    "",                                   # 1
    "static bool f(int a,   // comment",  # 2
    "              int b)",               # 3
    "{",                                  # 4
    "    int x = 1;",                     # 5
    "    return x;",                      # 6
    "}",                                  # 7
    "",                                   # 8
    "int g() { return 0; }",              # 9
])
CPP_FUNCS = [(2, 7), (9, 9)]


def cpp_view(top, **kwargs):
    return FakeView(CPP, CPP_FUNCS, top=top, **kwargs)


class OptionsTestCase(unittest.TestCase):
    def setUp(self):
        sublime_stub.SETTINGS.clear()

    def tearDown(self):
        sublime_stub.SETTINGS.clear()


class CleanTests(unittest.TestCase):
    def test_collapses_whitespace(self):
        self.assertEqual(sticky_func._clean("  a \n\t b   c "), "a b c")

    def test_strips_comments(self):
        text = "int f(int a, /* old */ int b) // trailing\n"
        self.assertEqual(sticky_func._clean(text), "int f(int a, int b)")


class FirstFullLineTests(unittest.TestCase):
    def test_aligned_top_is_that_line(self):
        view = cpp_view(top=5)
        self.assertEqual(view.rowcol(sticky_func._first_full_line(view).a)[0], 5)

    def test_partial_top_line_is_skipped(self):
        view = cpp_view(top=4.4)
        self.assertEqual(view.rowcol(sticky_func._first_full_line(view).a)[0], 5)

    def test_past_the_end_returns_none(self):
        view = FakeView("only line", top=0.5)
        self.assertIsNone(sticky_func._first_full_line(view))


class ComputeTests(OptionsTestCase):
    def test_shows_header_when_inside_function_with_header_offscreen(self):
        info = sticky_func.compute(cpp_view(top=5))
        self.assertEqual(info["num"], 3)  # 1-based line of the signature
        self.assertEqual(info["text"], "static bool f(int a, int b)")

    def test_nothing_when_header_still_visible(self):
        self.assertIsNone(sticky_func.compute(cpp_view(top=2)))

    def test_partially_visible_header_still_counts_as_offscreen(self):
        # The signature line is cut off at the top, so the first full line
        # (row 3) is inside the function and the header is shown.
        info = sticky_func.compute(cpp_view(top=2.4))
        self.assertEqual(info["num"], 3)

    def test_opening_brace_line_is_inside_the_function(self):
        info = sticky_func.compute(cpp_view(top=4))
        self.assertEqual(info["num"], 3)

    def test_nothing_outside_functions(self):
        self.assertIsNone(sticky_func.compute(cpp_view(top=1)))
        self.assertIsNone(sticky_func.compute(cpp_view(top=8)))

    def test_always_show_overrides_visible_header(self):
        sublime_stub.SETTINGS["always_show"] = True
        info = sticky_func.compute(cpp_view(top=2))
        self.assertEqual(info["num"], 3)

    def test_one_line_function_never_shows(self):
        self.assertIsNone(sticky_func.compute(cpp_view(top=9)))

    def test_constructor_initializer_braces_do_not_end_the_header(self):
        text = "\n".join([
            "Foo::Foo()",           # 0
            "    : a{1}, b(2)",     # 1
            "{",                    # 2
            "    init();",          # 3
            "    more();",          # 4
            "}",                    # 5
        ])
        info = sticky_func.compute(FakeView(text, [(0, 5)], top=3))
        self.assertEqual(info["text"], "Foo::Foo() : a{1}, b(2)")

    def test_braceless_language_uses_first_line_only(self):
        text = "\n".join([
            "def foo(a,",           # 0
            "        b):",          # 1
            "    x = 1",            # 2
            "    return x",         # 3
        ])
        info = sticky_func.compute(FakeView(text, [(0, 3)], top=2))
        self.assertEqual(info["text"], "def foo(a,")

    def test_long_headers_are_truncated(self):
        sublime_stub.SETTINGS["max_length"] = 10
        info = sticky_func.compute(cpp_view(top=5))
        self.assertEqual(len(info["text"]), 10)
        self.assertTrue(info["text"].endswith("…"))

    def test_custom_function_selector_is_honoured(self):
        sublime_stub.SETTINGS["function_selector"] = "meta.nothing"
        self.assertIsNone(sticky_func.compute(cpp_view(top=5)))


class EnabledTests(OptionsTestCase):
    def test_enabled_by_default(self):
        self.assertTrue(sticky_func._enabled_for(cpp_view(top=0)))

    def test_per_language_switch(self):
        view = cpp_view(top=0, view_settings={"sticky_func_enabled": False})
        self.assertFalse(sticky_func._enabled_for(view))


class DisplayTests(OptionsTestCase):
    def test_annotation_is_a_clickable_link_with_escaped_text(self):
        text = "\n".join([
            "std::vector<int>& f(const T& t)",  # 0
            "{",                                # 1
            "    a();",                         # 2
            "    b();",                         # 3
            "}",                                # 4
        ])
        view = FakeView(text, [(0, 4)], top=2)
        info = sticky_func.compute(view)
        sticky_func._render(view, info)

        shown = view.regions[sticky_func.ANNOTATION_KEY]
        self.assertEqual(shown["regions"], [info["line"]])
        html_text = shown["annotations"][0]
        self.assertIn('href="jump"', html_text)
        self.assertIn("std::vector&lt;int&gt;&amp; f(const T&amp; t)", html_text)
        self.assertNotIn("<int>", html_text)
        self.assertEqual(shown["color"], sticky_func.DEFAULTS["annotation_color"])
        self.assertEqual(view.status, {})

    def test_render_none_clears_everything(self):
        view = cpp_view(top=5)
        sticky_func._render(view, sticky_func.compute(view))
        sticky_func._render(view, None)
        self.assertEqual(view.regions, {})
        self.assertEqual(view.status, {})

    def test_status_display_mode(self):
        sublime_stub.SETTINGS["display"] = ["status"]
        view = cpp_view(top=5)
        sticky_func._render(view, sticky_func.compute(view))
        self.assertEqual(view.status[sticky_func.STATUS_KEY],
                         "3: static bool f(int a, int b)")
        self.assertEqual(view.regions, {})

    def test_display_accepts_a_plain_string(self):
        sublime_stub.SETTINGS["display"] = "status"
        self.assertEqual(sticky_func._modes(), ["status"])


class JumpTests(OptionsTestCase):
    def setUp(self):
        super().setUp()
        lines = ["filler"] * 20 + ["    void big()", "    {"] + ["    x;"] * 30
        self.view = FakeView("\n".join(lines), [(20, 51)], top=30)
        self.header = self.view.text_point(20, 4)

    def test_clicking_scrolls_with_context_and_moves_cursor(self):
        info = sticky_func.compute(self.view)
        sticky_func._render(self.view, info)
        self.view.regions[sticky_func.ANNOTATION_KEY]["on_navigate"]("jump")

        (pos, animate), = self.view.viewport_calls
        self.assertEqual(pos, (0, (20 - 5) * LINE_H))
        self.assertTrue(animate)
        self.assertEqual(self.view.sel().regions, [Region(self.header)])

    def test_context_lines_setting(self):
        sublime_stub.SETTINGS["jump_context_lines"] = 2
        sticky_func._jump_to(self.view, self.header)
        self.assertEqual(self.view.viewport_calls[0][0], (0, 18 * LINE_H))

    def test_does_not_scroll_above_the_top_of_the_file(self):
        sticky_func._jump_to(self.view, self.view.text_point(3, 0))
        self.assertEqual(self.view.viewport_calls[0][0], (0, 0))

    def test_cursor_can_be_left_alone(self):
        sublime_stub.SETTINGS["jump_moves_cursor"] = False
        sticky_func._jump_to(self.view, self.header)
        self.assertEqual(self.view.sel().regions, [Region(0)])
        self.assertEqual(len(self.view.viewport_calls), 1)


if __name__ == "__main__":
    unittest.main()
