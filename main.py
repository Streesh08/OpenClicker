import ctypes
import json
import os
import random
import threading
import time
import tkinter as tk
from ctypes import wintypes

APP_NAME = "OpenClicker"

BG = "#050505"
PANEL = "#0d0d0d"
BORDER = "#2b2b2b"
TEXT = "#e8e8e8"
MUTED = "#7a7a7a"
SEL = "#e8e8e8"
ON = "#3ddc84"
WAIT = "#f5b942"
TROUGH = "#1c1c1c"

FONT = ("Consolas", 10)
FONT_S = ("Consolas", 9)
FONT_B = ("Consolas", 15, "bold")
FONT_T = ("Consolas", 18, "bold")

DOWN = {"left": 0x0002, "right": 0x0008}
UP = {"left": 0x0004, "right": 0x0010}

DEFAULTS = {
    "min_cps": 8.0,
    "max_cps": 12.0,
    "button": "left",
    "mode": "toggle",
    "hotkey": 0x75,
    "only_minecraft": True,
    "pause_in_menus": True,
}

user32 = ctypes.windll.user32
dwmapi = ctypes.windll.dwmapi
winmm = ctypes.windll.winmm

user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetParent.restype = wintypes.HWND
user32.GetParent.argtypes = [wintypes.HWND]
user32.mouse_event.argtypes = [
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_size_t,
]
dwmapi.DwmSetWindowAttribute.argtypes = [
    wintypes.HWND,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class CURSORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hCursor", wintypes.HANDLE),
        ("ptScreenPos", POINT),
    ]


def build_key_names():
    names = {0x04: "MOUSE3", 0x05: "MOUSE4", 0x06: "MOUSE5"}
    for i in range(1, 25):
        names[0x6F + i] = "F%d" % i
    for c in range(ord("A"), ord("Z") + 1):
        names[c] = chr(c)
    for d in range(10):
        names[0x30 + d] = str(d)
    names.update(
        {
            0x08: "RETROCESO",
            0x09: "TAB",
            0x0D: "ENTER",
            0x10: "SHIFT",
            0x11: "CTRL",
            0x12: "ALT",
            0x14: "BLOQ MAYUS",
            0x20: "ESPACIO",
            0x21: "RE PAG",
            0x22: "AV PAG",
            0x23: "FIN",
            0x24: "INICIO",
            0x2D: "INSERT",
            0x2E: "SUPR",
        }
    )
    return names


KEY_NAMES = build_key_names()


def key_name(vk):
    return KEY_NAMES.get(vk, "VK_%d" % vk)


def key_down(vk):
    return (user32.GetAsyncKeyState(vk) & 0x8000) != 0


def foreground_title():
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def cursor_visible():
    ci = CURSORINFO()
    ci.cbSize = ctypes.sizeof(ci)
    if not user32.GetCursorInfo(ctypes.byref(ci)):
        return False
    return bool(ci.flags & 1)


def config_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    folder = os.path.join(base, APP_NAME)
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "config.json")


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def load_config():
    cfg = dict(DEFAULTS)
    try:
        with open(config_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        for key, default in DEFAULTS.items():
            if key in data and type(data[key]) is type(default):
                cfg[key] = data[key]
    except (OSError, ValueError, TypeError):
        pass
    cfg["min_cps"] = clamp(cfg["min_cps"], 1.0, 40.0)
    cfg["max_cps"] = clamp(cfg["max_cps"], cfg["min_cps"], 40.0)
    if cfg["button"] not in DOWN:
        cfg["button"] = DEFAULTS["button"]
    if cfg["mode"] not in ("toggle", "hold"):
        cfg["mode"] = DEFAULTS["mode"]
    if not 1 <= cfg["hotkey"] <= 254:
        cfg["hotkey"] = DEFAULTS["hotkey"]
    return cfg


def save_config(cfg):
    try:
        with open(config_path(), "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    except OSError:
        pass


class Engine(threading.Thread):
    def __init__(self, cfg):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.running = True
        self.toggled = False
        self.capturing = False
        self.state = "off"
        self.clicks = 0
        self.block_cache = False
        self.block_time = 0.0

    def is_blocked(self):
        now = time.perf_counter()
        if now - self.block_time < 0.05:
            return self.block_cache
        self.block_time = now
        c = self.cfg
        blocked = False
        if c["only_minecraft"] and "minecraft" not in foreground_title().lower():
            blocked = True
        elif c["pause_in_menus"] and cursor_visible():
            blocked = True
        self.block_cache = blocked
        return blocked

    def click(self):
        b = self.cfg["button"]
        user32.mouse_event(DOWN[b], 0, 0, 0, 0)
        time.sleep(random.uniform(0.006, 0.022))
        user32.mouse_event(UP[b], 0, 0, 0, 0)
        self.clicks += 1

    def interval(self):
        lo = self.cfg["min_cps"]
        hi = max(lo, self.cfg["max_cps"])
        return 1.0 / random.uniform(lo, hi)

    def run(self):
        was_down = False
        next_t = 0.0
        while self.running:
            c = self.cfg
            down = (not self.capturing) and key_down(c["hotkey"])
            if c["mode"] == "toggle":
                if down and not was_down:
                    self.toggled = not self.toggled
                want = self.toggled
            else:
                want = down
            was_down = down
            if not want:
                self.state = "off"
            elif self.is_blocked():
                self.state = "blocked"
            else:
                self.state = "on"
                now = time.perf_counter()
                if now >= next_t:
                    self.click()
                    next_t = now + self.interval()
            time.sleep(0.001)


class Segmented(tk.Frame):
    def __init__(self, parent, options, value, command):
        super().__init__(parent, bg=BORDER)
        self.command = command
        self.value = value
        self.buttons = {}
        last = len(options) - 1
        for i, (label, val) in enumerate(options):
            b = tk.Button(
                self,
                text=label,
                relief="flat",
                bd=0,
                highlightthickness=0,
                font=FONT,
                padx=14,
                pady=6,
                cursor="hand2",
                takefocus=0,
                command=lambda v=val: self.choose(v),
            )
            b.grid(row=0, column=i, padx=(1, 1 if i == last else 0), pady=1, sticky="nsew")
            self.columnconfigure(i, weight=1)
            self.buttons[val] = b
        self.paint()

    def choose(self, val):
        self.value = val
        self.paint()
        self.command(val)

    def paint(self):
        for val, b in self.buttons.items():
            if val == self.value:
                b.config(bg=SEL, fg="#000000", activebackground=SEL, activeforeground="#000000")
            else:
                b.config(bg=PANEL, fg=TEXT, activebackground=TROUGH, activeforeground=TEXT)


def apply_window_style(root):
    root.update_idletasks()
    hwnd = user32.GetParent(root.winfo_id())
    flag = ctypes.c_int(1)
    for attr in (19, 20):
        dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(flag), 4)
    corner = ctypes.c_int(1)
    dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner), 4)
    root.withdraw()
    root.deiconify()


class App:
    def __init__(self):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (OSError, AttributeError):
            pass
        winmm.timeBeginPeriod(1)
        self.cfg = load_config()
        self.engine = Engine(self.cfg)
        self.guard = True
        self.root = tk.Tk()
        self.root.title(APP_NAME)
        self.root.configure(bg=BG)
        self.root.resizable(False, False)
        self.build()
        self.guard = False
        apply_window_style(self.root)
        self.engine.start()
        self.refresh()
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def section(self, title):
        frame = tk.Frame(self.body, bg=PANEL, highlightbackground=BORDER, highlightcolor=BORDER, highlightthickness=1)
        frame.pack(fill="x", pady=(0, 8))
        if title:
            tk.Label(frame, text=title, bg=PANEL, fg=MUTED, font=FONT_S, anchor="w").pack(
                fill="x", padx=12, pady=(10, 6)
            )
        return frame

    def labeled(self, frame, title, widget_factory):
        tk.Label(frame, text=title, bg=PANEL, fg=MUTED, font=FONT_S, anchor="w").pack(
            fill="x", padx=12, pady=(10, 6)
        )
        widget = widget_factory(frame)
        widget.pack(anchor="w", padx=12, pady=(0, 10))
        return widget

    def make_scale(self, parent, row, label, value, command):
        tk.Label(parent, text=label, bg=PANEL, fg=MUTED, font=FONT).grid(row=row, column=0, sticky="sw", pady=(0, 6))
        scale = tk.Scale(
            parent,
            from_=1,
            to=40,
            resolution=0.5,
            orient="horizontal",
            length=300,
            showvalue=True,
            bd=0,
            highlightthickness=0,
            sliderrelief="flat",
            sliderlength=16,
            width=12,
            troughcolor=TROUGH,
            bg=PANEL,
            fg=TEXT,
            activebackground=SEL,
            font=FONT,
            takefocus=0,
            command=command,
        )
        scale.set(value)
        scale.grid(row=row, column=1, padx=(12, 0))
        return scale

    def build(self):
        self.body = tk.Frame(self.root, bg=BG)
        self.body.pack(padx=14, pady=14)

        tk.Label(self.body, text="OPENCLICKER", bg=BG, fg=TEXT, font=FONT_T, anchor="w").pack(fill="x")
        tk.Label(self.body, text="AUTOCLICKER PARA MINECRAFT", bg=BG, fg=MUTED, font=FONT_S, anchor="w").pack(
            fill="x", pady=(0, 12)
        )

        status = self.section(None)
        self.status = tk.Label(status, text="INACTIVO", bg=PANEL, fg=TEXT, font=FONT_B, anchor="w")
        self.status.pack(fill="x", padx=12, pady=(12, 2))
        self.info = tk.Label(status, text="", bg=PANEL, fg=MUTED, font=FONT_S, anchor="w")
        self.info.pack(fill="x", padx=12, pady=(0, 12))

        cps = self.section("CLICS POR SEGUNDO")
        grid = tk.Frame(cps, bg=PANEL)
        grid.pack(fill="x", padx=12, pady=(0, 10))
        self.min_scale = self.make_scale(grid, 0, "MIN", self.cfg["min_cps"], self.on_min)
        self.max_scale = self.make_scale(grid, 1, "MAX", self.cfg["max_cps"], self.on_max)

        controls = self.section(None)
        self.labeled(
            controls,
            "BOTON DEL MOUSE",
            lambda p: Segmented(
                p,
                [("IZQUIERDO", "left"), ("DERECHO", "right")],
                self.cfg["button"],
                lambda v: self.set_value("button", v),
            ),
        )
        self.labeled(
            controls,
            "MODO",
            lambda p: Segmented(
                p,
                [("ALTERNAR", "toggle"), ("MANTENER", "hold")],
                self.cfg["mode"],
                self.set_mode,
            ),
        )

        def hotkey_button(p):
            self.hotkey_btn = tk.Button(
                p,
                text=key_name(self.cfg["hotkey"]),
                relief="flat",
                bd=0,
                bg=PANEL,
                fg=TEXT,
                activebackground=TROUGH,
                activeforeground=TEXT,
                highlightbackground=BORDER,
                highlightcolor=BORDER,
                highlightthickness=1,
                font=FONT,
                width=24,
                pady=6,
                cursor="hand2",
                takefocus=0,
                command=self.start_capture,
            )
            return self.hotkey_btn

        self.labeled(controls, "TECLA DE ACTIVACION (CLIC PARA CAMBIAR)", hotkey_button)

        options = self.section(None)
        self.labeled(
            options,
            "SOLO CON MINECRAFT ENFOCADO",
            lambda p: Segmented(
                p,
                [("SI", True), ("NO", False)],
                self.cfg["only_minecraft"],
                lambda v: self.set_value("only_minecraft", v),
            ),
        )
        self.labeled(
            options,
            "PAUSAR EN MENUS E INVENTARIO",
            lambda p: Segmented(
                p,
                [("SI", True), ("NO", False)],
                self.cfg["pause_in_menus"],
                lambda v: self.set_value("pause_in_menus", v),
            ),
        )

    def on_min(self, v):
        if self.guard:
            return
        v = float(v)
        self.cfg["min_cps"] = v
        if v > self.cfg["max_cps"]:
            self.cfg["max_cps"] = v
            self.guard = True
            self.max_scale.set(v)
            self.guard = False
        save_config(self.cfg)

    def on_max(self, v):
        if self.guard:
            return
        v = float(v)
        self.cfg["max_cps"] = v
        if v < self.cfg["min_cps"]:
            self.cfg["min_cps"] = v
            self.guard = True
            self.min_scale.set(v)
            self.guard = False
        save_config(self.cfg)

    def set_value(self, key, value):
        self.cfg[key] = value
        save_config(self.cfg)

    def set_mode(self, value):
        self.engine.toggled = False
        self.set_value("mode", value)

    def start_capture(self):
        if self.engine.capturing:
            return
        self.engine.capturing = True
        self.hotkey_btn.config(text="PRESIONA UNA TECLA...")
        self.root.after(200, self.poll_capture)

    def finish_capture(self, vk):
        if vk is not None:
            self.cfg["hotkey"] = vk
            save_config(self.cfg)
        self.hotkey_btn.config(text=key_name(self.cfg["hotkey"]))
        self.engine.capturing = False

    def poll_capture(self):
        if key_down(0x1B):
            self.finish_capture(None)
            return
        for vk in range(3, 255):
            if vk != 0x1B and key_down(vk):
                self.finish_capture(vk)
                return
        self.root.after(20, self.poll_capture)

    def refresh(self):
        state = self.engine.state
        if state == "on":
            self.status.config(text="ACTIVO", fg=ON)
        elif state == "blocked":
            self.status.config(text="EN ESPERA", fg=WAIT)
        else:
            self.status.config(text="INACTIVO", fg=TEXT)
        self.info.config(text="TECLA: %s    CLICS: %d" % (key_name(self.cfg["hotkey"]), self.engine.clicks))
        self.root.after(50, self.refresh)

    def close(self):
        self.engine.running = False
        save_config(self.cfg)
        winmm.timeEndPeriod(1)
        self.root.destroy()


if __name__ == "__main__":
    App().root.mainloop()
