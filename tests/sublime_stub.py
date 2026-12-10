"""Minimal stand-ins for Sublime's `sublime` and `sublime_plugin` modules, so the
plugin's logic can be unit tested with plain `python -m unittest` outside of
Sublime Text. Importing this module installs the fakes into sys.modules.
"""

import sys
import types

LITERAL = 1
HIDDEN = 4

# Settings returned by sublime.load_settings(); tests mutate this dict.
SETTINGS = {}


class Region:
    def __init__(self, a, b=None):
        self.a = a
        self.b = a if b is None else b

    def __eq__(self, other):
        return (self.a, self.b) == (other.a, other.b)

    def __hash__(self):
        return hash((self.a, self.b))

    def __repr__(self):
        return "Region(%d, %d)" % (self.a, self.b)


class _Settings:
    def __init__(self, data):
        self._data = data

    def get(self, name, default=None):
        return self._data.get(name, default)


def load_settings(_name):
    return _Settings(SETTINGS)


def _noop(*_args, **_kwargs):
    return None


def install():
    sublime = types.ModuleType("sublime")
    sublime.Region = Region
    sublime.LITERAL = LITERAL
    sublime.HIDDEN = HIDDEN
    sublime.load_settings = load_settings
    sublime.status_message = _noop
    sublime.set_timeout_async = _noop
    sublime.active_window = lambda: None
    sublime.windows = lambda: []

    plugin = types.ModuleType("sublime_plugin")
    for name in ("EventListener", "TextCommand", "WindowCommand"):
        setattr(plugin, name, type(name, (), {}))

    sys.modules["sublime"] = sublime
    sys.modules["sublime_plugin"] = plugin


install()
