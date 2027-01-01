"""Wiring: tray icon, global hotkeys, the worker thread and the card.

The tkinter main thread only owns the card. Everything that touches the field
or the checker runs on one worker thread (UI Automation controls are bound to
the thread that created them), and the worker hands the card a plain snapshot
of what to show.
"""

from __future__ import annotations

import queue
import sys
import threading
import time
import tkinter as tk
import traceback

from englishizer_core import Checker

from . import config
from .card import CardState, SuggestionCard
from .dictionary import UserDictionary
from .field import WindowsField
from .hotkeys import Hotkeys, wait_modifiers_released
from .session import Session
from .tray import TrayIcon

HOTKEY_HELP = (
    "Ctrl+Alt+E check · Ctrl+Alt+A apply · Ctrl+Alt+←/→ prev/next · Ctrl+Alt+X ignore · "
    "Ctrl+Alt+D dictionary · Ctrl+Alt+C collapse · Ctrl+Alt+V clipboard scan · "
    "Ctrl+Alt+P pause · Ctrl+Alt+Q quit"
)


class App:
    def __init__(self, cfg: dict | None = None, field=None, checker=None):
        self.cfg = cfg or config.load_config()
        config.ensure_home()
        self.dictionary = UserDictionary(config.DICTIONARY_PATH)
        self.dictionary.ensure_exists()
        self.field = field or WindowsField(max_chars=int(self.cfg["max_field_chars"]))
        self.checker = checker or Checker(user_dictionary=str(self.dictionary.path))
        self.session = Session(self.checker, self.field, dictionary=self.dictionary,
                               idle_wipe_seconds=int(self.cfg["idle_wipe_seconds"]))
        self.paused = False
        self.collapsed = False
        self.note = ""
        self._hide_at = 0.0
        self._last_rect = None
        self._jobs: queue.Queue = queue.Queue()
        self._ui: queue.Queue = queue.Queue()
        self._worker = threading.Thread(target=self._work_loop, name="englishizer-worker", daemon=True)
        self.root = None
        self.card = None
        self.tray = None
        self.hotkeys = None

    # -------------------------------------------------------------- startup

    def run(self) -> None:
        self.root = tk.Tk()
        self.root.withdraw()
        self.card = SuggestionCard(
            self.root,
            on_apply=self.cmd_apply,
            on_prev=lambda: self.cmd_step(-1),
            on_next=lambda: self.cmd_step(1),
            on_ignore=self.cmd_ignore,
            on_dictionary=self.cmd_dictionary,
            on_collapse=self.cmd_collapse,
        )
        self.tray = TrayIcon(
            on_toggle=self.cmd_toggle,
            on_pause=self.cmd_pause,
            on_quit=self.cmd_quit,
            is_paused=lambda: self.paused,
            tooltip=HOTKEY_HELP[:127],
        )
        self.hotkeys = Hotkeys({
            self.cfg["hotkey_toggle"]: self.cmd_toggle,
            self.cfg["hotkey_scan"]: self.cmd_scan,
            self.cfg["hotkey_apply"]: self.cmd_apply,
            self.cfg["hotkey_next"]: lambda: self.cmd_step(1),
            self.cfg["hotkey_prev"]: lambda: self.cmd_step(-1),
            self.cfg["hotkey_ignore"]: self.cmd_ignore,
            self.cfg["hotkey_dictionary"]: self.cmd_dictionary,
            self.cfg["hotkey_collapse"]: self.cmd_collapse,
            self.cfg["hotkey_pause"]: self.cmd_pause,
            self.cfg["hotkey_quit"]: self.cmd_quit,
        })
        self._worker.start()
        self.tray.start()
        self.hotkeys.start()
        self.root.after(40, self._pump)
        self.root.after(5000, self._idle_tick)
        self.root.mainloop()

    def _submit(self, fn) -> None:
        self._jobs.put(fn)

    def _work_loop(self) -> None:
        while True:
            fn = self._jobs.get()
            try:
                fn()
            except Exception:
                self._log_error()
                self._post_ui(lambda: self.card.hide())

    # ----------------------------------------------------------- UI plumbing

    def _post_ui(self, fn) -> None:
        self._ui.put(fn)

    def _pump(self) -> None:
        while True:
            try:
                fn = self._ui.get_nowait()
            except queue.Empty:
                break
            try:
                fn()
            except Exception:
                self._log_error()
        if self._hide_at and time.time() >= self._hide_at:
            self._hide_at = 0.0
            self.card.hide()
        self.root.after(40, self._pump)

    def _idle_tick(self) -> None:
        self._submit(self._do_idle)
        self.root.after(5000, self._idle_tick)

    def _do_idle(self) -> None:
        if self.session.text and self.session.idle_expired():
            self.session.wipe()
            self.note = ""
            self._post_ui(self.card.hide)

    # ------------------------------------------------------------- rendering

    def _rect_for(self, issue):
        rect_of = getattr(self.field, "rect_of", None)
        if rect_of is not None:
            try:
                rect = rect_of(issue.start, issue.end)
                if rect:
                    return rect
            except Exception:
                pass
        snap = self.session.snap
        return snap.rect if snap is not None else None

    def _state(self) -> CardState:
        issue = self.session.current()
        if issue is None:
            return CardState(visible=False)
        replacement = issue.replacements[0] if issue.replacements else ""
        return CardState(
            visible=True,
            message=issue.message,
            original=self.session.text[issue.start:issue.end],
            replacement=replacement,
            rule=issue.rule_id,
            counter=f"{self.session.index + 1} of {len(self.session.issues)}",
            note=self.note,
            has_fix=bool(issue.replacements),
            buttons=True,
            collapsed=self.collapsed,
            position=self._rect_for(issue),
        )

    def _emit(self) -> None:
        if not self.session.issues:
            self._post_ui(self.card.hide)
            if self.note:
                self._show_info(self.note, hide_after=1.4)
            return
        state = self._state()
        self._post_ui(lambda: self.card.show(state))

    def _show_info(self, text: str, hide_after: float = 2.5) -> None:
        state = CardState(visible=True, message=text, note="", has_fix=False, buttons=False,
                          collapsed=False, position=self._last_rect)
        self._post_ui(lambda: self.card.show(state))
        self._hide_at = time.time() + hide_after

    # -------------------------------------------------------------- commands

    def cmd_toggle(self) -> None:
        if self.paused:
            return
        self._submit(self._do_toggle)

    def _do_toggle(self) -> None:
        self.note = ""
        ok = self.session.refresh()
        if ok:
            self.collapsed = False
            issue = self.session.current()
            self._last_rect = (self._rect_for(issue) if issue else None) or (
                self.session.snap.rect if self.session.snap else None)
            if issue is None:
                self._show_info("No issues found in this field.", hide_after=1.2)
            else:
                self._emit()
            return
        if self.cfg.get("clipboard_scan", True):
            if self.session.refresh_via_clipboard():
                self.collapsed = False
                self.note = "Read with the clipboard scan"
                self._emit()
                return
        self._show_info("No readable text field in focus.\nClick into a field and press Ctrl+Alt+E, "
                        "or use Ctrl+Alt+V to scan via the clipboard.", hide_after=3.0)

    def cmd_scan(self) -> None:
        if self.paused:
            return
        self._submit(self._do_scan)

    def _do_scan(self) -> None:
        self.note = ""
        if self.session.refresh_via_clipboard():
            self.collapsed = False
            self.note = "Read with the clipboard scan"
            self._emit()
        else:
            self._show_info("Nothing could be copied from the focused app.", hide_after=2.0)

    def cmd_apply(self) -> None:
        self._submit(self._do_apply)

    def _do_apply(self) -> None:
        if not self.session.issues:
            return
        if not wait_modifiers_released():
            self.note = "Release the modifier keys, then apply again"
            self._emit()
            return
        outcome = self.session.apply()
        if outcome.status == "applied":
            self.note = f"Fixed → {outcome.replacement}"
        elif outcome.status == "no_issue":
            self._post_ui(self.card.hide)
            return
        else:
            self.note = outcome.message
        self._emit()

    def cmd_step(self, delta: int) -> None:
        self._submit(lambda: self._do_step(delta))

    def _do_step(self, delta: int) -> None:
        if not self.session.issues:
            return
        self.session.step(delta)
        self.note = ""
        self._emit()

    def cmd_ignore(self) -> None:
        self._submit(self._do_ignore)

    def _do_ignore(self) -> None:
        if self.session.ignore_current():
            self.note = "Ignored for this check"
            self._emit()

    def cmd_dictionary(self) -> None:
        self._submit(self._do_dictionary)

    def _do_dictionary(self) -> None:
        word = self.session.add_current_word()
        if word is None:
            self.note = "Only a single word can be added to the dictionary"
        else:
            self.note = f"Added “{word}” — it won't be flagged again"
        self._emit()

    def cmd_collapse(self) -> None:
        self._submit(self._do_collapse)

    def _do_collapse(self) -> None:
        if not self.session.issues:
            return
        self.collapsed = not self.collapsed
        self._emit()

    def cmd_pause(self) -> None:
        self._submit(self._do_pause)

    def _do_pause(self) -> None:
        self.paused = not self.paused
        if self.paused:
            self.session.wipe()
            self._post_ui(self.card.hide)
        else:
            self.note = ""

    def cmd_quit(self) -> None:
        self._submit(self._do_quit)

    def _do_quit(self) -> None:
        self._post_ui(self._shutdown)

    def _shutdown(self) -> None:
        if self.hotkeys is not None:
            self.hotkeys.stop()
        if self.tray is not None:
            self.tray.stop()
        if self.root is not None:
            self.root.destroy()

    # ------------------------------------------------------------- diagnostics

    def _log_error(self) -> None:
        try:
            path = config.HOME_DIR / "last-error.txt"
            config.ensure_home()
            path.write_text(traceback.format_exc(), encoding="utf-8")
        except Exception:
            pass
        if "--debug" in sys.argv:
            traceback.print_exc()


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--help" in argv or "-h" in argv:
        print("Englishizer desktop helper")
        print(HOTKEY_HELP)
        print("Files: ~/Englishizer/{config.json,dictionary.txt}")
        return 0
    app = App()
    app.run()
    return 0
