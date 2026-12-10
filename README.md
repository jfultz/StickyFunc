# StickyFunc

[![Tests](https://github.com/jfultz/StickyFunc/actions/workflows/tests.yml/badge.svg)](https://github.com/jfultz/StickyFunc/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Sublime Text 4](https://img.shields.io/badge/Sublime%20Text-4-orange)

A Sublime Text 4 plugin that shows which function you are inside of when its
header has scrolled off the top of the view, similar to VS Code's *sticky
scroll*.

When (and only when) you are scrolled into the body of a function whose header
is no longer visible, a clickable annotation appears on the first fully visible
line showing the first line of the function declaration and the line number:

```
 335  static int myfunc(int x, double y)
```

Click it to jump back to the function, leaving a few lines of context above it.

## Features

- Finds the enclosing function from Sublime's own syntax scopes
  (`meta.function`). No language server is required, and it does not depend on
  indentation or brace style.
- Shows the function's starting line number along with its header. Multi-line
  signatures are collapsed to one line and comments in the signature are
  dropped.
- Clicking the annotation scrolls to the function (default: 5 lines of context
  above it) and moves the cursor there.
- Does nothing for syntaxes that do not mark functions with `meta.function`, and
  can be switched off per language.
- Optional status-bar display instead of, or in addition to, the annotation.

It was written with C and C++ in mind. Other languages whose syntax definitions
use `meta.function` (Python, JavaScript, Java, Rust, Go, and so on) should work
too, but have had far less testing. See [Limitations](#limitations).

## Installation

Not yet on Package Control. Install manually by cloning into your `Packages`
folder (Preferences > Browse Packages...), using the folder name `StickyFunc`:

```
cd <Sublime Packages folder>
git clone https://github.com/jfultz/StickyFunc.git StickyFunc
```

Sublime loads it immediately; no restart is needed. The folder name matters:
the Package Settings menu entry refers to `Packages/StickyFunc`.

The package includes a `.python-version` file so that it runs on Sublime's
Python 3.8 plugin host.

## Usage

There is nothing to invoke. Open a source file and scroll into the middle of a
function.

Command palette:

- **StickyFunc: Debug**: prints what the plugin sees at the top of the view (the
  scope, the function it found, the header text) to the console
  (View > Show Console). Useful when it does not show up for a language.

## Settings

Preferences > Package Settings > StickyFunc > Settings. The defaults, with
comments, are in [`StickyFunc.sublime-settings`](StickyFunc.sublime-settings).

| Setting | Default | Meaning |
|---|---|---|
| `display` | `["annotation"]` | `"annotation"`, `"status"`, or both |
| `annotation_color` | `"#fabd2f"` | Color of the annotation box |
| `jump_context_lines` | `5` | Lines of context above the function after clicking |
| `jump_moves_cursor` | `true` | Whether clicking also moves the cursor |
| `syntax_selector` | `"source"` | Views whose scope at point 0 matches are considered |
| `function_selector` | `"meta.function"` | Selector covering a whole function |
| `poll_ms` | `80` | Scroll polling interval in milliseconds |
| `max_length` | `200` | Truncate the displayed header to this many characters |
| `always_show` | `false` | Show even when the header is still visible |

### Disabling it for a language

Open a file in that language, choose Preferences > Settings - Syntax Specific,
and add:

```json
{ "sticky_func_enabled": false }
```

Alternatively, restrict it to certain languages with `syntax_selector`, for
example `"source.c++ | source.c"`.

## How it works

Sublime Text has no scroll event, so the plugin polls the active view every
`poll_ms` milliseconds and only does work when the scroll position or the text
has changed. When it does, it:

1. finds the first fully visible line,
2. checks whether that line is inside a `meta.function` scope and, if so, finds
   the extent of that scope,
3. if the function started above the visible area, shows its header as an
   annotation on that line.

## Limitations

These come from what Sublime's plugin API allows, not from the plugin's logic:

- **It is not pinned to the top of the window like VS Code's.** It is drawn on
  the first fully visible line and follows the scroll position after a short
  delay (the polling interval), so it trails the mouse wheel slightly. Sublime
  has no API to draw an overlay at a fixed position or to hook scrolling.
  Phantoms (used by other plugins) can show a bar between lines, but they are
  part of the text layout, scroll with the text, and tend to jitter, so this
  plugin does not use them.
- **No gutter line number.** The number is part of the annotation text.
- **Brace-less languages.** For languages without `{` (such as Python) only the
  first line of the header is shown, so a signature wrapped over several lines is
  cut off.
- **Unusual signatures.** Braces inside a signature (for example JavaScript
  destructuring parameters) can confuse the detection of where the header ends.
- **Syntaxes that only mark the signature as `meta.function`**, not the body,
  will never show an annotation.

## Development

The unit tests run outside Sublime Text, against a small fake `View` that
implements just the parts of Sublime's API the plugin uses:

```
python -m unittest discover -s tests -v
```

The same tests run on GitHub Actions for every push and pull request (Python 3.8,
the version Sublime Text 4 uses, on Windows; Python 3.12 on Linux and macOS).

They cover choosing the first fully visible line, deciding whether the header is
off screen, header extraction and cleanup, the annotation HTML, per-language
disabling and click-to-jump. They cannot tell you whether a given language's
Sublime syntax definition marks functions with `meta.function`; for that, use
**StickyFunc: Debug** in a real editor.

## License

[MIT](LICENSE)

---

*This package was written with the assistance of a large language model.*
