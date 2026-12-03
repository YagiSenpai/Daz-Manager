#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daz Asset Manager - versión con ventana (tema Dracula)
======================================================
Usa la misma lógica (y los mismos datos) que daz_manager.py, que debe estar
en la MISMA carpeta que este archivo. Requiere Python 3.8+ (tkinter viene
incluido en el instalador de python.org para Windows).

Opcional: "pip install tkinterdnd2" activa arrastrar y soltar ZIP, y
"pip install pillow" activa la reducción de texturas.
(iniciar_ventana.bat instala ambos solo, si puede.)

Atajos: Ctrl+1..5 pestañas · Ctrl+O elegir ZIP · F5 actualizar · Supr
desinstalar (Productos) · Esc cancela la reducción de texturas.
En los diálogos: S/Y aceptar, N/C cancelar, Enter, Esc y flechas.
"""
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import traceback
import zipfile
import zlib
from datetime import datetime
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont


class StatusWriter:
    """Recoge los print() de la lógica para mostrarlos en la barra de estado."""
    def __init__(self):
        self.last = ""

    def write(self, s):
        s = s.replace("\r", "").strip()
        if s:
            self.last = s

    def flush(self):
        pass


STATUS = StatusWriter()
sys.stdout = STATUS          # con pythonw no hay consola: evitamos errores de print
sys.stderr = STATUS

try:
    import daz_manager as dm
except ImportError:
    _r = tk.Tk()
    _r.withdraw()
    messagebox.showerror("Daz Asset Manager",
                         "No encuentro daz_manager.py.\n"
                         "Debe estar en la misma carpeta que daz_manager_gui.py.")
    sys.exit(1)

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    BaseTk = TkinterDnD.Tk
    HAVE_DND = True
except Exception:  # noqa: BLE001
    BaseTk = tk.Tk
    HAVE_DND = False

try:  # pantallas de alta resolución: texto nítido en Windows
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:  # noqa: BLE001
    pass

APP_DIR = Path(__file__).resolve().parents[1]  # raíz del proyecto
DEFAULT_LIB_DIR = r"C:\Users\Public\Documents"
MAX_TREE_FILES = 3000

# ------------------------------------------------------------------ Dracula
BG, DARK, LINE = "#282a36", "#21222c", "#44475a"
FG, COMMENT = "#f8f8f2", "#6272a4"
CYAN, GREEN, ORANGE = "#8be9fd", "#50fa7b", "#ffb86c"
PINK, PURPLE, RED, YELLOW = "#ff79c6", "#bd93f9", "#ff5555", "#f1fa8c"
FONT = "Consolas"

STATE_TEXT = {"new": "nuevo", "same": "ya existe (igual)", "diff": "existe (distinto)",
              "present": "", "missing": "no está en la librería", "reducir": "se reducirá"}


def log_error(text):
    try:
        dm.ensure_dirs()
        with open(dm.DATA_DIR / "error.log", "a", encoding="utf-8") as f:
            f.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S}\n{text}\n")
    except OSError:
        pass


def crc32_file(path):
    crc = 0
    with open(dm.lp(path), "rb") as f:
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            crc = zlib.crc32(chunk, crc)
    return crc & 0xFFFFFFFF


def guess_name(rels):
    """Adivina el nombre del producto por su archivo Runtime/Support/*.dsx."""
    for r in rels:
        p = r.split("/")
        if len(p) >= 3 and p[0].lower() == "runtime" and p[1].lower() == "support" \
                and p[-1].lower().endswith(".dsx"):
            return Path(p[-1]).stem
    return None


# ------------------------------------------------------------ widgets propios
class ModalDialog(tk.Toplevel):
    """Cuadro de diálogo con el tema oscuro (los de Windows son blancos)."""
    ACCENTS = {"info": CYAN, "ask": PURPLE, "warn": ORANGE, "error": RED}

    def __init__(self, app, title, message, buttons, kind="info", default=0, entry=None):
        super().__init__(app)
        self.value = None
        self.entry_text = None
        self.entry = None
        self.configure(bg=BG)
        self.title(title)
        self.transient(app)
        self.resizable(False, False)
        body = tk.Frame(self, bg=BG, padx=26, pady=22)
        body.pack(fill="both", expand=True)
        tk.Label(body, text=title, bg=BG, fg=self.ACCENTS.get(kind, CYAN),
                 font=(FONT, 12, "bold"), anchor="w").pack(fill="x")
        tk.Label(body, text=message, bg=BG, fg=FG, justify="left", anchor="w",
                 wraplength=500, font=(FONT, 10)).pack(fill="x", pady=(12, 16))
        if entry is not None:
            self.var = tk.StringVar(value=entry)
            self.entry = ttk.Entry(body, textvariable=self.var, width=62)
            self.entry.pack(fill="x", pady=(0, 16))
        self.buttons = buttons
        self.default = default
        hint = self._hint(buttons, entry is not None)
        if hint:
            tk.Label(body, text=hint, bg=BG, fg=COMMENT, anchor="w",
                     font=(FONT, 9)).pack(fill="x", pady=(0, 10))
        row = tk.Frame(body, bg=BG)
        row.pack(anchor="e")
        self.btns = []
        for i, (label, val) in enumerate(buttons):
            b = ttk.Button(row, text=label, command=lambda v=val: self._finish(v),
                           style="Accent.TButton" if i == default else "TButton")
            b.pack(side="left", padx=(10, 0))
            self.btns.append(b)
        cancel_val = buttons[-1][1] if len(buttons) > 1 else buttons[0][1]
        self.bind("<Escape>", lambda _e: self._finish(cancel_val))
        self.bind("<Return>", self._on_enter)
        self.bind("<KP_Enter>", self._on_enter)
        self.bind("<Left>", lambda _e: self._move(-1))
        self.bind("<Right>", lambda _e: self._move(1))
        if entry is None:
            self.bind("<Key>", self._on_key)
        self.protocol("WM_DELETE_WINDOW", lambda: self._finish(cancel_val))
        self.update_idletasks()
        x = app.winfo_rootx() + max(0, (app.winfo_width() - self.winfo_width()) // 2)
        y = app.winfo_rooty() + max(0, (app.winfo_height() - self.winfo_height()) // 3)
        self.geometry(f"+{x}+{y}")
        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass
        if self.entry is not None:
            self.entry.focus_set()
            self.entry.select_range(0, "end")
        else:
            self.btns[default].focus_set()
        self.wait_window(self)

    @staticmethod
    def _letters(buttons):
        """Letra -> índice de botón. 2 botones: S/Y = primero, N/C = último;
        3 o más: la inicial de cada botón."""
        out = {}
        if len(buttons) == 2:
            for ch in "sy":
                out[ch] = 0
            for ch in "nc":
                out[ch] = 1
        elif len(buttons) > 2:
            for i, (label, _v) in enumerate(buttons):
                ch = label.strip()[:1].lower()
                if ch and ch not in out:
                    out[ch] = i
        return out

    def _hint(self, buttons, has_entry):
        if len(buttons) < 2:
            return "Enter = aceptar"
        if has_entry:
            return "Enter = aceptar · Esc = cancelar"
        if len(buttons) == 2:
            return f"S/Y = {buttons[0][0]} · N/C = {buttons[1][0]} · Esc = cancelar"
        return " · ".join(f"[{b[0].strip()[:1].upper()}] {b[0]}" for b in buttons) + " · Esc = cancelar"

    def _on_key(self, event):
        ch = (event.char or "").lower()
        idx = self._letters(self.buttons).get(ch)
        if idx is not None:
            self._finish(self.buttons[idx][1])
            return "break"

    def _on_enter(self, _e):
        w = self.focus_get()
        if w in self.btns:
            w.invoke()
        else:
            self._finish(self.buttons[self.default][1])
        return "break"

    def _move(self, step):
        if self.entry is not None and self.focus_get() is self.entry:
            return None
        w = self.focus_get()
        i = self.btns.index(w) if w in self.btns else self.default
        self.btns[(i + step) % len(self.btns)].focus_set()
        return "break"

    def _finish(self, value):
        self.value = value
        if self.entry is not None:
            self.entry_text = self.var.get()
        self.destroy()


class DropZone(tk.Canvas):
    def __init__(self, parent, text, sub, on_click):
        super().__init__(parent, height=100, bg=DARK, highlightthickness=0, cursor="hand2")
        self.text, self.sub, self.active = text, sub, False
        self.bind("<Configure>", lambda _e: self.draw())
        self.bind("<Button-1>", lambda _e: on_click())

    def draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        color = GREEN if self.active else PURPLE
        self.create_rectangle(4, 4, w - 4, h - 4, outline=color, dash=(8, 5), width=2)
        self.create_text(w / 2, h / 2 - 12, text=self.text, fill=color if self.active else FG,
                         font=(FONT, 13, "bold"))
        self.create_text(w / 2, h / 2 + 16, text=self.sub, fill=COMMENT, font=(FONT, 9))

    def set_active(self, flag):
        self.active = flag
        self.draw()


def open_in_explorer(path, select=False):
    """Abre una carpeta (o muestra un archivo seleccionado) en el explorador."""
    try:
        path = os.path.normpath(str(path))
        if os.name == "nt":
            if select:
                subprocess.Popen(["explorer", "/select,", path])
            else:
                os.startfile(path)  # noqa: S606
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(path) if select else path])
    except Exception:  # noqa: BLE001
        pass


class LocPanel(ttk.Frame):
    """Dice en qué carpeta EXACTA de la librería está lo seleccionado en el árbol."""

    def __init__(self, parent, app, tree):
        super().__init__(parent)
        self.app, self.tree = app, tree
        self.items, self.cur = [], 0       # items: [(ruta, nº archivos o None, es_archivo)]
        ttk.Label(self, text="Ubicación", style="Title.TLabel").grid(
            row=0, column=0, sticky="nw", padx=(0, 14), pady=6)
        self.text = tk.Text(self, height=3, bg=DARK, fg=CYAN, bd=0, highlightthickness=0,
                            wrap="none", font=(FONT, 10), padx=10, pady=6, cursor="arrow",
                            state="disabled", selectbackground=LINE,
                            inactiveselectbackground=LINE)
        self.text.tag_configure("cur", background=LINE, foreground=GREEN)
        self.text.tag_configure("dim", foreground=COMMENT)
        self.text.grid(row=0, column=1, sticky="ew")
        self.text.bind("<Button-1>", self._click)
        self.btn = ttk.Button(self, text="Abrir carpeta", command=self.open)
        self.btn.grid(row=0, column=2, sticky="n", padx=(12, 0))
        self.columnconfigure(1, weight=1)
        tree.bind("<<TreeviewSelect>>", self.refresh, add="+")
        self._render()

    def refresh(self, _evt=None):
        tree, lib = self.tree, self.app.lib
        sel = tree.selection()
        if not sel or lib is None:
            self.items, self.cur = [], 0
            return self._render()
        node, segs = sel[0], []
        while tree.parent(node):
            segs.append(tree.item(node, "text"))
            node = tree.parent(node)
        segs.reverse()
        if segs and segs[-1].startswith("…"):
            segs = []
        if not segs:
            rels = getattr(tree, "_rels", {}).get(node, [])
            self.items = [((lib / loc) if loc else lib, n, False)
                          for loc, n in dm.product_locations(rels)]
        else:
            is_dir = "dir" in tree.item(sel[0], "tags")
            n = tree.set(sel[0], "n") if is_dir else None
            self.items = [(lib.joinpath(*segs), n or None, not is_dir)]
        self.cur = 0
        self._render()

    def _click(self, event):
        line = int(self.text.index(f"@{event.x},{event.y}").split(".")[0]) - 1
        if 0 <= line < len(self.items):
            self.cur = line
            self._render()
        return "break"

    def _render(self):
        t = self.text
        t.config(state="normal")
        t.delete("1.0", "end")
        if not self.items:
            t.insert("end", "Elige un producto, carpeta o archivo para ver dónde está "
                            "dentro de tu librería.", "dim")
        for i, (path, n, _f) in enumerate(self.items):
            t.insert("end", str(path), "cur" if i == self.cur else "")
            extra = ([f"{n} archivos"] if n else []) + \
                    ([] if os.path.exists(dm.lp(path)) else ["aún no existe"])
            if extra:
                t.insert("end", "   (" + ", ".join(extra) + ")", "dim")
            if i < len(self.items) - 1:
                t.insert("end", "\n")
        t.config(state="disabled")
        self.btn.config(state="normal" if self.items else "disabled")

    def open(self):
        if not self.items:
            return
        path, _n, is_file = self.items[self.cur]
        p = Path(path)
        if not os.path.exists(dm.lp(p)):          # aún no existe: la carpeta más cercana
            while not p.exists() and p != p.parent:
                p = p.parent
            is_file = False
        open_in_explorer(p, is_file and p.is_file())


class DetailPanel(tk.Frame):
    """Detalles del producto seleccionado y dónde encontrarlo en Daz Studio."""

    def __init__(self, parent, app, tree):
        super().__init__(parent, bg=DARK)
        self.app, self.tree, self.target = app, tree, None
        self.text = tk.Text(self, width=34, height=1, bg=DARK, fg=FG, bd=0, highlightthickness=0,
                            wrap="word", font=(FONT, 10), padx=12, pady=10, cursor="arrow",
                            state="disabled")
        self.text.tag_configure("name", foreground=CYAN, font=(FONT, 11, "bold"))
        self.text.tag_configure("k", foreground=COMMENT)
        self.text.tag_configure("v", foreground=FG)
        self.text.tag_configure("daz", foreground=GREEN, font=(FONT, 10, "bold"))
        self.text.tag_configure("note", foreground=YELLOW)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        self.btn = ttk.Button(self, text="Abrir en el Explorador", command=self.open)
        self.btn.pack(side="bottom", fill="x", padx=10, pady=(0, 10))
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        tree.bind("<<TreeviewSelect>>", self.refresh, add="+")
        self.refresh()

    def refresh(self, _e=None):
        tree, lib, t = self.tree, self.app.lib, self.text
        t.config(state="normal")
        t.delete("1.0", "end")
        self.target = None
        sel = tree.selection()
        if not sel or lib is None:
            t.insert("end", "Elige un producto para ver sus detalles y dónde encontrarlo "
                            "en Daz Studio.", "k")
            t.config(state="disabled")
            self.btn.state(["disabled"])
            return
        node, segs = sel[0], []
        while tree.parent(node):
            segs.append(tree.item(node, "text"))
            node = tree.parent(node)
        segs.reverse()
        if segs and segs[-1].startswith("…"):
            segs = []
        is_dir = "dir" in tree.item(sel[0], "tags")
        meta = getattr(tree, "_meta", {}).get(node, {})
        rels = getattr(tree, "_rels", {}).get(node, [])

        def row(k, v):
            if v not in (None, ""):
                t.insert("end", k + " ", "k")
                t.insert("end", str(v) + "\n", "v")
        t.insert("end", (meta.get("nombre") or tree.item(node, "text")) + "\n", "name")
        row("ZIP:", meta.get("zip"))
        row("Producto:", meta.get("producto"))
        row("Fecha:", meta.get("fecha"))
        row("Estado:", meta.get("estado"))
        if meta.get("n"):
            row("Archivos:", f"{meta['n']}" + (f" · {dm.human(meta['tam'])}" if meta.get("tam") else ""))
        if meta.get("tex"):
            t.insert("end", meta["tex"] + "\n", "note")
        libn = lib.name
        folder = segs if is_dir else segs[:-1]
        if segs:
            t.insert("end", "\nSelección: ", "k")
            t.insert("end", "/".join(segs) + "\n", "v")
            self.target = (lib.joinpath(*segs), not is_dir)
        t.insert("end", "\nEn Daz Studio, pestaña Content Library:\n", "k")
        if folder:
            if folder[0].lower() in dm.SUPPORT_TOP:
                t.insert("end", "Archivos de soporte: no aparecen como ítems.\n", "note")
            else:
                t.insert("end", dm.daz_path(libn, folder) + "\n", "daz")
        else:
            views = dm.daz_view(rels)
            for v in views[:6]:
                t.insert("end", dm.daz_path(libn, v["ruta"]) + "\n", "daz")
                if v["items"]:
                    t.insert("end", "Verás: " + ", ".join(v["items"]) +
                             (f" (+{v['mas']} más)" if v["mas"] else "") + "\n", "v")
                if v["subs"]:
                    t.insert("end", "Subcarpetas: " + ", ".join(v["subs"]) + "\n", "k")
            if not views and rels:
                t.insert("end", "No aparece como ítem: son archivos de soporte (p. ej. morphs, "
                                "que se usan desde el panel Parameters).\n", "note")
            if rels and not segs:
                if views:
                    self.target = (lib.joinpath(*views[0]["ruta"]), False)
                else:
                    loc = dm.product_locations(rels)[0][0]
                    self.target = ((lib / loc) if loc else lib, False)
        t.config(state="disabled")
        self.btn.state(["!disabled"] if self.target else ["disabled"])

    def open(self):
        if not self.target:
            return
        p, is_file = Path(self.target[0]), self.target[1]
        if not os.path.exists(dm.lp(p)):
            while not p.exists() and p != p.parent:
                p = p.parent
            is_file = False
        open_in_explorer(p, is_file and p.is_file())


class LocationsWindow(tk.Toplevel):
    """Resumen al instalar y «Dónde está…»: cómo encontrarlo en el Content Library de Daz."""

    def __init__(self, app, products, title="Instalado", note=""):
        super().__init__(app)
        self.first = None
        self.configure(bg=BG)
        self.title(title)
        self.transient(app)
        outer = tk.Frame(self, bg=BG, padx=22, pady=18)
        outer.pack(fill="both", expand=True)
        t = tk.Text(outer, width=88, height=10, bg=DARK, fg=FG, bd=0, highlightthickness=0,
                    wrap="word", font=(FONT, 10), padx=18, pady=14, cursor="arrow")
        t.tag_configure("title", foreground=PURPLE, font=(FONT, 12, "bold"))
        t.tag_configure("name", foreground=CYAN, font=(FONT, 11, "bold"))
        t.tag_configure("daz", foreground=GREEN, font=(FONT, 10, "bold"), lmargin1=14, lmargin2=14)
        t.tag_configure("v", foreground=FG, lmargin1=14, lmargin2=14)
        t.tag_configure("k", foreground=COMMENT)
        t.tag_configure("note", foreground=YELLOW)
        libn = app.lib.name
        t.insert("end", title + "\n", "title")
        if note:
            t.insert("end", note + "\n", "note")
        for name, rels, extra in products:
            t.insert("end", "\n" + name + "\n", "name")
            if extra:
                t.insert("end", extra + "\n", "note")
            t.insert("end", "Búscalo en Daz Studio, pestaña Content Library:\n", "k")
            views = dm.daz_view(rels)
            for v in views[:6]:
                t.insert("end", dm.daz_path(libn, v["ruta"]) + "\n", "daz")
                if v["items"]:
                    t.insert("end", "Verás: " + ", ".join(v["items"]) +
                             (f" (+{v['mas']} más)" if v["mas"] else "") + "\n", "v")
                if v["subs"]:
                    t.insert("end", "Subcarpetas: " + ", ".join(v["subs"]) + "\n", "k")
            if not views:
                t.insert("end", "No aparece como ítem: son archivos de soporte (por ejemplo morphs, "
                                "que se usan desde el panel Parameters).\n", "note")
            if self.first is None and rels:
                loc = (views[0]["ruta"] and "/".join(views[0]["ruta"])) if views \
                    else dm.product_locations(rels)[0][0]
                self.first = (app.lib / loc) if loc else app.lib
        lines = int(t.index("end-1c").split(".")[0])
        t.config(height=min(30, max(8, lines + 3)), state="disabled")
        t.pack(fill="both", expand=True)
        row = tk.Frame(outer, bg=BG)
        row.pack(anchor="e", pady=(14, 0))
        ttk.Button(row, text="Abrir en el Explorador",
                   command=lambda: self.first and open_in_explorer(self.first)).pack(side="left")
        ok = ttk.Button(row, text="Cerrar", command=self.destroy, style="Accent.TButton")
        ok.pack(side="left", padx=(10, 0))
        for k in ("<Escape>", "<Return>"):
            self.bind(k, lambda _e: self.destroy())
        self.update_idletasks()
        x = app.winfo_rootx() + max(0, (app.winfo_width() - self.winfo_width()) // 2)
        y = app.winfo_rooty() + max(0, (app.winfo_height() - self.winfo_height()) // 4)
        self.geometry(f"+{x}+{y}")
        ok.focus_set()


# ---------------------------------------------------------------- aplicación
class App(BaseTk):
    def __init__(self):
        super().__init__()
        self.title("Daz Asset Manager")
        self.geometry("1140x840")
        self.minsize(960, 680)
        self.configure(bg=BG)
        dm.ensure_dirs()
        self.lib = None
        self.q = queue.Queue()
        self.buttons = []          # (botón, función que dice si debe estar activo)
        self.busy = False
        self.pending = {}          # resultado de la última detección manual
        self.zip_plan = []         # análisis de los ZIP cargados
        self.zip_paths = []
        self.pillow = dm.have_pillow()
        self.tex_found = None      # resultado del último escaneo de texturas
        self.cancel_ev = None
        self.report_callback_exception = self._on_tk_error
        self._fonts()
        self._style()
        self._build()
        self._bind_keys()
        if HAVE_DND:
            self._setup_dnd()
        self.after(100, self._init_library)
        self.after(150, self._poll)

    # ------------------------------------------------------------ apariencia
    def _fonts(self):
        global FONT
        fams = set(tkfont.families())
        for cand in ("Consolas", "DejaVu Sans Mono", "Menlo", "Courier New"):
            if cand in fams:
                FONT = cand
                break
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont",
                     "TkCaptionFont", "TkTooltipFont", "TkFixedFont"):
            try:
                tkfont.nametofont(name).configure(family=FONT, size=10)
            except tk.TclError:
                pass

    def _style(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure(".", background=BG, foreground=FG, fieldbackground=DARK, bordercolor=LINE,
                     lightcolor=BG, darkcolor=BG, troughcolor=DARK, focuscolor=BG,
                     font=(FONT, 10))
        st.configure("TFrame", background=BG)
        st.configure("TLabel", background=BG, foreground=FG)
        st.configure("Hint.TLabel", foreground=COMMENT)
        st.configure("Title.TLabel", foreground=PINK, font=(FONT, 10, "bold"))
        st.configure("Path.TLabel", foreground=CYAN)
        st.configure("Info.TLabel", foreground=YELLOW, font=(FONT, 10, "bold"))
        st.configure("Step.TLabel", foreground=PINK, font=(FONT, 10, "bold"))
        for name, bg, fg, hover, bold in (("TButton", LINE, FG, COMMENT, False),
                                          ("Accent.TButton", PURPLE, BG, PINK, True),
                                          ("Danger.TButton", RED, BG, ORANGE, True)):
            st.configure(name, background=bg, foreground=fg, padding=(14, 8), borderwidth=2,
                         focusthickness=0, relief="flat", bordercolor=bg, lightcolor=bg,
                         darkcolor=bg, **({"font": (FONT, 10, "bold")} if bold else {}))
            st.map(name, background=[("disabled", DARK), ("active", hover)],
                   foreground=[("disabled", COMMENT)],
                   bordercolor=[("disabled", DARK), ("focus", CYAN)],
                   lightcolor=[("disabled", DARK), ("focus", CYAN)],
                   darkcolor=[("disabled", DARK), ("focus", CYAN)])
        st.configure("TRadiobutton", background=BG, foreground=FG, focuscolor=BG,
                     indicatorbackground=DARK, indicatorforeground=PURPLE, padding=(6, 2))
        st.map("TRadiobutton", background=[("active", BG)],
               foreground=[("disabled", COMMENT), ("selected", PURPLE)],
               indicatorbackground=[("selected", DARK), ("active", LINE)])
        st.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 4, 0, 0))
        st.configure("TNotebook.Tab", background=DARK, foreground=COMMENT,
                     padding=(18, 9), borderwidth=0)
        st.map("TNotebook.Tab", background=[("selected", LINE)],
               foreground=[("selected", PURPLE)])
        st.configure("Treeview", background=DARK, fieldbackground=DARK, foreground=FG,
                     rowheight=27, borderwidth=0)
        st.map("Treeview", background=[("selected", LINE)], foreground=[("selected", FG)])
        st.configure("Treeview.Heading", background=LINE, foreground=CYAN, relief="flat",
                     padding=7, font=(FONT, 10, "bold"))
        st.map("Treeview.Heading", background=[("active", COMMENT)])
        st.configure("Vertical.TScrollbar", background=LINE, troughcolor=DARK,
                     arrowcolor=FG, bordercolor=DARK, relief="flat")
        st.map("Vertical.TScrollbar", background=[("active", COMMENT)])
        st.configure("TEntry", fieldbackground=DARK, foreground=FG, insertcolor=FG,
                     bordercolor=LINE, padding=6)
        st.configure("Horizontal.TProgressbar", background=PURPLE, troughcolor=DARK,
                     bordercolor=DARK, lightcolor=PURPLE, darkcolor=PURPLE)

    def btn(self, parent, text, cmd, pred=None, style="TButton"):
        b = ttk.Button(parent, text=text, command=cmd, style=style)
        self.buttons.append((b, pred))
        return b

    def steps(self, parent, lines):
        """Cada paso en su propia línea."""
        box = ttk.Frame(parent)
        for i, text in enumerate(lines, 1):
            row = ttk.Frame(box)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=f"{i}.", style="Step.TLabel", width=3).pack(side="left", anchor="n")
            ttk.Label(row, text=text, style="Hint.TLabel", wraplength=880,
                      justify="left").pack(side="left", fill="x")
        return box

    def make_tree(self, parent):
        frame = ttk.Frame(parent)
        tree = ttk.Treeview(frame, columns=("n", "size", "state"), show="tree headings",
                            selectmode="browse", height=5)
        tree.heading("#0", text="Producto / archivos", anchor="w")
        tree.column("#0", width=260, stretch=True)
        tree.heading("n", text="Archivos")
        tree.column("n", width=90, anchor="e", stretch=False)
        tree.heading("size", text="Tamaño")
        tree.column("size", width=100, anchor="e", stretch=False)
        tree.heading("state", text="Estado", anchor="w")
        tree.column("state", width=210, anchor="w", stretch=False)
        tree.tag_configure("product", foreground=CYAN, font=(FONT, 10, "bold"))
        tree.tag_configure("prueba", foreground=YELLOW, font=(FONT, 10, "bold"))
        tree.tag_configure("reducir", foreground=ORANGE)
        tree.tag_configure("dir", foreground=PURPLE)
        tree.tag_configure("new", foreground=GREEN)
        tree.tag_configure("same", foreground=COMMENT)
        tree.tag_configure("diff", foreground=ORANGE)
        tree.tag_configure("missing", foreground=RED)
        tree.tag_configure("present", foreground=FG)
        sb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        tree._rels, tree._meta = {}, {}
        return frame, tree

    def tree_with_detail(self, tab, detail=True):
        """Árbol a la izquierda y panel de detalles a la derecha."""
        mid = ttk.Frame(tab)
        mid.pack(fill="both", expand=True)
        frame, tree = self.make_tree(mid)
        if detail:
            panel = DetailPanel(mid, self, tree)
            panel.pack_propagate(False)
            panel.configure(width=330)
            panel.pack(side="right", fill="y", padx=(12, 0))
        frame.pack(side="left", fill="both", expand=True)
        return tree

    # ---------------------------------------------------------- construcción
    def _build(self):
        top = ttk.Frame(self, padding=(18, 14, 18, 4))
        top.pack(fill="x")
        ttk.Label(top, text="Librería", style="Title.TLabel").pack(side="left")
        self.lib_var = tk.StringVar(value="(sin elegir)")
        ttk.Label(top, textvariable=self.lib_var, style="Path.TLabel").pack(side="left", padx=14)
        self.btn(top, "Cambiar…", self.on_change_lib).pack(side="right")

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=18, pady=8)
        self._tab_zip()
        self._tab_manual()
        self._tab_products()
        self._tab_quarantine()
        self._tab_textures()
        self.nb.enable_traversal()
        self.nb.bind("<<NotebookTabChanged>>", self._on_tab)

        bottom = ttk.Frame(self, padding=(18, 4, 18, 12))
        bottom.pack(fill="x", side="bottom")
        self.status = tk.StringVar(value="Listo.")
        ttk.Label(bottom, textvariable=self.status, style="Hint.TLabel").pack(side="left")
        self.progress = ttk.Progressbar(bottom, mode="indeterminate", length=160)
        self.progress.pack(side="right")
        self.cancel_btn = ttk.Button(bottom, text="Cancelar", command=self._cancel_tex)
        # la barra de estado se reparte primero: así nunca queda recortada
        self.nb.pack_forget()
        self.nb.pack(fill="both", expand=True, padx=18, pady=8)
        self.refresh_buttons()

    def _tab_zip(self):
        tab = ttk.Frame(self.nb, padding=18)
        self.nb.add(tab, text="  Instalar ZIP  ")
        self.steps(tab, [
            "Arrastra uno o varios ZIP a la zona de abajo (o pulsa «Elegir ZIP…»).",
            "Revisa qué se instalará. A la derecha ves los detalles y dónde buscarlo en Daz Studio.",
            "Elige qué hacer con las texturas y pulsa «Instalar». Queda registrado para desinstalarlo luego.",
        ]).pack(fill="x", pady=(0, 14))
        sub = ("o pulsa aquí para elegir el archivo" if HAVE_DND else
               "Para arrastrar instala tkinterdnd2:  pip install tkinterdnd2")
        self.zone = DropZone(tab, "Arrastra aquí tus ZIP" if HAVE_DND else "Pulsa para elegir ZIP",
                             sub, self.on_pick_zip)
        self.zone.pack(fill="x")
        tx = ttk.Frame(tab)
        tx.pack(fill="x", pady=(10, 0))
        ttk.Label(tx, text="Texturas al instalar", style="Title.TLabel").pack(side="left", padx=(0, 12))
        init = dm.load_config().get("tex_max", 2048)
        if init not in (0, 1024, 2048) or not self.pillow:
            init = 2048 if self.pillow else 0
        self.tex_var = tk.IntVar(value=init)
        for txt, v in (("Originales", 0), ("Máx. 2048 px", 2048), ("Máx. 1024 px", 1024)):
            rb = ttk.Radiobutton(tx, text=txt, value=v, variable=self.tex_var,
                                 command=self._on_tex_choice)
            rb.pack(side="left", padx=(0, 10))
            if not self.pillow:
                rb.state(["disabled"])
        if not self.pillow:
            ttk.Label(tx, text="(falta Pillow: pip install pillow)",
                      style="Hint.TLabel").pack(side="left")
        self.zip_info = tk.StringVar(value="")
        ttk.Label(tab, textvariable=self.zip_info, style="Info.TLabel", wraplength=1000,
                  justify="left").pack(fill="x", pady=(10, 6))
        self.zip_tree = self.tree_with_detail(tab)
        row = ttk.Frame(tab)
        row.pack(fill="x", pady=(12, 0))
        can_install = lambda: any(p["counts"]["new"] or p["counts"]["diff"] for p in self.zip_plan)
        can_remove = lambda: any(p["counts"]["same"] or p["counts"]["diff"] for p in self.zip_plan)
        self.btn(row, "Instalar en la librería", self.on_install, can_install,
                 "Accent.TButton").pack(side="left")
        self.btn(row, "Quitar de la librería…", self.on_zip_remove, can_remove,
                 "Danger.TButton").pack(side="left", padx=10)
        self.btn(row, "Elegir ZIP…", self.on_pick_zip).pack(side="right")
        self.btn(row, "Limpiar lista", self.on_zip_clear,
                 lambda: bool(self.zip_plan)).pack(side="right", padx=10)

    def _tab_manual(self):
        tab = ttk.Frame(self.nb, padding=18)
        self.nb.add(tab, text="  Detección manual  ")
        self.steps(tab, [
            "Con tu librería como la quieres, crea la BASE (una foto de sus archivos).",
            "Instala un asset a mano (copia su carpeta Content a la librería).",
            "Pulsa «Detectar»: lo nuevo es el asset.",
            "Decide: conservarlo como producto o mandarlo a cuarentena.",
        ]).pack(fill="x", pady=(0, 14))
        row = ttk.Frame(tab)
        row.pack(fill="x")
        self.btn(row, "1. Crear / actualizar base", self.on_base).pack(side="left")
        self.btn(row, "2. Detectar instalación nueva", self.on_detect).pack(side="left", padx=10)
        self.new_info = tk.StringVar(value="")
        ttk.Label(tab, textvariable=self.new_info, style="Info.TLabel", wraplength=900,
                  justify="left").pack(fill="x", pady=(12, 6))
        self.new_tree = self.tree_with_detail(tab)
        row2 = ttk.Frame(tab)
        row2.pack(fill="x", pady=(12, 0))
        has_new = lambda: bool(self.pending.get("new"))
        self.btn(row2, "Conservar como producto…", self.on_keep, has_new,
                 "Accent.TButton").pack(side="left")
        self.btn(row2, "Mandar a cuarentena…", self.on_discard, has_new,
                 "Danger.TButton").pack(side="left", padx=10)

    def _tab_products(self):
        tab = ttk.Frame(self.nb, padding=18)
        self.nb.add(tab, text="  Productos  ")
        self.steps(tab, [
            "Aquí están los productos que instalaste o conservaste. Los nuevos quedan «en prueba».",
            "Si te gusta, «Conservar»; si no, «Desinstalar». A la derecha ves dónde está en Daz Studio.",
        ]).pack(fill="x", pady=(0, 14))
        self.prod_tree = self.tree_with_detail(tab)
        row = ttk.Frame(tab)
        row.pack(fill="x", pady=(12, 0))
        self.btn(row, "Desinstalar…", self.on_prod_remove,
                 style="Danger.TButton").pack(side="left")
        self.btn(row, "Conservar", self.on_prod_keep,
                 style="Accent.TButton").pack(side="left", padx=(10, 0))
        self.btn(row, "Dónde está…", self.on_prod_where).pack(side="left", padx=(10, 0))
        row2 = ttk.Frame(tab)
        row2.pack(fill="x", pady=(8, 0))
        self.btn(row2, "Verificar restos", self.on_prod_verify).pack(side="left")
        self.btn(row2, "Buscar archivos…", self.on_search).pack(side="left", padx=(10, 0))
        self.btn(row2, "Carpetas vacías…", self.on_clean_empty).pack(side="left", padx=(10, 0))
        self.btn(row2, "Reducir texturas…", self.on_prod_reduce,
                 lambda: self.pillow).pack(side="left", padx=(10, 0))
        self.btn(row2, "Restaurar texturas…", self.on_prod_restore).pack(side="left", padx=(10, 0))

    def _tab_quarantine(self):
        tab = ttk.Frame(self.nb, padding=18)
        self.nb.add(tab, text="  Cuarentena  ")
        self.steps(tab, [
            "Aquí están los archivos «borrados»: nada se elimina de verdad.",
            "Restaura una carpeta a la librería o elimínala definitivamente.",
        ]).pack(fill="x", pady=(0, 10))
        self.q_info = tk.StringVar(value="")
        ttk.Label(tab, textvariable=self.q_info, style="Info.TLabel", wraplength=1000,
                  justify="left").pack(fill="x", pady=(0, 6))
        frame, self.q_tree = self.make_tree(tab)
        frame.pack(fill="both", expand=True)
        row = ttk.Frame(tab)
        row.pack(fill="x", pady=(12, 0))
        self.btn(row, "Restaurar a la librería", self.on_q_restore,
                 style="Accent.TButton").pack(side="left")
        self.btn(row, "Eliminar definitivamente…", self.on_q_delete,
                 style="Danger.TButton").pack(side="left", padx=10)
        self.btn(row, "Vaciar antiguas…", self.on_q_purge).pack(side="left")

    def _tab_textures(self):
        tab = ttk.Frame(self.nb, padding=18)
        self.nb.add(tab, text="  Texturas  ")
        self.steps(tab, [
            "Elige el tamaño máximo y pulsa «Escanear»: busca en Runtime/Textures las que lo superan.",
            "Revisa cuántas hay y cuánto espacio ahorrarías.",
            "Pulsa «Reducir»: se comprimen en su sitio, SIN respaldo. Si hace falta, «Restaurar "
            "texturas» (pestaña Productos) las vuelve a sacar del ZIP original.",
        ]).pack(fill="x", pady=(0, 14))
        row = ttk.Frame(tab)
        row.pack(fill="x")
        ttk.Label(row, text="Máximo", style="Title.TLabel").pack(side="left", padx=(0, 10))
        init = dm.load_config().get("tex_scan", 2048)
        self.scan_var = tk.IntVar(value=init if init in (1024, 2048, 4096) else 2048)
        for v in (1024, 2048, 4096):
            ttk.Radiobutton(row, text=f"{v} px", value=v, variable=self.scan_var,
                            command=self._tex_limit_changed).pack(side="left", padx=(0, 10))
        self.btn(row, "Escanear", self.on_tex_scan, lambda: self.pillow,
                 "Accent.TButton").pack(side="left", padx=(14, 0))
        self.tex_info = tk.StringVar(
            value="" if self.pillow else
            "Falta Pillow, la librería que comprime imágenes. Instálala con:  pip install pillow")
        ttk.Label(tab, textvariable=self.tex_info, style="Info.TLabel", wraplength=1000,
                  justify="left").pack(fill="x", pady=(12, 6))
        frame, self.tex_tree = self.make_tree(tab)
        frame.pack(fill="both", expand=True)
        row2 = ttk.Frame(tab)
        row2.pack(fill="x", pady=(12, 0))
        self.btn(row2, "Reducir texturas…", self.on_tex_reduce,
                 lambda: bool(self.tex_found and self.tex_found["grandes"]),
                 "Danger.TButton").pack(side="left")

    def _on_tab(self, _evt=None):
        if self.busy:
            return
        idx = self.nb.index(self.nb.select())
        if idx == 2:
            self.refresh_products()
        elif idx == 3:
            self.refresh_quarantine()

    # -------------------------------------------------------- atajos de teclado
    def _bind_keys(self):
        for i in range(5):
            self.bind(f"<Control-Key-{i + 1}>", lambda _e, i=i: self.nb.select(i))
        self.bind("<Control-o>", lambda _e: self.on_pick_zip())
        self.bind("<Control-O>", lambda _e: self.on_pick_zip())
        self.bind("<F5>", lambda _e: self._refresh_current())
        self.bind("<Delete>", self._on_delete_key)
        self.bind("<Escape>", lambda _e: self._cancel_tex())

    def _refresh_current(self):
        if self.busy or self.lib is None:
            return
        idx = self.nb.index(self.nb.select())
        if idx == 0 and self.zip_paths:
            self.load_zips(self.zip_paths)
        elif idx == 2:
            self.refresh_products()
        elif idx == 3:
            self.refresh_quarantine()

    def _on_delete_key(self, _e):
        if self.busy or self.lib is None:
            return
        idx = self.nb.index(self.nb.select())
        if idx == 2:
            self.on_prod_remove()
        elif idx == 3:
            self.on_q_delete()

    def _cancel_tex(self):
        if self.cancel_ev is not None and not self.cancel_ev.is_set():
            self.cancel_ev.set()
            self.status.set("Cancelando…")

    def _save_cfg(self, **kv):
        cfg = dm.load_config()
        cfg.update(kv)
        try:
            dm.CONFIG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    @staticmethod
    def _cfg_int(key, default):
        try:
            v = int(dm.load_config().get(key, default))
            return v if v > 0 else default
        except (TypeError, ValueError):
            return default

    # --------------------------------------------------- arrastrar y soltar
    def _setup_dnd(self):
        for w in (self, self.zone, self.zip_tree):
            w.drop_target_register(DND_FILES)
            w.dnd_bind("<<Drop>>", self._on_drop)
            w.dnd_bind("<<DropEnter>>", self._on_drop_enter)
            w.dnd_bind("<<DropLeave>>", self._on_drop_leave)

    def _on_drop_enter(self, event):
        self.zone.set_active(True)
        return event.action

    def _on_drop_leave(self, event):
        self.zone.set_active(False)
        return event.action

    def _on_drop(self, event):
        self.zone.set_active(False)
        try:
            paths = list(self.tk.splitlist(event.data))
        except tk.TclError:
            paths = [event.data]
        self.nb.select(0)
        self.load_zips(paths)
        return event.action

    # ------------------------------------------------------------- diálogos
    def info(self, title, msg, kind="info"):
        ModalDialog(self, title, msg, [("Aceptar", "ok")], kind)

    def confirm(self, title, msg, yes="Continuar", kind="ask"):
        return ModalDialog(self, title, msg, [(yes, True), ("Cancelar", False)], kind).value is True

    def choose(self, title, msg, buttons, kind="warn", default=0):
        return ModalDialog(self, title, msg, buttons, kind, default).value

    def ask_text(self, title, msg, initial):
        d = ModalDialog(self, title, msg, [("Aceptar", "ok"), ("Cancelar", None)],
                        "ask", 0, entry=initial)
        return d.entry_text if d.value == "ok" else None

    def daz_ok(self):
        """Avisa si Daz Studio está abierto: sus archivos en uso no se pueden mover."""
        if not dm.daz_running():
            return True
        return self.choose(
            "Daz Studio está abierto",
            "Daz Studio puede tener archivos en uso y esos no se podrán mover, "
            "así que quedarían restos.\n\nLo mejor es cerrarlo antes de desinstalar.",
            [("Continuar igual", True), ("Cancelar", False)], "warn", 1) is True

    # --------------------------------------------------------- tareas lentas
    def set_busy(self, flag, msg=None):
        self.busy = flag
        if flag:
            STATUS.last = ""
            self.status.set(msg or "Trabajando...")
            self.progress.start(12)
        else:
            self.progress.stop()
            self.cancel_btn.pack_forget()
            self.cancel_ev = None
        self.refresh_buttons()

    def refresh_buttons(self):
        for b, pred in self.buttons:
            ok = (not self.busy) and (pred is None or pred())
            b.config(state="normal" if ok else "disabled")

    def run_bg(self, work, done, msg="Trabajando..."):
        self.set_busy(True, msg)

        def target():
            try:
                self.q.put((done, work(), None))
            except Exception as e:  # noqa: BLE001
                self.q.put((done, None, (e, traceback.format_exc())))
        threading.Thread(target=target, daemon=True).start()

    def _poll(self):
        try:
            while True:
                done, res, err = self.q.get_nowait()
                self.set_busy(False)
                self.status.set("Listo.")
                if err is not None:
                    self._show_error(*err)
                else:
                    try:
                        done(res)
                    except Exception as e:  # noqa: BLE001
                        self._show_error(e, traceback.format_exc())
        except queue.Empty:
            pass
        if self.busy and STATUS.last:
            self.status.set(STATUS.last)
        self.after(150, self._poll)

    def _show_error(self, exc, tb):
        log_error(tb)
        self.info("Ocurrió un error",
                  f"{type(exc).__name__}: {exc}\n\nDetalles guardados en:\n{dm.DATA_DIR / 'error.log'}",
                  "error")

    def _on_tk_error(self, exc, val, tb):
        self._show_error(val, "".join(traceback.format_exception(exc, val, tb)))

    # --------------------------------------------------------------- librería
    def _ask_library(self):
        self.info("Daz Asset Manager",
                  "Elige la carpeta de tu librería de contenido: la que contiene "
                  "«People», «data», «Runtime», etc.\n\n"
                  "Ejemplo: C:\\Users\\Public\\Documents\\My DAZ 3D Library")
        initial = DEFAULT_LIB_DIR if os.path.isdir(DEFAULT_LIB_DIR) else None
        d = filedialog.askdirectory(title="Librería de contenido", initialdir=initial,
                                    mustexist=True)
        return str(Path(d)) if d else None

    def _init_library(self):
        lib = dm.load_config().get("library")
        if not (lib and Path(lib).is_dir()):
            lib = self._ask_library()
            if not lib:
                self.destroy()
                return
        self._set_library(lib)
        self.after(600, self._startup_checks)

    def _startup_checks(self):
        """Al abrir: productos en prueba hace tiempo y cuarentena antigua (siempre se pregunta)."""
        if self.lib is None or self.busy:
            return
        dp, dq = self._cfg_int("dias_prueba", 7), self._cfg_int("dias_cuarentena", 30)

        def work():
            trial = sorted(((n, dm.days_since(d.get("fecha"))) for n, d in dm.load_products().items()
                            if d.get("estado") == "prueba" and dm.days_since(d.get("fecha")) >= dp),
                           key=lambda t: -t[1])
            old = [q for q in dm.quarantine_info() if q["dias"] >= dq]
            return trial, old

        def done(res):
            trial, old = res
            if trial:
                lines = [f"  {n}  ({d} días)" for n, d in trial[:12]]
                if len(trial) > 12:
                    lines.append(f"  … y {len(trial) - 12} más")
                go = self.choose(
                    "Productos en prueba",
                    f"{len(trial)} producto(s) llevan {dp} días o más «en prueba»:\n\n"
                    + "\n".join(lines) + "\n\nDecide si los conservas o los desinstalas "
                    "en la pestaña Productos.",
                    [("Ver productos", "go"), ("Más tarde", None)], "ask", 0)
                if go == "go":
                    self.nb.select(2)
            if old:
                total = sum(q["tam"] for q in old)
                if self.choose(
                        "Cuarentena antigua",
                        f"{len(old)} carpeta(s) de cuarentena tienen {dq} días o más "
                        f"({dm.human(total)}).\n\n¿Eliminarlas definitivamente? "
                        "No se puede deshacer.",
                        [("Eliminar", True), ("Ahora no", False)], "warn", 1) is True:
                    self._purge_quarantine(dq)
        self.run_bg(work, done, "Revisando productos y cuarentena...")

    def _purge_quarantine(self, days):
        def done(res):
            n, freed = res
            self.info("Cuarentena", f"Se eliminaron {n} carpeta(s) y se liberaron {dm.human(freed)}.")
            if self.nb.index(self.nb.select()) == 3:
                self.refresh_quarantine()
        self.run_bg(lambda: dm.purge_quarantine(days), done, "Vaciando cuarentena...")

    def _set_library(self, lib):
        p = Path(lib)
        if p.resolve() in [APP_DIR, *APP_DIR.parents]:
            self.info("Daz Asset Manager",
                      "Esta herramienta está dentro de tu librería.\n"
                      "Muévela a otra carpeta (por ejemplo, Documentos) y vuelve a abrirla.",
                      "error")
            self.destroy()
            return
        cfg = dm.load_config()
        cfg["library"] = str(p)
        dm.CONFIG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
        self.lib = p
        self.lib_var.set(str(p))
        self.pending, self.zip_plan, self.zip_paths = {}, [], []
        self.tex_found = None
        self.refresh_buttons()
        if not dm.BASELINE.exists():
            self.new_info.set("Aún no hay base. Si vas a instalar a mano, créala primero "
                              "con tu librería como la quieres.")

    def on_change_lib(self):
        d = self._ask_library()
        if not d or Path(d).resolve() == self.lib.resolve():
            return
        if not self.confirm("Cambiar librería",
                            "La base y los productos registrados pertenecen a la librería actual.\n"
                            "Se guardará un respaldo y empezarás de cero con la nueva.",
                            "Cambiar", "warn"):
            return
        bk = dm.DATA_DIR / f"respaldo_{dm.stamp()}"
        bk.mkdir(parents=True, exist_ok=True)
        if dm.BASELINE.exists():
            shutil.move(str(dm.BASELINE), str(bk / "base.json"))
        if dm.PRODUCTS.exists():
            shutil.move(str(dm.PRODUCTS), str(bk / "productos"))
        dm.ensure_dirs()
        self._set_library(d)
        for t in (self.new_tree, self.zip_tree):
            self._clear(t)
        self.zip_info.set("")

    # ------------------------------------------------------------- utilidades
    @staticmethod
    def _clear(tree):
        tree.delete(*tree.get_children())

    @staticmethod
    def root_of(tree):
        """Producto (nodo raíz) de la fila seleccionada, o None."""
        sel = tree.selection()
        if not sel:
            return None
        node = sel[0]
        while tree.parent(node):
            node = tree.parent(node)
        return node

    def fill_tree(self, tree, products, select_first=False):
        """products: lista de {key, name, summary, rows:[(rel, size, estado[, texto])], meta, tag,
        reduce}. Cada producto es un nodo raíz plegado; dentro, carpetas y archivos."""
        self._clear(tree)
        budget = MAX_TREE_FILES
        tree._rels, tree._meta = {}, {}
        for p in products:
            rows = sorted(p["rows"], key=lambda r: r[0].lower())
            tree._rels[p["key"]] = [r[0] for r in rows]
            total = sum(r[1] for r in rows)
            meta = dict(p.get("meta", {}))
            meta.setdefault("n", len(rows))
            meta.setdefault("tam", total)
            tree._meta[p["key"]] = meta
            reduce = p.get("reduce") or ()
            root = tree.insert("", "end", iid=p["key"], text=p["name"],
                               tags=(p.get("tag", "product"),),
                               values=(len(rows), dm.human(total), p.get("summary", "")))
            agg = {}
            for row in rows:
                parts = row[0].split("/")
                for i in range(1, len(parts)):
                    a = agg.setdefault("/".join(parts[:i]), [0, 0])
                    a[0] += 1
                    a[1] += row[1]
            dirs, extra = {}, 0
            for row in rows:
                rel, size, st = row[:3]
                if budget <= 0:
                    extra += 1
                    continue
                parts = rel.split("/")
                parent = root
                for i in range(1, len(parts)):
                    key = "/".join(parts[:i])
                    node = dirs.get(key)
                    if node is None:
                        c, sz = agg[key]
                        node = tree.insert(parent, "end", text=parts[i - 1], tags=("dir",),
                                           values=(c, dm.human(sz), ""))
                        dirs[key] = node
                    parent = node
                text, tag = STATE_TEXT.get(st, ""), st
                if rel in reduce:
                    text = (text + " · " if text else "") + "se reducirá"
                    tag = "reducir"
                if len(row) > 3 and row[3]:
                    text = row[3]
                tree.insert(parent, "end", text=parts[-1], tags=(tag,), values=("", dm.human(size), text))
                budget -= 1
            if extra:
                tree.insert(root, "end", text=f"… y {extra} archivos más", tags=("same",),
                            values=("", "", ""))
        if select_first and products:
            tree.selection_set(products[0]["key"])
            tree.focus(products[0]["key"])
        tree.event_generate("<<TreeviewSelect>>")

    def _report_move(self, moved, errors, notes=(), detail=()):
        lines = [f"Se movieron {len(moved)} archivos a cuarentena."] + list(notes)
        if errors:
            lines += ["", f"ATENCIÓN: {len(errors)} archivos NO se pudieron mover. Lo más probable "
                          "es que estén en uso: cierra Daz Studio (o lo que use la librería) y "
                          "repite la desinstalación.", f"Ejemplo: {errors[0][0]}"]
        try:
            rep = dm.DATA_DIR / "ultimo_informe.txt"
            body = [f"Informe {datetime.now():%Y-%m-%d %H:%M:%S}", f"Movidos: {len(moved)}",
                    f"No movidos: {len(errors)}"]
            body += [f"NO MOVIDO  {r}  ->  {e}" for r, e in errors] + list(detail)
            rep.write_text("\n".join(body), encoding="utf-8")
            if errors or detail:
                lines += ["", f"Detalle completo en:\n{rep}"]
        except OSError:
            pass
        self.info("Listo", "\n".join(lines), "warn" if errors else "info")

    # ------------------------------------------------------ pestaña: ZIP
    def on_pick_zip(self):
        if self.busy:
            return
        start = Path.home() / "Downloads"
        paths = filedialog.askopenfilenames(
            title="Elige uno o varios ZIP", filetypes=[("ZIP", "*.zip"), ("Todos", "*.*")],
            initialdir=str(start) if start.is_dir() else None)
        if paths:
            self.load_zips(list(paths))

    def on_zip_clear(self):
        self.zip_plan, self.zip_paths = [], []
        self._clear(self.zip_tree)
        self.zip_info.set("")
        self.refresh_buttons()

    def load_zips(self, paths):
        if self.busy:
            self.info("Espera un momento", "Hay una tarea en curso. Suelta el ZIP cuando termine.")
            return
        zips = [p for p in dict.fromkeys(str(Path(x)) for x in paths)
                if p.lower().endswith(".zip") and os.path.isfile(p)]
        if not zips:
            self.info("Sin ZIP", "No encontré archivos .zip en lo que elegiste.")
            return
        self.zip_paths = zips
        # texturas ya reducidas por esta herramienta: no cuentan como «distintas»
        reduced_owned = set()
        for d in dm.load_products().values():
            if d.get("texturas"):
                reduced_owned.update(f.lower() for f in d["archivos"])

        def work():
            plan, errors = [], []
            for path in zips:
                name = Path(path).name
                print(f"Analizando {name}...")
                try:
                    ents = dm.zip_entries(path)
                    meta = dm.zip_meta(path)
                    dims = dm.zip_texture_dims(path, ents)
                except Exception as e:  # noqa: BLE001
                    errors.append(f"{name}: {e}")
                    continue
                rows, entries = [], {}
                counts = {"new": 0, "same": 0, "diff": 0}
                for e in ents:
                    t = dm.target(self.lib, e["rel"])
                    if t is None:
                        continue
                    if dm.isfile(t):
                        try:
                            same = (os.stat(dm.lp(t)).st_size == e["size"]
                                    and crc32_file(t) == e["crc"])
                        except OSError:
                            same = False
                        if not same and e["rel"].lower() in reduced_owned and dm.is_texture(e["rel"]):
                            same = True
                        st = "same" if same else "diff"
                    else:
                        st = "new"
                    counts[st] += 1
                    rows.append((e["rel"], e["size"], st))
                    entries[e["rel"]] = e["entry"]
                plan.append({"path": path, "name": meta["nombre"] or Path(path).stem,
                             "meta": meta, "dims": dims, "rows": rows,
                             "entries": entries, "counts": counts})
            return plan, errors

        def done(res):
            plan, errors = res
            self.zip_plan = plan
            self.refresh_buttons()
            self._render_zip()
            if errors:
                self.info("Problemas con algunos ZIP", "\n".join(errors), "error")
        self.run_bg(work, done, "Analizando ZIP...")

    def _on_tex_choice(self):
        self._save_cfg(tex_max=self.tex_var.get())
        if self.zip_plan:
            self._render_zip()

    def _render_zip(self):
        """Dibuja la lista de ZIP con la estimación de texturas según la opción elegida."""
        plan = self.zip_plan
        limit = self.tex_var.get() if self.pillow else 0
        prods, tn, ts, td = [], 0, 0, 0
        t_n = t_old = t_new = 0
        for p in plan:
            c, meta = p["counts"], p["meta"]
            bits = [f"{c['new']} nuevos"]
            if c["same"]:
                bits.append(f"{c['same']} iguales")
            if c["diff"]:
                bits.append(f"{c['diff']} distintos")
            red, tex = set(), ""
            if limit:
                todo = {r[0] for r in p["rows"] if r[2] in ("new", "diff")}
                dims = [d for d in p["dims"] if d[0] in todo]
                n, old, new = dm.estimate_reduction(dims, limit)
                if n:
                    red = {d[0] for d in dims if max(d[1], d[2]) > limit}
                    tex = (f"Texturas: {n} se reducirán a máx. {limit} px "
                           f"({dm.human(old)} → ~{dm.human(new)})")
                    t_n, t_old, t_new = t_n + n, t_old + old, t_new + new
            pid = meta.get("producto_id")
            if pid and meta.get("parte") and meta["parte"] > 1:
                pid = f"{pid} (parte {meta['parte']})"
            m = {"nombre": p["name"], "zip": meta["zip_nombre"], "producto": pid,
                 "estado": "por instalar", "tex": tex}
            prods.append({"key": p["path"], "name": p["name"], "rows": p["rows"], "reduce": red,
                          "meta": m, "summary": " · ".join(bits)})
            tn, ts, td = tn + c["new"], ts + c["same"], td + c["diff"]
        self.fill_tree(self.zip_tree, prods, select_first=True)
        if not plan:
            self.zip_info.set("")
            return
        msg = f"{len(plan)} ZIP · {tn} archivos nuevos"
        if ts:
            msg += f" · {ts} ya existen iguales"
        if td:
            msg += f" · {td} existen distintos"
        if t_n:
            msg += (f"\nTexturas: {t_n} se reducirán a máx. {limit} px · "
                    f"{dm.human(t_old)} → ~{dm.human(t_new)}")
        self.zip_info.set(msg)

    def on_install(self):
        plan = [p for p in self.zip_plan if p["counts"]["new"] or p["counts"]["diff"]]
        if not plan:
            return
        n_new = sum(p["counts"]["new"] for p in plan)
        n_diff = sum(p["counts"]["diff"] for p in plan)
        max_side = (self.tex_var.get() or None) if self.pillow else None
        overwrite = False
        if n_diff:
            choice = self.choose(
                "Archivos que ya existen",
                f"{n_diff} archivos ya existen con contenido DIFERENTE.\n\n"
                "Sobrescribir: los originales se guardan en cuarentena, así que se pueden recuperar.\n"
                "Omitir: esos archivos se dejan como están.",
                [("Sobrescribir", "over"), ("Omitir", "skip"), ("Cancelar", None)], "warn", 1)
            if choice is None:
                return
            overwrite = choice == "over"
        todo = n_new + (n_diff if overwrite else 0)
        if todo == 0:
            self.info("Nada que instalar", "Solo había archivos distintos y elegiste omitirlos.")
            return
        if not n_diff and not self.confirm(
                "Instalar", f"Se instalarán {todo} archivos de {len(plan)} producto(s) "
                            "en tu librería.", "Instalar"):
            return

        def work():
            results, errors = [], []
            base = dm.load_baseline()
            for p in plan:
                rows = [r for r in p["rows"] if r[2] == "new" or (overwrite and r[2] == "diff")]
                diffs = [r[0] for r in rows if r[2] == "diff"]
                if diffs:
                    dm.quarantine(self.lib, diffs, "reemplazados_" + p["name"])
                items = [(r[0], p["entries"][r[0]]) for r in rows]
                try:
                    res = dm.install_entries(self.lib, p["path"], items, max_side)
                except Exception as e:  # noqa: BLE001
                    errors.append(f"{p['name']}: {type(e).__name__}: {e}")
                    continue
                for rel, err in res["errores"][:5]:
                    errors.append(f"{p['name']}: {rel}: {err}")
                if len(res["errores"]) > 5:
                    errors.append(f"{p['name']}: … y {len(res['errores']) - 5} errores más")
                written = res["escritos"]
                if not written:
                    continue
                meta = p["meta"]
                extra = {"zip": p["path"], "zip_nombre": meta["zip_nombre"],
                         "producto_id": meta["producto_id"], "parte": meta["parte"],
                         "global_id": meta["global_id"], "estado": "prueba",
                         "tamano": res["tam"]}
                if res["reducidas"]:
                    extra["texturas"] = {"max": max_side, "reducidas": res["reducidas"],
                                         "ahorro": res["ahorro"]}
                name = dm.save_product(p["name"], written, "ZIP: " + Path(p["path"]).name, extra)
                results.append((name, len(written), list(written), res))
                if base is not None:
                    for rel in written:
                        st = os.stat(dm.lp(dm.target(self.lib, rel)))
                        base[rel.lower()] = (rel, st.st_size, st.st_mtime_ns)
            if base is not None:
                dm.save_baseline(base)
            return results, errors

        def done(res):
            results, errors = res
            if errors:
                self.info("Errores durante la instalación", "\n".join(errors), "error")
            if results:
                note = f"Se instalaron {sum(r[1] for r in results)} archivos."
                saved = sum(r[3]["ahorro"] for r in results)
                if saved:
                    note += f" Texturas reducidas: ahorro de {dm.human(saved)}."
                if overwrite and n_diff:
                    note += " Los originales reemplazados están en cuarentena («reemplazados_…»)."
                entries = []
                for n, _c, rels, r in results:
                    ex = (f"Texturas: {r['reducidas']} reducidas a máx. {max_side} px "
                          f"(ahorro {dm.human(r['ahorro'])})") if r["reducidas"] else None
                    entries.append((n, rels, ex))
                LocationsWindow(self, entries, "Instalado: dónde encontrarlo", note)
            elif not errors:
                self.info("Instalación terminada", "No se instaló nada.")
            self.load_zips(self.zip_paths)
        self.run_bg(work, done, "Instalando...")

    def on_zip_remove(self):
        products = dm.load_products()
        targets, shared_total = [], 0
        for p in self.zip_plan:
            present = [r[0] for r in p["rows"] if r[2] in ("same", "diff")]
            zipset = {r[0].lower() for r in p["rows"]}
            same = {n for n, d in products.items()
                    if d["archivos"] and {f.lower() for f in d["archivos"]} <= zipset}
            ok, shared = dm.split_shared(present, products, same)
            shared_total += len(shared)
            if ok:
                targets.append((p["name"], ok))
        if not targets:
            self.info("Nada que quitar", "Ninguno de esos archivos se puede quitar "
                                         "(no están en la librería o son de otros productos).")
            return
        total = sum(len(o) for _n, o in targets)
        msg = f"Se moverán {total} archivos a cuarentena (se pueden restaurar)."
        if shared_total:
            msg += f"\n{shared_total} archivos son de otros productos registrados y se respetan."
        msg += "\nSi comparten archivos con productos sin registrar, también se irán."
        if not self.confirm("Quitar de la librería", msg, "Mover a cuarentena", "warn"):
            return
        if not self.daz_ok():
            return

        def work():
            moved_all, errors_all = [], []
            for name, ok in targets:
                _dest, moved, errors = dm.quarantine(self.lib, ok, name)
                dm.forget(moved)
                moved_all += moved
                errors_all += errors
            return moved_all, errors_all

        def done(res):
            moved, errors = res
            self._report_move(moved, errors, [f"{shared_total} archivos se respetaron "
                                              "(son de otros productos)."] if shared_total else [])
            self.load_zips(self.zip_paths)
        self.run_bg(work, done, "Moviendo archivos...")

    # ------------------------------------------------- pestaña: detección manual
    def on_base(self):
        if dm.BASELINE.exists():
            if not self.confirm(
                    "Actualizar base",
                    "Todo lo que hay ahora en la librería (incluido lo que no hayas revisado) "
                    "pasará a ser «lo que quiero conservar».", "Actualizar", "warn"):
                return

        def work():
            snap = dm.scan(self.lib)
            dm.save_baseline(snap)
            return len(snap)

        def done(n):
            self.pending = {}
            self._clear(self.new_tree)
            self.new_info.set(f"Base guardada con {n} archivos. Ya puedes instalar un asset a mano.")
            self.refresh_buttons()
        self.run_bg(work, done, "Escaneando la librería...")

    def on_detect(self):
        def work():
            base = dm.load_baseline()
            if base is None:
                return None
            cur = dm.scan(self.lib)
            new = sorted(v[0] for k, v in cur.items() if k not in base)
            changed = sorted(v[0] for k, v in cur.items()
                             if k in base and (base[k][1], base[k][2]) != (v[1], v[2]))
            gone = [k for k in base if k not in cur]
            sizes = {r: cur[r.lower()][1] for r in new}
            return {"base": base, "cur": cur, "new": new, "changed": changed,
                    "gone": gone, "sizes": sizes}

        def done(res):
            if res is None:
                self.info("Falta la base", "Primero pulsa «1. Crear / actualizar base».")
                return
            self.pending = res
            self.refresh_buttons()
            self._clear(self.new_tree)
            extra = ""
            if res["changed"]:
                extra += (f"  {len(res['changed'])} archivos existentes fueron sobrescritos "
                          f"(no se tocarán).")
            if res["gone"]:
                extra += f"  {len(res['gone'])} archivos de la base ya no existen."
            if not res["new"]:
                self.pending = {}
                self.refresh_buttons()
                self.new_info.set("No hay archivos nuevos respecto a la base." + extra)
                return
            total = sum(res["sizes"].values())
            self.new_info.set(f"{len(res['new'])} archivos nuevos ({dm.human(total)})." + extra)
            name = guess_name(res["new"]) or "Instalación detectada"
            rows = [(r, res["sizes"][r], "new") for r in res["new"]]
            self.fill_tree(self.new_tree, [{"key": "detectada", "name": name, "rows": rows,
                                            "summary": "pendiente de decidir",
                                            "meta": {"nombre": name,
                                                     "estado": "pendiente de decidir"}}],
                           select_first=True)
        self.run_bg(work, done, "Comparando con la base...")

    def _suggest_name(self):
        return guess_name(self.pending["new"]) or f"instalacion_{dm.stamp()}"

    def on_keep(self):
        p = self.pending
        if not p.get("new"):
            return
        name = self.ask_text("Conservar como producto",
                             f"Nombre para identificar estos {len(p['new'])} archivos:",
                             self._suggest_name())
        if name is None:
            return
        name = name.strip() or self._suggest_name()

        def work():
            saved = dm.save_product(name, p["new"], "instalación detectada")
            nb = {k: v for k, v in p["base"].items() if k in p["cur"]}
            for r in p["new"] + p["changed"]:
                nb[r.lower()] = p["cur"][r.lower()]
            dm.save_baseline(nb)
            return saved

        def done(saved):
            self.pending = {}
            self._clear(self.new_tree)
            self.new_info.set(f"Producto «{saved}» conservado y añadido a la base.")
            self.refresh_buttons()
        self.run_bg(work, done, "Guardando...")

    def on_discard(self):
        p = self.pending
        if not p.get("new"):
            return
        name = self.ask_text("Mandar a cuarentena",
                             f"Se moverán {len(p['new'])} archivos a cuarentena (podrás "
                             "restaurarlos). Nombre de la carpeta:", self._suggest_name())
        if name is None:
            return
        name = name.strip() or self._suggest_name()

        def work():
            dest, moved, errors = dm.quarantine(self.lib, p["new"], name)
            dm.forget(moved)
            return moved, errors

        def done(res):
            moved, errors = res
            self.pending = {}
            self._clear(self.new_tree)
            self.new_info.set(f"{len(moved)} archivos movidos a cuarentena.")
            self.refresh_buttons()
            self._report_move(moved, errors)
        self.run_bg(work, done, "Moviendo archivos...")

    # ---------------------------------------------------- pestaña: productos
    def refresh_products(self):
        sel = self.root_of(self.prod_tree)

        def work():
            out = []
            for name, d in sorted(dm.load_products().items()):
                rows, missing, total = [], 0, 0
                for rel in d["archivos"]:
                    t = dm.target(self.lib, rel)
                    try:
                        size = os.stat(dm.lp(t)).st_size if t else 0
                        st = "present" if t and dm.isfile(t) else "missing"
                    except OSError:
                        size, st = 0, "missing"
                    missing += st == "missing"
                    total += size
                    rows.append((rel, size, st))
                fecha, estado = d.get("fecha", ""), d.get("estado")
                tag = "product"
                if estado == "prueba":
                    dias = dm.days_since(fecha)
                    summ = f"en prueba · {fecha[:10]}" + (f" ({dias} d)" if dias else "")
                    tag = "prueba"
                elif estado == "conservado":
                    summ = f"conservado · {fecha[:10]}"
                else:
                    summ = fecha
                if missing:
                    summ += f" · {missing} faltan"
                tx = d.get("texturas")
                tex = (f"Texturas reducidas a máx. {tx['max']} px: {tx['reducidas']} archivos, "
                       f"ahorro {dm.human(tx['ahorro'])}") if tx else ""
                pid = d.get("producto_id")
                if pid and d.get("parte") and d["parte"] > 1:
                    pid = f"{pid} (parte {d['parte']})"
                meta = {"nombre": name, "zip": d.get("zip_nombre"), "producto": pid,
                        "fecha": fecha, "estado": {"prueba": "en prueba",
                                                   "conservado": "conservado"}.get(estado),
                        "tam": total, "tex": tex}
                out.append({"key": name, "name": name, "rows": rows, "summary": summ,
                            "tag": tag, "meta": meta})
            return out

        def done(prods):
            self.fill_tree(self.prod_tree, prods)
            if sel and self.prod_tree.exists(sel):
                self.prod_tree.selection_set(sel)
                self.prod_tree.focus(sel)
                self.prod_tree.event_generate("<<TreeviewSelect>>")
        self.run_bg(work, done, "Leyendo productos...")

    def on_prod_keep(self):
        name = self.root_of(self.prod_tree)
        d = dm.load_products().get(name) if name else None
        if d is None:
            self.info("Productos", "Elige un producto de la lista.")
            return
        if d.get("estado") == "conservado":
            self.info("Productos", f"«{name}» ya está conservado.")
            return
        dm.update_product(name, estado="conservado",
                          conservado=datetime.now().strftime("%Y-%m-%d %H:%M"))
        self.refresh_products()

    def on_prod_remove(self):
        name = self.root_of(self.prod_tree)
        if name is None:
            self.info("Productos", "Elige un producto de la lista.")
            return
        products = dm.load_products()
        if name not in products:
            self.refresh_products()
            return
        ok, shared = dm.split_shared(products[name]["archivos"], products, {name})
        existing = [r for r in ok if dm.exists_rel(self.lib, r)]
        if not existing:
            self.info("Productos", "No quedan archivos de este producto en la librería.")
            return
        ex = set(existing)
        notes, detail = [], []
        msg = f"Se moverán {len(existing)} archivos de «{name}» a cuarentena."
        gone = [r for r in ok if r not in ex]
        if gone:
            notes.append(f"{len(gone)} archivos del producto ya no estaban en la librería.")
            detail += [f"YA NO ESTABA  {r}" for r in gone]
        if shared:
            owners = sorted({o for v in shared.values() for o in v})
            msg += f"\n{len(shared)} archivos también son de otros productos y se respetan."
            notes.append(f"{len(shared)} archivos se respetaron porque también son de: "
                         f"{', '.join(owners)}.")
            detail += [f"RESPETADO (de {', '.join(o)})  {r}" for r, o in shared.items()]
        views = dm.daz_view(existing)
        if views:
            msg += "\n\nEn Daz Studio:\n" + "\n".join(
                "  " + dm.daz_path(self.lib.name, v["ruta"]) for v in views[:4])
        if not self.confirm("Desinstalar", msg, "Desinstalar", "warn"):
            return
        if not self.daz_ok():
            return

        def work():
            dest, moved, errors = dm.quarantine(self.lib, existing, name)
            dm.forget(moved)
            return moved, errors

        def done(res):
            moved, errors = res
            self._report_move(moved, errors, notes, detail)
            self.refresh_products()
        self.run_bg(work, done, "Moviendo archivos...")

    def on_prod_where(self):
        name = self.root_of(self.prod_tree)
        rels = getattr(self.prod_tree, "_rels", {}).get(name) if name else None
        if not rels:
            self.info("Productos", "Elige un producto de la lista.")
            return
        LocationsWindow(self, [(name, rels, None)], f"Dónde está: {name}")

    def on_prod_reduce(self):
        name = self.root_of(self.prod_tree)
        rels = getattr(self.prod_tree, "_rels", {}).get(name) if name else None
        if not rels:
            self.info("Productos", "Elige un producto de la lista.")
            return
        limit = self.choose("Reducir texturas",
                            f"Tamaño máximo para las texturas de «{name}».\n"
                            "Se comprimen en su sitio, sin respaldo (puedes volver a sacarlas "
                            "del ZIP con «Restaurar texturas»).",
                            [("2048 px", 2048), ("1024 px", 1024), ("Cancelar", None)], "ask", 0)
        if limit is None:
            return

        def done(res):
            big = res["grandes"]
            if not big:
                self.info("Reducir texturas",
                          f"Ninguna textura de este producto supera {limit} px "
                          f"({res['total']} revisadas).")
                return
            old = sum(b["tam"] for b in big)
            new = sum(b["nuevo"] for b in big)
            if self.confirm("Reducir texturas",
                            f"{len(big)} de {res['total']} texturas superan {limit} px.\n"
                            f"{dm.human(old)} → ~{dm.human(new)} "
                            f"(ahorro ~{dm.human(old - new)}).\n\nSin respaldo. ¿Continuar?",
                            "Reducir", "warn") and self.daz_ok():
                self._tex_compress([b["rel"] for b in big], limit)
        self.run_bg(lambda: dm.scan_textures(self.lib, limit, only=rels), done,
                    "Revisando texturas...")

    def on_prod_restore(self):
        name = self.root_of(self.prod_tree)
        d = dm.load_products().get(name) if name else None
        if d is None:
            self.info("Productos", "Elige un producto de la lista.")
            return
        if not d.get("zip"):
            self.info("Restaurar texturas",
                      "Este producto no viene de un ZIP instalado con esta herramienta: "
                      "no hay de dónde restaurar.", "warn")
            return
        if not d.get("texturas"):
            self.info("Restaurar texturas",
                      "No hay texturas reducidas registradas para este producto.")
            return
        if not os.path.isfile(d["zip"]):
            self.info("Restaurar texturas",
                      f"No puedo restaurar: el ZIP original ya no está en:\n{d['zip']}", "warn")
            return
        if not self.confirm("Restaurar texturas",
                            f"Se volverán a extraer del ZIP las texturas originales de «{name}».\n"
                            "Ocuparán más espacio otra vez.", "Restaurar"):
            return
        if not self.daz_ok():
            return

        def done(res):
            if res is None:
                self.info("Restaurar texturas", "No se encontró el ZIP original.", "warn")
                return
            n, errs = res
            msg = f"Se restauraron {n} texturas a su tamaño original."
            if errs:
                msg += f"\n{len(errs)} no se pudieron restaurar (¿en uso?). Ejemplo: {errs[0][0]}"
            self.info("Restaurar texturas", msg, "warn" if errs else "info")
            self.refresh_products()
        self.run_bg(lambda: dm.restore_textures(self.lib, d), done, "Restaurando texturas...")

    def _tex_compress(self, rels, limit, after=None):
        """Reduce texturas con barra de estado y botón Cancelar."""
        self.cancel_ev = ev = threading.Event()

        def done(res):
            lines = [f"Se redujeron {res['hechas']} texturas · ahorro {dm.human(res['ahorro'])}."]
            if res["cancelado"]:
                lines.append("Cancelaste a mitad: lo ya reducido se queda así; el resto sigue igual.")
            if res["errores"]:
                lines.append(f"{len(res['errores'])} no se pudieron reducir (¿en uso?). "
                             f"Ejemplo: {res['errores'][0][0]}")
            self.info("Texturas", "\n".join(lines), "warn" if res["errores"] else "info")
            if after:
                after(res)
            if self.nb.index(self.nb.select()) == 2:
                self.refresh_products()
        self.run_bg(lambda: dm.compress_textures(self.lib, rels, limit, cancel=ev), done,
                    "Reduciendo texturas...")
        self.cancel_btn.pack(side="right", padx=(0, 10))

    # ----------------------------------------------------- pestaña: texturas
    def _tex_limit_changed(self):
        self._save_cfg(tex_scan=self.scan_var.get())
        self.tex_found = None
        self._clear(self.tex_tree)
        self.tex_info.set("")
        self.refresh_buttons()

    def on_tex_scan(self):
        limit = self.scan_var.get()

        def done(res):
            big = res["grandes"]
            self.tex_found = dict(res, limit=limit)
            self.refresh_buttons()
            if not big:
                self._clear(self.tex_tree)
                self.tex_info.set(f"Ninguna de las {res['total']} texturas supera {limit} px. "
                                  "No hay nada que reducir.")
                return
            groups = {}
            for b in big:
                m = max(b["w"], b["h"])
                key = (0, "Más de 4096 px (8K o más)") if m > 4096 else \
                      (1, "De 2049 a 4096 px (4K)") if m > 2048 else (2, "De 1025 a 2048 px (2K)")
                groups.setdefault(key, []).append(b)
            prods = []
            for key in sorted(groups):
                items = groups[key]
                old, new = sum(i["tam"] for i in items), sum(i["nuevo"] for i in items)
                rows = [(i["rel"], i["tam"], "reducir", f"{i['w']}×{i['h']} → ~{dm.human(i['nuevo'])}")
                        for i in items]
                prods.append({"key": key[1], "name": key[1], "rows": rows,
                              "summary": f"ahorro ~{dm.human(old - new)}"})
            self.fill_tree(self.tex_tree, prods)
            old, new = sum(b["tam"] for b in big), sum(b["nuevo"] for b in big)
            self.tex_info.set(f"{len(big)} de {res['total']} texturas superan {limit} px · "
                              f"{dm.human(old)} → ~{dm.human(new)} (ahorro ~{dm.human(old - new)})")
        self.run_bg(lambda: dm.scan_textures(self.lib, limit), done, "Escaneando texturas...")

    def on_tex_reduce(self):
        f = self.tex_found
        if not f or not f["grandes"]:
            return
        big, limit = f["grandes"], f["limit"]
        old, new = sum(b["tam"] for b in big), sum(b["nuevo"] for b in big)
        if not self.confirm("Reducir texturas",
                            f"Se comprimirán {len(big)} texturas a máx. {limit} px EN SU SITIO, "
                            f"sin respaldo.\n{dm.human(old)} → ~{dm.human(new)}.\n\n"
                            "Si lo necesitas, «Restaurar texturas» las vuelve a sacar del ZIP.",
                            "Reducir", "warn"):
            return
        if not self.daz_ok():
            return

        def after(_res):
            self.tex_found = None
            self._clear(self.tex_tree)
            self.tex_info.set("Hecho. Vuelve a escanear para comprobar el resultado.")
            self.refresh_buttons()
        self._tex_compress([b["rel"] for b in big], limit, after)

    def on_prod_verify(self):
        name = self.root_of(self.prod_tree)
        products = dm.load_products()
        if name is None or name not in products:
            self.info("Productos", "Elige un producto de la lista.")
            return
        res = dm.leftovers(self.lib, products[name]["archivos"], products, {name})
        quedan, comp = res["quedan"], res["compartidos"]
        lines = [f"«{name}»: {len(products[name]['archivos'])} archivos registrados."]
        if quedan:
            lines.append(f"{len(quedan)} siguen en tu librería (se quitan con «Desinstalar»).")
        if comp:
            lines.append(f"{len(comp)} son compartidos con otros productos y se respetan.")
        if not quedan and not comp:
            lines.append("Ya no queda ninguno en tu librería.")
        lines.append("\nSi el asset sigue apareciendo en Daz Studio, usa «Buscar archivos…» con su "
                     "nombre: encuentra archivos que no estaban registrados. Si solo ves el icono, "
                     "es la base Smart Content de Daz (Content DB Editor).")
        try:
            rep = dm.DATA_DIR / "ultimo_informe.txt"
            rep.write_text("\n".join([f"Verificación de {name}"] + [f"QUEDA  {r}" for r in quedan] +
                                     [f"COMPARTIDO  {r}  <- {', '.join(o)}" for r, o in comp.items()]),
                           encoding="utf-8")
        except OSError:
            pass
        self.info("Verificar restos", "\n".join(lines), "warn" if quedan else "info")

    def on_search(self):
        kw = self.ask_text("Buscar archivos en la librería",
                           "Escribe parte del nombre del asset (o su número de producto). Se buscan "
                           "todos los archivos cuya ruta lo contenga:", "")
        if kw is None:
            return
        kw = kw.strip()
        if len(kw) < 3:
            self.info("Buscar", "Escribe al menos 3 letras.")
            return

        def work():
            rows = []
            for r in dm.search_files(self.lib, kw):
                try:
                    size = os.stat(dm.lp(self.lib / r)).st_size
                except OSError:
                    size = 0
                rows.append((r, size, "present"))
            return rows

        def done(rows):
            if not rows:
                self.info("Buscar", f"No hay archivos con «{kw}» en su ruta.")
            else:
                self.show_search(kw, rows)
        self.run_bg(work, done, "Buscando...")

    def show_search(self, kw, rows):
        win = tk.Toplevel(self)
        win.configure(bg=BG)
        win.title(f"Resultados: {kw}")
        win.geometry("960x600")
        win.transient(self)
        box = ttk.Frame(win, padding=16)
        box.pack(fill="both", expand=True)
        ttk.Label(box, text=f"{len(rows)} archivos contienen «{kw}» en su ruta.",
                  style="Info.TLabel").pack(anchor="w", pady=(0, 8))
        frame, tree = self.make_tree(box)
        frame.pack(fill="both", expand=True)
        self.fill_tree(tree, [{"key": "res", "name": f"Resultados para «{kw}»", "rows": rows,
                               "summary": ""}])
        LocPanel(box, self, tree).pack(fill="x", pady=(8, 0))
        row = ttk.Frame(box)
        row.pack(fill="x", pady=(12, 0))

        def move():
            if not self.confirm("Mover a cuarentena",
                                f"Se moverán {len(rows)} archivos a cuarentena (se pueden restaurar).",
                                "Mover", "warn") or not self.daz_ok():
                return
            rels = [r[0] for r in rows]
            win.destroy()

            def work():
                _dest, moved, errors = dm.quarantine(self.lib, rels, "busqueda_" + kw)
                dm.forget(moved)
                return moved, errors
            self.run_bg(work, lambda res: self._report_move(*res), "Moviendo archivos...")
        ttk.Button(row, text="Mover todo a cuarentena…", style="Danger.TButton",
                   command=move).pack(side="left")
        ttk.Button(row, text="Cerrar", command=win.destroy).pack(side="right")

    def on_clean_empty(self):
        def work():
            return dm.pending_empty_dirs(self.lib)

        def done(dirs):
            if not dirs:
                self.info("Carpetas vacías",
                          "No hay carpetas pendientes.\n\nAl desinstalar, las carpetas que quedan "
                          "vacías ya se borran solas. Aquí solo aparecen las que no se pudieron "
                          "borrar en su momento (archivos en uso) y ya están vacías. Las carpetas "
                          "vacías que ya existían antes nunca se tocan.")
                return
            ej = "\n".join("  " + os.path.relpath(d, self.lib).replace("\\", "/") for d in dirs[:10])
            more = f"\n  … y {len(dirs) - 10} más" if len(dirs) > 10 else ""
            if self.confirm("Carpetas vacías",
                            f"{len(dirs)} carpetas que esta herramienta dejó pendientes ya están "
                            f"vacías:\n\n{ej}{more}", "Borrarlas", "warn"):
                n = dm.remove_pending_dirs(self.lib, dirs)
                self.info("Listo", f"Se borraron {n} carpetas vacías.")
        self.run_bg(work, done, "Buscando carpetas vacías...")

    # --------------------------------------------------- pestaña: cuarentena
    def refresh_quarantine(self):
        dq = self._cfg_int("dias_cuarentena", 30)

        def work():
            out, total = [], 0
            folders = sorted((p for p in dm.QUARANTINE.iterdir() if p.is_dir()), reverse=True)
            for f in folders:
                rows, size_sum = [], 0
                top = dm.lp(f)
                for root, _d, files in os.walk(top):
                    for fn in files:
                        full = os.path.join(root, fn)
                        try:
                            size = os.stat(full).st_size
                        except OSError:
                            size = 0
                        size_sum += size
                        rows.append((os.path.relpath(full, top).replace("\\", "/"), size, "present"))
                dias = dm.quarantine_age(f)
                when = "hoy" if dias == 0 else "hace 1 día" if dias == 1 else f"hace {dias} días"
                out.append({"key": f.name, "name": f.name, "rows": rows,
                            "summary": when, "dias": dias, "tag": "prueba" if dias >= dq else "product"})
                total += size_sum
            return out, total

        def done(res):
            prods, total = res
            self.fill_tree(self.q_tree, prods)
            if not prods:
                self.q_info.set("La cuarentena está vacía.")
                return
            old = sum(1 for p in prods if p["dias"] >= dq)
            msg = f"{len(prods)} carpetas · {dm.human(total)} en total"
            if old:
                msg += f" · {old} con {dq} días o más (en amarillo)"
            self.q_info.set(msg)
        self.run_bg(work, done, "Leyendo cuarentena...")

    def on_q_purge(self):
        dq = self._cfg_int("dias_cuarentena", 30)
        txt = self.ask_text("Vaciar cuarentena antigua",
                            "Se eliminarán DEFINITIVAMENTE las carpetas de cuarentena con al menos "
                            "estos días de antigüedad:", str(dq))
        if txt is None:
            return
        try:
            days = int(txt.strip())
            if days < 0:
                raise ValueError
        except ValueError:
            self.info("Vaciar antiguas", "Escribe un número de días (por ejemplo 30).", "warn")
            return

        def done(old):
            if not old:
                self.info("Vaciar antiguas", f"No hay carpetas con {days} días o más.")
                return
            total = sum(q["tam"] for q in old)
            if self.choose("Vaciar antiguas",
                           f"{len(old)} carpeta(s) con {days} días o más ({dm.human(total)}) "
                           "se eliminarán para siempre. No se puede deshacer.",
                           [("Eliminar", True), ("Cancelar", False)], "error", 1) is True:
                self._purge_quarantine(days)
        self.run_bg(lambda: [q for q in dm.quarantine_info() if q["dias"] >= days], done,
                    "Calculando...")

    def on_q_restore(self):
        key = self.root_of(self.q_tree)
        if key is None:
            self.info("Cuarentena", "Elige una carpeta de la lista.")
            return
        folder = dm.QUARANTINE / key

        def work():
            return dm.restore_quarantine(self.lib, folder)

        def done(res):
            restored, skipped, errors = res
            msg = f"Se restauraron {len(restored)} archivos."
            if skipped:
                msg += f"\n{len(skipped)} ya existían en la librería y se dejaron en cuarentena."
            if errors:
                msg += f"\n{len(errors)} no se pudieron restaurar (¿en uso?)."
            msg += "\n\nTip: usa «Detección manual» para volver a registrarlos como producto."
            self.info("Restaurado", msg)
            self.refresh_quarantine()
        self.run_bg(work, done, "Restaurando...")

    def on_q_delete(self):
        key = self.root_of(self.q_tree)
        if key is None:
            self.info("Cuarentena", "Elige una carpeta de la lista.")
            return
        if not self.confirm("Eliminar definitivamente",
                            f"Se borrará para siempre:\n{key}\n\nEsto NO se puede deshacer.",
                            "Eliminar", "error"):
            return
        folder = dm.QUARANTINE / key

        def work():
            shutil.rmtree(dm.lp(folder), ignore_errors=True)

        def done(_res):
            self.refresh_quarantine()
        self.run_bg(work, done, "Eliminando...")


def main():
    try:
        App().mainloop()
    except Exception:  # noqa: BLE001
        log_error(traceback.format_exc())
        raise


if __name__ == "__main__":
    main()
