# Englishizer

A zero-AI writing helper for Windows: it reads the text field you are typing in,
checks it with a local rule engine, and offers each issue in a small floating card
near the caret. Nothing leaves the machine, no model is loaded, and nothing you type
is written to disk.

Two pieces:

| Piece | What it is |
| --- | --- |
| `englishizer_core/` | The checker engine. Stdlib only. `Checker().check(text)` returns `Issue` objects. 76 rules, ~5 ms for a 1080-word document. See [englishizer_core/README.md](englishizer_core/README.md). |
| `englishizer_shell/` | The Windows desktop shell: focused-field access, the suggestion card, global hotkeys, tray icon, apply-and-verify. |

## Run it

Double-click **`launcher.bat`**. It finds a real Python 3 (never the Microsoft Store
stub on PATH), installs the two dependencies once (`pynput`, `uiautomation`), and
starts the helper with `pythonw` so no console window stays open. After that first
run it is fully offline.

- If Python lives somewhere unusual, put the full path to `python.exe` in
  `%USERPROFILE%\Englishizer\python.txt`.
- `launcher.bat --debug` runs it in a console with tracebacks printed.

## Use it

1. Click into any text field (Notepad, a browser textarea, a chat box, Word).
2. Press **Ctrl+Alt+E** — the card shows the first issue in that field.
3. **Apply**, or step through the rest.

| Hotkey | Action |
| --- | --- |
| `Ctrl+Alt+E` | Check the focused field (falls back to the clipboard scan if it can't be read) |
| `Ctrl+Alt+A` | Apply the current suggestion |
| `Ctrl+Alt+←` / `Ctrl+Alt+→` | Previous / next issue |
| `Ctrl+Alt+X` | Ignore the current issue for this check |
| `Ctrl+Alt+D` | Add the current word to your dictionary |
| `Ctrl+Alt+C` | Collapse / expand the card |
| `Ctrl+Alt+V` | Force the clipboard scan (select-all, copy, restore clipboard, check) |
| `Ctrl+Alt+P` | Pause / resume |
| `Ctrl+Alt+Q` | Quit |

Every action is also a button on the card. The card is non-activating: clicking it
never takes focus from the field you are editing.

Files the helper owns, in `%USERPROFILE%\Englishizer\`:

- `dictionary.txt` — words that are never flagged (one per line, `#` comments). Words
  added with **+ Dictionary** are written here immediately.
- `config.json` — optional; copy any key from `englishizer_shell/config.py:DEFAULTS`
  (hotkey strings, `idle_wipe_seconds`, `max_field_chars`, `clipboard_scan`).
- `last-error.txt` — the last traceback, if something went wrong. Never contains
  your text.

## How it works

```
focused field ──read (UI Automation)──► Session ──check──► englishizer_core

   card  ◄── snapshot (message, span, replacement, caret rect) ── worker thread
     │
     └── Apply ──► re-read field ──► re-anchor stale span if text moved
                    ──► select span (TextPattern) and type the replacement
                    ──► read the field back ──► applied / unchanged / diverged
```

- **Read.** `englishizer_shell/field.py` asks UI Automation for the focused control
  (`TextPattern`, else `ValuePattern`), its text, caret offset and caret bounds.
  Password boxes and non-text controls are refused. Nothing is retained: the field
  text is dropped after `idle_wipe_seconds` (default 300) or when paused.
- **Check.** The engine reports absolute character offsets, so a fix is a span
  replacement (`text[:start] + replacement + text[end:]`), not a diff. The `Checker`
  is built once at startup and keeps its per-sentence cache, so a re-check only
  re-runs the sentence that changed.
- **Apply and verify.** Before writing, the field is re-read; if the text moved since
  the check, the stale span is re-anchored by its surrounding context and re-checked
  instead of guessed. After writing, the field is read back: `applied` only when the
  replacement is in place; if the field reads exactly as before the attempt, nothing
  is claimed; anything else is reported as `diverged` and the session re-checks the
  real text. `englishizer_shell/editing.py` holds all of that math, with no UI.
- **Clipboard fallback.** When the accessibility tree can't see the field,
  `Ctrl+Alt+V` selects all, copies, reads the clipboard, restores the user's previous
  clipboard text, and checks what was copied. If the clipboard held something other
  than text (an image, files), it is cleared rather than restored.

## Tests

```
python tests/run_tests.py
```

Covers the engine (rules, fixtures, corpus, API) and the shell's non-UI logic:

- `tests/test_shell_editing.py` — span replacement, minimal changed range, readback
  verification (`applied` / `unchanged` / `diverged`), re-anchoring a stale span,
  UTF-16 unit offsets.
- `tests/test_shell_session.py` — the controller against an in-memory field: apply,
  field refuses the edit, text drifts between check and apply, field garbles the
  edit, ignore, dictionary add, idle wipe, clipboard scan snapshot.
- `tests/test_shell_dictionary.py` — dictionary persistence and word normalisation.
- `tests/test_shell_clipboard.py` — live clipboard save/restore on Windows.
- `tests/test_shell_wiring.py` — config round-trip and hotkey syntax.

## Layout

```
englishizer_core/     the checker engine (stdlib only)
englishizer_shell/
    editing.py        pure span math: apply, verify, re-anchor, unit offsets
    session.py        controller shared by every surface (no UI)
    field.py          Windows UI Automation field adapter + clipboard fallback
    clipboard.py      Win32 clipboard read/write with save-and-restore
    card.py           the tkinter suggestion card
    hotkeys.py        global hotkeys (pynput) and modifier-release guard
    tray.py           notification-area icon (Win32, no extra dependency)
    app.py            wiring + entry point
    config.py         paths and settings
    dictionary.py     the user dictionary file
launcher.bat          finds Python, installs deps once, starts the helper
```
