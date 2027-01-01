"""The floating suggestion card (tkinter, stdlib only).

A small always-on-top window near the caret showing the current issue: its
message, the replacement, and clickable actions that mirror the hotkeys. On
Windows the window is flagged non-activating (WS_EX_NOACTIVATE) so clicking a
button never takes focus away from the field being edited.
"""

from __future__ import annotations

import ctypes
import tkinter as tk
from dataclasses import dataclass

BG = "#1b1f27"
BORDER = "#3a4150"
FG = "#e6e9ef"
MUTED = "#98a2b3"
CHIP = "#2a303b"
CHIP_HOVER = "#363e4c"
ACCENT = "#4f8cff"
ACCENT_HOVER = "#6a9dff"
GOOD = "#4ade80"
BAD = "#f87171"

IS_WINDOWS = hasattr(ctypes, "windll") and hasattr(ctypes.windll, "user32")


@dataclass
class CardState:
    visible: bool = False
    message: str = ""
    original: str = ""
    replacement: str = ""
    rule: str = ""
    counter: str = ""
    note: str = ""
    has_fix: bool = True
    buttons: bool = True
    collapsed: bool = False
    position: tuple[int, int] | None = None      # caret rect (x, y, w, h)


def _non_activating(win: tk.Toplevel) -> None:
    if not IS_WINDOWS:
        return
    try:
        win.update_idletasks()
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
        ex = user32.GetWindowLongW(hwnd, -20)
        user32.SetWindowLongW(hwnd, -20, ex | 0x08000000 | 0x00000080)   # NOACTIVATE | TOOLWINDOW
    except Exception:
        pass


def _clamp(text: str, limit: int = 80) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


class SuggestionCard:
    def __init__(self, root: tk.Tk, on_apply, on_prev, on_next, on_ignore,
                 on_dictionary, on_collapse):
        self.root = root
        self.on_apply = on_apply
        self.on_prev = on_prev
        self.on_next = on_next
        self.on_ignore = on_ignore
        self.on_dictionary = on_dictionary
        self.on_collapse = on_collapse
        self.visible = False
        self.collapsed = False
        self._drag = None
        self._dragged = False

        self.win = tk.Toplevel(root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        try:
            self.win.attributes("-alpha", 0.97)
        except tk.TclError:
            pass

        self.outer = tk.Frame(self.win, bg=BORDER, padx=1, pady=1)
        self.outer.pack(fill="both", expand=True)
        self.frame = tk.Frame(self.outer, bg=BG, padx=12, pady=9)
        self.frame.pack(fill="both", expand=True)

        self.top = tk.Frame(self.frame, bg=BG)
        self.top.pack(fill="x")
        self.title = tk.Label(self.top, text="Englishizer", bg=BG, fg=MUTED,
                              font=("Segoe UI", 9, "bold"))
        self.title.pack(side="left")
        self.counter = tk.Label(self.top, text="", bg=BG, fg=MUTED, font=("Segoe UI", 9))
        self.counter.pack(side="left", padx=(8, 0))
        self.collapse = self._chip(self.top, "–", self.on_collapse, width=2)
        self.collapse.pack(side="right")

        self.message = tk.Label(self.frame, text="", bg=BG, fg=FG, anchor="w", justify="left",
                                wraplength=370, font=("Segoe UI", 10))
        self.message.pack(fill="x", pady=(7, 0))

        self.change = tk.Frame(self.frame, bg=BG)
        self.change.pack(fill="x", pady=(6, 0))
        self.original = tk.Label(self.change, text="", bg=BG, fg=BAD, anchor="w",
                                 font=("Segoe UI", 10, "overstrike"))
        self.original.pack(side="left")
        self.arrow = tk.Label(self.change, text="→", bg=BG, fg=MUTED, font=("Segoe UI", 10))
        self.arrow.pack(side="left", padx=6)
        self.replacement = tk.Label(self.change, text="", bg=BG, fg=GOOD, anchor="w",
                                    font=("Segoe UI", 10, "bold"))
        self.replacement.pack(side="left")

        self.buttons = tk.Frame(self.frame, bg=BG)
        self.buttons.pack(fill="x", pady=(9, 0))
        self.apply_btn = self._chip(self.buttons, "Apply", self.on_apply, primary=True)
        self.apply_btn.pack(side="left")
        self.prev_btn = self._chip(self.buttons, "◀", self.on_prev, width=2)
        self.prev_btn.pack(side="left", padx=(8, 0))
        self.next_btn = self._chip(self.buttons, "▶", self.on_next, width=2)
        self.next_btn.pack(side="left", padx=(4, 0))
        self.ignore_btn = self._chip(self.buttons, "Ignore", self.on_ignore)
        self.ignore_btn.pack(side="right")
        self.dict_btn = self._chip(self.buttons, "+ Dictionary", self.on_dictionary)
        self.dict_btn.pack(side="right", padx=(0, 6))

        self.note = tk.Label(self.frame, text="", bg=BG, fg=MUTED, anchor="w", justify="left",
                             wraplength=370, font=("Segoe UI", 8))
        self.note.pack(fill="x", pady=(6, 0))
        self.note.pack_forget()

        self.win.bind("<ButtonPress-1>", self._start_drag)
        self.win.bind("<B1-Motion>", self._drag_move)
        self.win.bind("<Escape>", lambda e: self.on_collapse())
        for widget in (self.frame, self.top, self.title, self.counter, self.message):
            widget.bind("<ButtonPress-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._drag_move)

        # map once off-screen so the window can be flagged non-activating before it shows
        self.win.geometry("+-4000+-4000")
        self.win.deiconify()
        self.win.update()
        _non_activating(self.win)
        self.win.withdraw()

    # --------------------------------------------------------------- widgets

    def _chip(self, parent, text, command, primary=False, width=0):
        bg, hover, fg = (ACCENT, ACCENT_HOVER, "#ffffff") if primary else (CHIP, CHIP_HOVER, FG)
        label = tk.Label(parent, text=text, bg=bg, fg=fg, font=("Segoe UI", 9, "bold" if primary else "normal"),
                         padx=9, pady=3, cursor="hand2")
        if width:
            label.configure(width=width)
        label.bind("<Button-1>", lambda e: self.root.after_idle(command))
        label.bind("<Enter>", lambda e: label.configure(bg=hover))
        label.bind("<Leave>", lambda e: label.configure(bg=bg))
        return label

    # ------------------------------------------------------------ drag/place

    def _start_drag(self, event):
        self._drag = (event.x_root - self.win.winfo_x(), event.y_root - self.win.winfo_y())

    def _drag_move(self, event):
        if self._drag:
            x = event.x_root - self._drag[0]
            y = event.y_root - self._drag[1]
            self.win.geometry(f"+{x}+{y}")
            self._dragged = True

    def _place(self, rect):
        self.win.update_idletasks()
        w = self.win.winfo_reqwidth()
        h = self.win.winfo_reqheight()
        sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        if rect:
            x, y, rw, rh = rect
            x = x
            y = y + rh + 10
            if y + h > sh - 8:
                y = max(8, y - rh - h - 20)
        else:
            x, y = (sw - w) // 2, (sh - h) // 2
        x = max(8, min(x, sw - w - 8))
        y = max(8, min(y, sh - h - 8))
        self.win.geometry(f"+{x}+{y}")

    # ---------------------------------------------------------------- render

    def show(self, state: CardState) -> None:
        self.collapsed = state.collapsed
        self.counter.configure(text=f"· {state.counter}" if state.counter else "")
        for widget in (self.change, self.buttons, self.note,
                       self.apply_btn, self.prev_btn, self.next_btn, self.ignore_btn, self.dict_btn):
            widget.pack_forget()

        if state.collapsed:
            self.collapse.configure(text="+")
            self.message.configure(text=_clamp(state.message, 48) or "No issues")
        else:
            self.collapse.configure(text="–")
            self.message.configure(text=state.message or "No issues")
            if state.has_fix:
                self.original.configure(text=_clamp(state.original, 30))
                self.replacement.configure(text=_clamp(state.replacement, 30))
                self.change.pack(fill="x", pady=(6, 0))
            if state.buttons:
                self.buttons.pack(fill="x", pady=(9, 0))
            if state.has_fix:
                self.apply_btn.pack(side="left")
            self.prev_btn.pack(side="left", padx=(8 if state.has_fix else 0, 0))
            self.next_btn.pack(side="left", padx=(4, 0))
            if state.has_fix:
                self.dict_btn.pack(side="right")
            self.ignore_btn.pack(side="right", padx=(0, 6 if state.has_fix else 0))
            if state.note:
                self.note.configure(text=_clamp(state.note, 110))
                self.note.pack(fill="x", pady=(6, 0))

        if not self.visible:
            self.win.deiconify()
            self.win.attributes("-topmost", True)
            self.visible = True
        if not self._dragged:
            self._place(state.position)
        self.win.update_idletasks()

    def hide(self) -> None:
        if self.visible:
            self.win.withdraw()
            self.visible = False
            self._drag = None
            self._dragged = False
