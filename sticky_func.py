"""
StickyFunc
==========

When the header of the function you are inside of has scrolled off the top of
the view, shows it as a clickable annotation on the first fully visible line:

    335: static bool determineVisibleCells(NWindow theWindow)

Clicking it scrolls back to the function (a few lines of context above it).

Functions are found with Sublime's own syntax scopes (meta.function), so no
language server is needed and indentation / brace style does not matter. It
works for any syntax whose definition marks functions with meta.function
(C, C++, Objective-C, Python, JavaScript, Java, Rust, Go, ...) and quietly does
nothing for syntaxes that don't.

Turn it off for one language by putting this in that language's settings
(Preferences > Settings - Syntax Specific), e.g. Python.sublime-settings:

    { "sticky_func_enabled": false }

Global options, in Packages/User/StickyFunc.sublime-settings:

    {
        // ["annotation"], ["status"], or both
        "display": ["annotation"],
        "annotation_color": "#fabd2f",
        // Lines of context shown above the function after clicking.
        "jump_context_lines": 5,
        // Does clicking also move the cursor to the function?
        "jump_moves_cursor": true,
        // Views whose scope at point 0 matches this are considered.
        "syntax_selector": "source",
        // Selector covering a whole function (declaration + body).
        "function_selector": "meta.function",
        // Scroll polling interval (Sublime has no scroll event).
        "poll_ms": 80,
        // Truncate the header text to this many characters.
        "max_length": 200,
        // Show even when the header is still visible.
        "always_show": false
    }

Debugging: command palette -> "StickyFunc: Debug" prints what the
plugin sees to the console (View > Show Console).
"""

import html
import re
import traceback

import sublime
import sublime_plugin

STATUS_KEY = "0_sticky_func"
ANNOTATION_KEY = "sticky_func_annotation"
SETTINGS_FILE = "StickyFunc.sublime-settings"

DEFAULTS = {
    "display": ["annotation"],
    "annotation_color": "#fabd2f",
    "jump_context_lines": 5,
    "jump_moves_cursor": True,
    "syntax_selector": "source",
    "function_selector": "meta.function",
    "poll_ms": 80,
    "max_length": 200,
    "always_show": False,
}

ANNOTATION_HTML = (
    '<a href="jump" style="text-decoration: none;">'
    "<b>{num}</b>&nbsp;&nbsp;{text}</a>"
)

_generation = 0          # bumped on unload so stale poll loops stop
_state = {}              # view id -> last render key
_reported_error = False


def _opt(name):
    return sublime.load_settings(SETTINGS_FILE).get(name, DEFAULTS[name])


def _modes():
    value = _opt("display")
    if isinstance(value, str):
        value = [value]
    return list(value)


def _enabled_for(view):
    """Per-view switch, settable in syntax-specific settings."""
    if not view.settings().get("sticky_func_enabled", True):
        return False
    return view.match_selector(0, _opt("syntax_selector"))


# --------------------------------------------------------------------------
# Detection
# --------------------------------------------------------------------------

def _first_full_line(view):
    """Region of the first fully visible line (skips a partially scrolled one)."""
    _, y = view.viewport_position()
    line = view.line(view.layout_to_text((0, y)))
    if view.text_to_layout(line.a)[1] < y - 0.5:
        nxt = line.b + 1
        if nxt > view.size():
            return None
        line = view.line(nxt)
    return line


def _scope_point(view, line):
    text = view.substr(line)
    indent = len(text) - len(text.lstrip())
    return min(line.a + indent, line.b)


def _clean(text):
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    text = re.sub(r"//[^\n]*", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _header_end(view, region):
    """Offset where the header ends: the '{' that opens the function body."""
    pos = region.a
    first_any = None
    while True:
        found = view.find("{", pos, sublime.LITERAL)
        if found.a == -1 or found.a >= region.b:
            break
        if first_any is None:
            first_any = found.a
        # Skip braces of constructor initializers like  : a{1}, b{2}
        if view.match_selector(found.a, "punctuation.section.block.begin"):
            return found.a
        pos = found.b
    if first_any is not None:
        return first_any
    return view.line(region.a).b  # brace-less languages: first line


def compute(view):
    """Return a dict describing what to show, or None."""
    line = _first_full_line(view)
    if line is None:
        return None
    pt = _scope_point(view, line)
    selector = _opt("function_selector")
    if not view.match_selector(pt, selector):
        return None
    whole = view.expand_to_scope(pt, selector)
    if whole is None:
        return None

    row = view.rowcol(line.a)[0]
    start_row = view.rowcol(whole.a)[0]
    if start_row >= row and not _opt("always_show"):
        return None  # header is still on screen

    end = max(whole.a, _header_end(view, whole))
    text = _clean(view.substr(sublime.Region(whole.a, end)))
    limit = int(_opt("max_length"))
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    return {"num": start_row + 1, "text": text, "line": line, "whole": whole}


# --------------------------------------------------------------------------
# Display
# --------------------------------------------------------------------------

def _show_status(view, info):
    if info:
        view.set_status(STATUS_KEY, "{}: {}".format(info["num"], info["text"]))
    else:
        view.erase_status(STATUS_KEY)


def _show_annotation(view, info):
    if not info:
        view.erase_regions(ANNOTATION_KEY)
        return
    content = ANNOTATION_HTML.format(
        num=info["num"], text=html.escape(info["text"], quote=False))
    target = info["whole"].a
    view.add_regions(
        ANNOTATION_KEY,
        [info["line"]],
        scope="",
        flags=sublime.HIDDEN,
        annotations=[content],
        annotation_color=_opt("annotation_color"),
        on_navigate=lambda href, v=view, t=target: _jump_to(v, t),
    )


def _jump_to(view, point):
    """Scroll so the function header sits a few lines below the top."""
    row = view.rowcol(point)[0]
    context = int(_opt("jump_context_lines"))
    top_row = max(0, row - context)
    top_pt = view.text_to_layout(view.text_point(top_row, 0))
    if _opt("jump_moves_cursor"):
        header_line = view.line(point)
        text = view.substr(header_line)
        indent = len(text) - len(text.lstrip())
        cursor = min(header_line.a + indent, header_line.b)
        sel = view.sel()
        sel.clear()
        sel.add(sublime.Region(cursor, cursor))
    view.set_viewport_position((0, top_pt[1]), True)


def _render(view, info):
    modes = _modes()
    _show_status(view, info if "status" in modes else None)
    _show_annotation(view, info if "annotation" in modes else None)


# --------------------------------------------------------------------------
# Polling loop (Sublime has no scroll event)
# --------------------------------------------------------------------------

def _update():
    window = sublime.active_window()
    view = window.active_view() if window else None
    if view is None or view.settings().get("is_widget"):
        return

    key = (view.viewport_position()[1], view.change_count(),
           _enabled_for(view), tuple(_modes()))
    if _state.get(view.id()) == key:
        return
    _state[view.id()] = key

    _render(view, compute(view) if key[2] else None)


def _tick(generation):
    global _reported_error
    if generation != _generation:
        return
    try:
        _update()
    except Exception:
        if not _reported_error:
            _reported_error = True
            print("StickyFunc error:")
            traceback.print_exc()
    sublime.set_timeout_async(lambda: _tick(generation), int(_opt("poll_ms")))


def plugin_loaded():
    global _generation
    _generation += 1
    sublime.set_timeout_async(lambda g=_generation: _tick(g), 0)


def plugin_unloaded():
    global _generation
    _generation += 1
    for window in sublime.windows():
        for view in window.views():
            _render(view, None)


class StickyFuncListener(sublime_plugin.EventListener):
    def on_pre_close(self, view):
        _state.pop(view.id(), None)


# --------------------------------------------------------------------------
# Debug command
# --------------------------------------------------------------------------

class StickyFuncDebugCommand(sublime_plugin.TextCommand):
    def run(self, edit):
        view = self.view
        print("---- StickyFunc debug ----")
        print("enabled for this view:", _enabled_for(view),
              "(sticky_func_enabled=%r)" %
              view.settings().get("sticky_func_enabled", True))
        line = _first_full_line(view)
        if line is None:
            print("no first full line")
            return
        pt = _scope_point(view, line)
        print("first full line:", view.rowcol(line.a)[0] + 1,
              "viewport y:", view.viewport_position()[1])
        print("scope:", view.scope_name(pt).strip())
        info = compute(view)
        if info:
            whole = info["whole"]
            print("function rows:", view.rowcol(whole.a)[0] + 1, "-",
                  view.rowcol(whole.b)[0] + 1)
            print("header:", repr(info["text"]))
        else:
            print("nothing to show (not in a function, or header visible; "
                  "selector %r)" % _opt("function_selector"))
        sublime.status_message("StickyFunc: see console")
