#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Interfaz PySide6 de Daz Manager.

Migración de la GUI Tkinter original. Conserva los cinco flujos principales:
instalación ZIP, detección manual, productos, cuarentena y texturas.
La lógica de archivos sigue en core.manager.
"""
from __future__ import annotations

import html
import json
import os
import shutil
import stat
import subprocess
import sys
import threading
import traceback
import zlib
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

from PySide6.QtCore import QByteArray, QEvent, QObject, QRunnable, QThreadPool, Qt, QTimer, Signal, QSize, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QBrush, QImageReader, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QSplitter,
    QTabWidget,
    QTextBrowser,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
    QStyleFactory,
)

from core import manager as dm


# Paleta Catppuccin Mocha.
BG = "#1e1e2e"
DARK = "#181825"
LINE = "#313244"
FG = "#cdd6f4"
COMMENT = "#a6adc8"
CYAN = "#89dceb"
GREEN = "#a6e3a1"
ORANGE = "#fab387"
PINK = "#f5c2e7"
PURPLE = "#cba6f7"
RED = "#f38ba8"
YELLOW = "#f9e2af"
FONT_FAMILY = "Consolas"

# Iconos Lucide Outline embebidos: no requieren descargas ni archivos externos.
LUCIDE_TAB_ICONS = {
    "Instalar ZIP": "package-open",
    "Detección manual": "scan-search",
    "Productos": "boxes",
    "Cuarentena": "archive",
    "Texturas": "image",
}
LUCIDE_ICON_PATHS = {
    "package-open": (
        '<path d="M12 22v-9" />'
        '<path d="M15.17 2.21a1.67 1.67 0 0 1 1.63 0L21 4.57a1.93 1.93 0 0 1 0 3.36L8.82 14.79a1.66 1.66 0 0 1-1.64 0L3 12.43a1.93 1.93 0 0 1 0-3.36z" />'
        '<path d="M20 13v3.87a2.06 2.06 0 0 1-1.11 1.83l-6 3.08a1.93 1.93 0 0 1-1.78 0l-6-3.08A2.06 2.06 0 0 1 4 16.87V13" />'
        '<path d="M21 12.43a1.93 1.93 0 0 0 0-3.36L8.83 2.2a1.64 1.64 0 0 0-1.63 0L3 4.57a1.93 1.93 0 0 0 0 3.36l12.18 6.86a1.64 1.64 0 0 0 1.63 0z" />'
    ),
    "scan-search": (
        '<path d="M3 7V5a2 2 0 0 1 2-2h2" />'
        '<path d="M17 3h2a2 2 0 0 1 2 2v2" />'
        '<path d="M21 17v2a2 2 0 0 1-2 2h-2" />'
        '<path d="M7 21H5a2 2 0 0 1-2-2v-2" />'
        '<circle cx="12" cy="12" r="3" />'
        '<path d="m16 16-1.9-1.9" />'
    ),
    "boxes": (
        '<path d="M2.97 12.92A2 2 0 0 0 2 14.63v3.24a2 2 0 0 0 .97 1.71l3 1.8a2 2 0 0 0 2.06 0L12 19v-5.5l-5-3z" />'
        '<path d="m7 16.5-4.74-2.85" />'
        '<path d="m7 16.5 5-3" />'
        '<path d="M7 16.5v5.17" />'
        '<path d="M12 13.5V19l3.97 2.38a2 2 0 0 0 2.06 0l3-1.8a2 2 0 0 0 .97-1.71v-3.24a2 2 0 0 0-.97-1.71L17 10.5z" />'
        '<path d="m17 16.5-5-3" />'
        '<path d="m17 16.5 4.74-2.85" />'
        '<path d="M17 16.5v5.17" />'
        '<path d="M7.97 4.42A2 2 0 0 0 7 6.13v4.37l5 3 5-3V6.13a2 2 0 0 0-.97-1.71l-3-1.8a2 2 0 0 0-2.06 0z" />'
        '<path d="M12 8 7.26 5.15" />'
        '<path d="m12 8 4.74-2.85" />'
        '<path d="M12 13.5V8" />'
    ),
    "archive": (
        '<rect width="20" height="5" x="2" y="3" rx="1" />'
        '<path d="M4 8v11a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8" />'
        '<path d="M10 12h4" />'
    ),
    "image": (
        '<rect width="18" height="18" x="3" y="3" rx="2" ry="2" />'
        '<circle cx="9" cy="9" r="2" />'
        '<path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21" />'
    ),
}
_LUCIDE_ICON_CACHE: dict[tuple[str, str, int], QIcon] = {}


def _lucide_icon(name: str, color: str, size: int = 20) -> QIcon:
    """Renderiza un icono Lucide monocromo a QIcon para las pestañas."""
    key = (name, color, size)
    cached = _LUCIDE_ICON_CACHE.get(key)
    if cached is not None:
        return cached

    paths = LUCIDE_ICON_PATHS.get(name)
    if paths is None:
        return QIcon()
    markup = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round">{paths}</svg>'
    )
    renderer = QSvgRenderer(QByteArray(markup.encode("utf-8")))
    if not renderer.isValid():
        return QIcon()
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    icon = QIcon(pixmap)
    _LUCIDE_ICON_CACHE[key] = icon
    return icon

MAX_TREE_FILES = 3000
DEFAULT_LIBRARY = Path(r"C:\Users\Public\Documents\My DAZ 3D Library")

STATE_TEXT = {
    "new": "nuevo",
    "same": "ya existe (igual)",
    "diff": "existe (distinto)",
    "present": "",
    "missing": "no está en la librería",
    "reducir": "se reducirá",
}
STATE_COLORS = {
    "product": CYAN,
    "prueba": YELLOW,
    "dir": PURPLE,
    "new": GREEN,
    "same": COMMENT,
    "diff": ORANGE,
    "missing": RED,
    "present": FG,
    "reducir": ORANGE,
}


def crc32_file(path: Path | str) -> int:
    crc = 0
    with open(dm.lp(path), "rb") as stream:
        while True:
            chunk = stream.read(1 << 20)
            if not chunk:
                break
            crc = zlib.crc32(chunk, crc)
    return crc & 0xFFFFFFFF


def _file_signature(file_stat: os.stat_result) -> tuple[int, int, int, int, int]:
    """Firma de archivo para invalidar el CRC cache cuando cambia el archivo."""
    return (
        int(file_stat.st_size),
        int(file_stat.st_mtime_ns),
        int(getattr(file_stat, "st_ctime_ns", 0)),
        int(getattr(file_stat, "st_dev", 0)),
        int(getattr(file_stat, "st_ino", 0)),
    )


def _load_crc_cache() -> dict[str, list[int]]:
    """Carga CRC previamente calculados; los datos se validan contra stat antes de usarlos."""
    path = dm.DATA_DIR / "crc_cache.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = data.get("files", {}) if isinstance(data, dict) else {}
        return {
            str(key): [int(value) for value in record]
            for key, record in entries.items()
            if isinstance(record, list) and len(record) == 6
        }
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def _cached_crc32_file(
    path: Path | str,
    file_stat: os.stat_result,
    cache: dict[str, list[int]],
    dirty: set[str],
) -> int:
    """Reutiliza el CRC si identidad, tamaño y marcas temporales no han cambiado."""
    normalized = os.path.normcase(os.path.abspath(str(dm.lp(path))))
    signature = _file_signature(file_stat)
    cached = cache.get(normalized)
    if cached is not None and tuple(cached[:5]) == signature:
        return cached[5]

    crc = crc32_file(path)
    try:
        current_stat = os.stat(dm.lp(path))
    except OSError:
        return crc
    if _file_signature(current_stat) == signature:
        cache[normalized] = [*signature, crc]
        dirty.add(normalized)
    return crc


def _save_crc_cache(cache: dict[str, list[int]]) -> None:
    """Guarda la caché de forma atómica; un fallo aquí no interrumpe el análisis."""
    path = dm.DATA_DIR / "crc_cache.json"
    temporary = path.with_name(path.name + ".tmp")
    try:
        dm.ensure_dirs()
        temporary.write_text(
            json.dumps({"version": 1, "files": cache}, separators=(",", ":")),
            encoding="utf-8",
        )
        os.replace(dm.lp(temporary), dm.lp(path))
    except OSError:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def guess_name(rels: list[str], library: Optional[Path] = None) -> Optional[str]:
    """Obtiene el nombre comercial desde Runtime/Support/*.dsx cuando existe."""
    for rel in sorted(rels, key=str.casefold):
        parts = rel.replace("\\", "/").split("/")
        if (
            len(parts) < 3
            or parts[0].casefold() != "runtime"
            or parts[1].casefold() != "support"
            or not parts[-1].casefold().endswith(".dsx")
        ):
            continue
        raw = b""
        if library is not None:
            path = Path(library).joinpath(*parts)
            try:
                if path.is_file() and path.stat().st_size <= dm.MAX_DSX_BYTES:
                    raw = path.read_bytes()
            except OSError:
                pass
        name = dm.dsx_product_name(raw, parts[-1])
        if name:
            return name
    return None


def open_in_explorer(path: Path | str, select: bool = False) -> None:
    """Abre una carpeta o selecciona un archivo en el Explorador de Windows."""
    target = os.path.normpath(str(path))
    try:
        if os.name == "nt":
            if select:
                subprocess.Popen(["explorer", "/select,", target])
            else:
                os.startfile(target)  # type: ignore[attr-defined]
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(target))
    except Exception:
        pass


class WorkerSignals(QObject):
    finished = Signal(object, object)


class Worker(QRunnable):
    """Ejecuta una tarea Python fuera del hilo de la interfaz."""

    def __init__(self, work: Callable[[], Any]) -> None:
        super().__init__()
        self.work = work
        self.signals = WorkerSignals()

    def run(self) -> None:
        try:
            self.signals.finished.emit(self.work(), None)
        except Exception as exc:
            self.signals.finished.emit(None, (exc, traceback.format_exc()))


class DropZone(QFrame):
    """Zona de arrastrar/soltar ZIP con interacción visual sencilla."""

    files_dropped = Signal(list)
    clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(82)
        self.setObjectName("DropZone")
        self._active = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(4)
        self.title = QLabel("Arrastra aquí tus ZIP")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setStyleSheet("font-size: 12pt; font-weight: 600;")
        self.subtitle = QLabel("o pulsa aquí para elegir uno o varios archivos")
        self.subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.subtitle.setStyleSheet(f"color: {COMMENT}; font-size: 9pt;")
        layout.addWidget(self.title)
        layout.addWidget(self.subtitle)
        self._apply_style()

    def _apply_style(self) -> None:
        color = GREEN if self._active else PURPLE
        self.setStyleSheet(
            f"QFrame#DropZone {{ background: {DARK}; border: 2px dashed {color}; }}"
            f"QFrame#DropZone QLabel {{ color: {FG if not self._active else GREEN}; }}"
        )

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            if any(url.isLocalFile() and url.toLocalFile().lower().endswith(".zip") for url in urls):
                self._active = True
                self._apply_style()
                event.acceptProposedAction()
                return
        event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self._active = False
        self._apply_style()
        event.accept()

    def dropEvent(self, event) -> None:
        self._active = False
        self._apply_style()
        paths = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile() and url.toLocalFile().lower().endswith(".zip")
        ]
        if paths:
            self.files_dropped.emit(paths)
            event.acceptProposedAction()
        else:
            event.ignore()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
        else:
            super().mouseReleaseEvent(event)


class InteractiveButton(QPushButton):
    """Botón con cursor contextual: mano al poder pulsarse, flecha si está desactivado."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def event(self, event) -> bool:
        event_type = event.type()
        if event_type == QEvent.Type.Enter:
            self.setCursor(
                Qt.CursorShape.PointingHandCursor
                if self.isEnabled()
                else Qt.CursorShape.ArrowCursor
            )
        elif event_type == QEvent.Type.Leave:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        elif event_type == QEvent.Type.EnabledChange and self.underMouse():
            self.setCursor(
                Qt.CursorShape.PointingHandCursor
                if self.isEnabled()
                else Qt.CursorShape.ArrowCursor
            )
        return super().event(event)


class LocationsDialog(QDialog):
    """Resumen de instalación y rutas equivalentes en Content Library."""

    def __init__(
        self,
        parent: "DazManagerWindow",
        products: list[tuple[str, list[str], Optional[str]]],
        title: str = "Instalado",
        note: str = "",
    ) -> None:
        super().__init__(parent)
        self.app = parent
        self.first_path: Optional[Path] = None
        self.setWindowTitle(title)
        self.setMinimumSize(650, 420)
        self.resize(760, 540)
        self.setModal(True)

        layout = QVBoxLayout(self)
        heading = QLabel(title)
        heading.setObjectName("DialogTitle")
        layout.addWidget(heading)
        if note:
            note_label = QLabel(note)
            note_label.setWordWrap(True)
            note_label.setStyleSheet(f"color: {YELLOW};")
            layout.addWidget(note_label)

        browser = QTextBrowser()
        browser.setOpenExternalLinks(False)
        browser.setStyleSheet(
            f"QTextBrowser {{ background: {DARK}; color: {FG}; border: 0; padding: 10px; }}"
        )
        chunks = []
        lib_name = parent.lib.name if parent.lib else "My Library"
        for name, rels, extra in products:
            chunks.append(f'<p style="color:{CYAN};font-weight:bold;font-size:11pt;">{html.escape(name)}</p>')
            if extra:
                chunks.append(f'<p style="color:{YELLOW};">{html.escape(extra)}</p>')
            chunks.append(f'<p style="color:{COMMENT};">Búscalo en Daz Studio, pestaña Content Library:</p>')
            views = dm.daz_view(rels)
            for view in views[:6]:
                path_text = dm.daz_path(lib_name, view["ruta"])
                chunks.append(f'<p style="color:{GREEN};margin-left:12px;">{html.escape(path_text)}</p>')
                if view["items"]:
                    text = ", ".join(view["items"])
                    if view["mas"]:
                        text += f" (+{view['mas']} más)"
                    chunks.append(f'<p style="margin-left:12px;">Verás: {html.escape(text)}</p>')
                if view["subs"]:
                    chunks.append(
                        f'<p style="color:{COMMENT};margin-left:12px;">Subcarpetas: '
                        f'{html.escape(", ".join(view["subs"]))}</p>'
                    )
            if not views:
                chunks.append(
                    f'<p style="color:{YELLOW};">No aparece como ítem: son archivos de soporte '
                    '(por ejemplo morphs, que se usan desde Parameters).</p>'
                )
            if self.first_path is None and rels:
                loc = "/".join(views[0]["ruta"]) if views else dm.product_locations(rels)[0][0]
                self.first_path = (parent.lib / loc) if loc else parent.lib
        browser.setHtml("".join(chunks))
        layout.addWidget(browser, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        open_button = InteractiveButton("Abrir en el Explorador")
        open_button.clicked.connect(self._open_first)
        open_button.setEnabled(self.first_path is not None)
        close_button = InteractiveButton("Cerrar")
        close_button.setObjectName("AccentButton")
        close_button.clicked.connect(self.accept)
        buttons.addWidget(open_button)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

    def _open_first(self) -> None:
        if self.first_path is not None:
            path = self.first_path
            if not path.exists():
                while not path.exists() and path != path.parent:
                    path = path.parent
            open_in_explorer(path)


class SearchResultsDialog(QDialog):
    """Resultados de búsqueda y acción opcional de cuarentena."""

    def __init__(self, parent: "DazManagerWindow", keyword: str, rows: list[tuple]) -> None:
        super().__init__(parent)
        self.app = parent
        self.keyword = keyword
        self.rows = rows
        self.setWindowTitle(f"Resultados: {keyword}")
        self.resize(850, 560)
        layout = QVBoxLayout(self)
        label = QLabel(f"{len(rows)} archivos contienen «{keyword}» en su ruta.")
        label.setObjectName("InfoLabel")
        layout.addWidget(label)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels(["Archivo / ruta", "Archivos", "Tamaño", "Estado"])
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(True)
        root = QTreeWidgetItem([f"Resultados para «{keyword}»", str(len(rows)), "", ""])
        root.setData(0, Qt.ItemDataRole.UserRole, "search-results")
        self.tree.addTopLevelItem(root)
        for rel, size, state in rows[:MAX_TREE_FILES]:
            item = QTreeWidgetItem([rel, "", dm.human(size), STATE_TEXT.get(state, "")])
            item.setData(0, Qt.ItemDataRole.UserRole, {"kind": "file", "rel": rel})
            item.setForeground(0, QBrush(QColor(STATE_COLORS.get(state, FG))))
            root.addChild(item)
        root.setExpanded(True)
        layout.addWidget(self.tree, 1)

        footer = QHBoxLayout()
        move_button = InteractiveButton("Mover todo a cuarentena…")
        move_button.setObjectName("DangerButton")
        move_button.clicked.connect(self._move_all)
        close_button = InteractiveButton("Cerrar")
        close_button.clicked.connect(self.accept)
        footer.addWidget(move_button)
        footer.addStretch(1)
        footer.addWidget(close_button)
        layout.addLayout(footer)

    def _move_all(self) -> None:
        if not self.app.confirm(
            "Mover a cuarentena",
            f"Se moverán {len(self.rows)} archivos a cuarentena. Podrás restaurarlos después.",
            "Mover",
            "warn",
        ):
            return
        if not self.app.daz_ok():
            return
        rels = [row[0] for row in self.rows]
        self.accept()

        def work():
            _dest, moved, errors = dm.quarantine(
                self.app.lib, rels, "busqueda_" + self.keyword
            )
            dm.forget(moved)
            return moved, errors

        self.app.run_bg(work, self.app._report_move_result, "Moviendo archivos...")


class DazManagerWindow(QMainWindow):
    """GUI Qt completa que conserva los cinco flujos de la versión Tkinter."""

    def __init__(
        self,
        library: Optional[str | Path] = None,
        persist_library: bool = True,
    ) -> None:
        super().__init__()
        self.setWindowTitle("Daz Asset Manager")
        self.resize(1140, 840)
        self.setMinimumSize(960, 680)

        self.lib: Optional[Path] = None
        self.busy = False
        self.pending: dict[str, Any] = {}
        self.zip_plan: list[dict[str, Any]] = []
        self.zip_paths: list[str] = []
        self.tex_found: Optional[dict[str, Any]] = None
        self.pillow = dm.have_pillow()
        self.cancel_ev: Optional[threading.Event] = None
        self._persist_library = persist_library
        self.buttons: list[tuple[QPushButton, Optional[Callable[[], bool]]]] = []
        self.thread_pool = QThreadPool(self)
        self.thread_pool.setMaxThreadCount(1)
        self.thread_pool.setExpiryTimeout(30000)
        self._active_worker: Optional[Worker] = None
        self._active_done: Optional[Callable[[Any], None]] = None

        dm.ensure_dirs()
        self._apply_catppuccin_mocha()
        self._build_ui()
        self._bind_keys()

        selected = Path(library).expanduser() if library else self._configured_library()
        if selected is None and DEFAULT_LIBRARY.is_dir():
            selected = DEFAULT_LIBRARY
        if selected and selected.is_dir():
            self._set_library(selected, persist=persist_library)
            if persist_library:
                QTimer.singleShot(500, self._startup_checks)
        else:
            chosen = self._ask_library()
            if chosen:
                self._set_library(chosen, persist=True)
                QTimer.singleShot(500, self._startup_checks)
            else:
                QTimer.singleShot(0, self.close)

    # ------------------------------------------------------------- apariencia
    def _apply_catppuccin_mocha(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.setStyle(QStyleFactory.create("Fusion"))
            app.setFont(QFont(FONT_FAMILY, 10))

        self.setStyleSheet(
            f"""
            QMainWindow, QWidget {{
                background: {BG}; color: {FG};
                font-family: "{FONT_FAMILY}"; font-size: 9pt;
            }}
            QLabel {{ background: transparent; }}
            QLabel#PathLabel {{ color: {CYAN}; }}
            QLabel#TitleLabel {{ color: {PINK}; font-weight: bold; }}
            QLabel#InfoLabel {{ color: {YELLOW}; font-weight: bold; }}
            QLabel#HintLabel {{ color: {COMMENT}; }}
            QLabel#DialogTitle {{ color: {PURPLE}; font-size: 12pt; font-weight: bold; }}
            QTabWidget::pane {{
                border: 1px solid {LINE}; top: -1px; background: {BG};
            }}
            QTabBar::tab {{
                background: {DARK}; color: {COMMENT};
                border: 1px solid {LINE}; border-bottom: 0;
                padding: 9px 18px; margin-right: 2px;
            }}
            QTabBar::tab:selected {{
                background: {LINE}; color: {PURPLE};
            }}
            QTabBar::tab:hover:!selected {{ color: {CYAN}; }}
            QPushButton {{
                background: {LINE}; color: {FG};
                border: 1px solid {LINE}; border-radius: 2px;
                padding: 7px 12px; min-height: 18px;
            }}
            QPushButton:hover {{ background: {COMMENT}; color: {FG}; }}
            QPushButton:pressed {{ background: {PURPLE}; color: {DARK}; }}
            QPushButton:disabled {{
                background: {DARK}; color: {COMMENT}; border-color: {DARK};
            }}
            QPushButton#AccentButton {{
                background: {PURPLE}; color: {DARK}; font-weight: bold;
            }}
            QPushButton#AccentButton:hover {{ background: {PINK}; }}
            QPushButton#AccentButton:disabled {{
                background: {DARK}; color: {COMMENT}; border-color: {LINE};
            }}
            QPushButton#AccentButton:disabled:hover {{
                background: {DARK}; color: {COMMENT}; border-color: {LINE};
            }}
            QPushButton#DangerButton {{
                background: {RED}; color: {DARK}; font-weight: bold;
            }}
            QPushButton#DangerButton:hover {{ background: {ORANGE}; }}
            QLineEdit, QPlainTextEdit, QTextBrowser {{
                background: {DARK}; color: {FG};
                border: 1px solid {LINE}; padding: 6px;
                selection-background-color: {LINE};
            }}
            QTreeWidget {{
                background: {DARK}; alternate-background-color: {BG};
                color: {FG}; border: 1px solid {LINE};
                selection-background-color: {LINE}; selection-color: {FG};
                outline: 0; show-decoration-selected: 1;
            }}
            QTreeWidget::item {{ min-height: 25px; padding: 2px; }}
            QTreeWidget::item:selected {{ background: {LINE}; }}
            QHeaderView::section {{
                background: {LINE}; color: {CYAN};
                border: 0; border-right: 1px solid {BG};
                padding: 7px; font-weight: bold;
            }}
            QRadioButton {{ background: transparent; spacing: 6px; }}
            QRadioButton::indicator {{
                width: 12px; height: 12px;
                border: 1px solid {COMMENT}; border-radius: 7px;
                background: {DARK};
            }}
            QRadioButton::indicator:checked {{
                background: {PURPLE}; border: 2px solid {PURPLE};
            }}
            QSplitter::handle {{ background: {LINE}; width: 5px; }}
            QProgressBar {{
                background: {DARK}; border: 0; height: 10px;
                text-align: center; color: {FG};
            }}
            QProgressBar::chunk {{ background: {PURPLE}; }}
            QStatusBar {{
                background: {BG}; color: {COMMENT};
                border-top: 1px solid {LINE};
            }}
            QScrollBar:vertical {{
                background: {DARK}; width: 12px; margin: 0;
            }}
            QScrollBar::handle:vertical {{
                background: {LINE}; min-height: 24px;
            }}
            QScrollBar::handle:vertical:hover {{ background: {COMMENT}; }}
            QScrollBar:horizontal {{
                background: {DARK}; height: 12px; margin: 0;
            }}
            QScrollBar::handle:horizontal {{ background: {LINE}; min-width: 24px; }}
            QGroupBox {{
                border: 1px solid {LINE}; margin-top: 8px; padding-top: 8px;
            }}
            QGroupBox::title {{ color: {PINK}; subcontrol-origin: margin; left: 8px; }}
            """
        )

    # --------------------------------------------------------- construcción UI
    def _build_ui(self) -> None:
        central = QWidget(self)
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 10, 14, 8)
        root.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("Librería")
        title.setObjectName("TitleLabel")
        header.addWidget(title)
        self.lib_label = QLabel("(sin elegir)")
        self.lib_label.setObjectName("PathLabel")
        self.lib_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        header.addWidget(self.lib_label, 1)
        self.change_library_button = InteractiveButton("Cambiar…")
        self.change_library_button.clicked.connect(self.on_change_lib)
        header.addWidget(self.change_library_button)
        root.addLayout(header)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(False)
        self.tabs.setMovable(True)
        self.tabs.setIconSize(QSize(20, 20))
        self._tab_zip()
        self._tab_manual()
        self._tab_products()
        self._tab_quarantine()
        self._tab_textures()

        self._tab_widgets = {
            "Instalar ZIP": self.zip_tab,
            "Detección manual": self.manual_tab,
            "Productos": self.products_tab,
            "Cuarentena": self.quarantine_tab,
            "Texturas": self.textures_tab,
        }
        self.tabs.currentChanged.connect(self._on_tab)
        self.tabs.currentChanged.connect(self._update_tab_icons)
        self._restore_tab_order()
        self._update_tab_icons()
        self.tabs.tabBar().tabMoved.connect(self._save_tab_order)
        root.addWidget(self.tabs, 1)
        self.setCentralWidget(central)
        self.status_label = QLabel("Listo.")
        self.status_label.setObjectName("HintLabel")
        self.statusBar().addWidget(self.status_label, 1)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(150)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.statusBar().addPermanentWidget(self.progress)
        self.cancel_button = InteractiveButton("Cancelar")
        self.cancel_button.setVisible(False)
        self.cancel_button.clicked.connect(self._cancel_tex)
        self.statusBar().addPermanentWidget(self.cancel_button)
        self.refresh_buttons()

    def _update_tab_icons(self, *_args: Any) -> None:
        """Aplica iconos Lucide y acentúa solo el de la pestaña activa."""
        active_widget = self.tabs.currentWidget()
        for index in range(self.tabs.count()):
            title = self.tabs.tabText(index)
            icon_name = LUCIDE_TAB_ICONS.get(title)
            color = PURPLE if self.tabs.widget(index) is active_widget else COMMENT
            self.tabs.setTabIcon(index, _lucide_icon(icon_name, color, 20))

    def _restore_tab_order(self) -> None:
        """Restaura el orden personalizado de pestañas guardado en config.json."""
        try:
            saved_order = dm.load_config().get("tab_order", [])
        except (OSError, ValueError, AttributeError):
            return
        if not isinstance(saved_order, list):
            return
        tab_bar = self.tabs.tabBar()
        previous_block = tab_bar.blockSignals(True)
        try:
            for target_index, title in enumerate(saved_order):
                widget = self._tab_widgets.get(title) if isinstance(title, str) else None
                if widget is None:
                    continue
                current_index = self.tabs.indexOf(widget)
                if current_index >= 0 and current_index != target_index:
                    tab_bar.moveTab(current_index, target_index)
        finally:
            tab_bar.blockSignals(previous_block)

    def _save_tab_order(self, *_args: Any) -> None:
        order = [self.tabs.tabText(i) for i in range(self.tabs.count())]
        self._save_cfg(tab_order=order)

    def _register_button(
        self,
        button: QPushButton,
        predicate: Optional[Callable[[], bool]] = None,
    ) -> QPushButton:
        self.buttons.append((button, predicate))
        return button

    def btn(
        self,
        parent: QWidget,
        text: str,
        callback: Callable[[], None],
        pred: Optional[Callable[[], bool]] = None,
        style: Optional[str] = None,
    ) -> QPushButton:
        button = InteractiveButton(text, parent)
        if style:
            button.setObjectName(style)
        # QPushButton.clicked emite un booleano (checked). Adaptamos la señal
        # para invocar los callbacks de la GUI sin argumentos.
        button.clicked.connect(lambda _checked=False, cb=callback: cb())
        return self._register_button(button, pred)

    def _add_steps(self, layout: QVBoxLayout, lines: list[str]) -> None:
        for index, text in enumerate(lines, 1):
            label = QLabel(f'<span style="color:{PINK};font-weight:bold;">{index}.</span> '
                           f'<span style="color:{COMMENT};">{html.escape(text)}</span>')
            label.setTextFormat(Qt.TextFormat.RichText)
            label.setWordWrap(True)
            layout.addWidget(label)

    def _tree_with_detail(self, parent_layout: QVBoxLayout) -> QTreeWidget:
        splitter = QSplitter(Qt.Orientation.Horizontal)
        tree = QTreeWidget()
        tree.setColumnCount(4)
        tree.setHeaderLabels(["Producto / archivos", "Archivos", "Tamaño", "Estado"])
        tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        tree.setUniformRowHeights(True)
        tree.setAlternatingRowColors(True)
        tree.setRootIsDecorated(True)
        tree.setIconSize(QSize(28, 28))
        tree.header().setStretchLastSection(False)
        tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        tree.header().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        tree.header().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        tree.setColumnWidth(0, 480)
        tree._rels = {}
        tree._meta = {}
        splitter.addWidget(tree)

        detail = QWidget()
        detail.setMinimumWidth(230)
        detail.setMaximumWidth(360)
        detail_layout = QVBoxLayout(detail)
        detail_layout.setContentsMargins(10, 10, 10, 10)
        detail_layout.setSpacing(8)
        heading_row = QHBoxLayout()
        heading = QLabel("Detalles")
        heading.setObjectName("TitleLabel")
        heading_row.addWidget(heading)
        heading_row.addStretch(1)
        hide_button = InteractiveButton("Ocultar")
        hide_button.setMaximumWidth(78)
        heading_row.addWidget(hide_button)
        detail_layout.addLayout(heading_row)

        preview = QLabel()
        preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview.setFixedSize(92, 92)
        preview.setStyleSheet(f"background:{DARK}; border:1px solid {LINE};")
        preview.hide()
        detail_layout.addWidget(preview, 0, Qt.AlignmentFlag.AlignHCenter)

        detail_text = QTextBrowser()
        detail_text.setOpenExternalLinks(False)
        detail_text.setStyleSheet(
            f"QTextBrowser {{ background:{DARK}; border:0; color:{FG}; padding:8px; }}"
        )
        detail_layout.addWidget(detail_text, 1)
        open_button = InteractiveButton("Abrir en el Explorador")
        open_button.setEnabled(False)
        detail_layout.addWidget(open_button)
        splitter.addWidget(detail)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setSizes([940, 0])
        detail.hide()

        tree._detail_panel = detail
        tree._detail_text = detail_text
        tree._detail_preview = preview
        tree._detail_thumb_item = None
        tree._detail_open = open_button
        tree._detail_target = None
        hide_button.clicked.connect(lambda _checked=False, t=tree: t._detail_panel.hide())
        open_button.clicked.connect(lambda _checked=False, t=tree: self._open_tree_target(t))
        tree.itemSelectionChanged.connect(lambda t=tree: self._update_tree_detail(t))
        parent_layout.addWidget(splitter, 1)
        return tree

    def _tab_zip(self) -> None:
        tab = QWidget()
        self.zip_tab = tab
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 12, 14, 12)
        self.tabs.addTab(tab, "Instalar ZIP")
        self._add_steps(layout, [
            "Arrastra uno o varios ZIP a la zona de abajo (o pulsa «Elegir ZIP…»).",
            "Revisa qué se instalará. Selecciona un producto para ver sus detalles.",
            "Elige qué hacer con las texturas y pulsa «Instalar». Quedará registrado para desinstalarlo luego.",
        ])
        self.zone = DropZone(tab)
        self.zone.files_dropped.connect(self.load_zips)
        self.zone.clicked.connect(self.on_pick_zip)
        layout.addWidget(self.zone)

        tex_row = QHBoxLayout()
        tex_title = QLabel("Texturas al instalar")
        tex_title.setObjectName("TitleLabel")
        tex_row.addWidget(tex_title)
        config = dm.load_config()
        initial = config.get("tex_max", 2048)
        if initial not in (0, 1024, 2048) or not self.pillow:
            initial = 2048 if self.pillow else 0
        self.tex_group = QButtonGroup(self)
        self.tex_radios = {}
        for label, value in (("Originales", 0), ("Máx. 2048 px", 2048), ("Máx. 1024 px", 1024)):
            radio = QRadioButton(label)
            radio.setChecked(value == initial)
            radio.setEnabled(self.pillow)
            self.tex_group.addButton(radio, value)
            self.tex_radios[value] = radio
            tex_row.addWidget(radio)
            radio.toggled.connect(lambda checked, v=value: checked and self._on_tex_choice(v))
        if not self.pillow:
            missing = QLabel("(Pillow no está instalado; se conservarán los originales)")
            missing.setObjectName("HintLabel")
            tex_row.addWidget(missing)
        tex_row.addStretch(1)
        layout.addLayout(tex_row)

        self.zip_info = QLabel("")
        self.zip_info.setObjectName("InfoLabel")
        self.zip_info.setWordWrap(True)
        layout.addWidget(self.zip_info)
        self.zip_tree = self._tree_with_detail(layout)

        # Construcción sencilla de la fila de acciones.
        self.install_button = self.btn(tab, "Instalar en la librería", self.on_install,
                                       lambda: any(p["counts"]["new"] or p["counts"]["diff"] for p in self.zip_plan),
                                       "AccentButton")
        self.remove_zip_button = self.btn(tab, "Quitar de la librería…", self.on_zip_remove,
                                          lambda: any(p["counts"]["same"] or p["counts"]["diff"] for p in self.zip_plan),
                                          "DangerButton")
        self.clear_zip_button = self.btn(tab, "Limpiar lista", self.on_zip_clear,
                                         lambda: bool(self.zip_plan))
        self.pick_zip_button = self.btn(tab, "Elegir ZIP…", self.on_pick_zip)
        buttons = QHBoxLayout()
        buttons.addWidget(self.install_button)
        buttons.addWidget(self.remove_zip_button)
        buttons.addStretch(1)
        buttons.addWidget(self.clear_zip_button)
        buttons.addWidget(self.pick_zip_button)
        layout.addLayout(buttons)

    def _tab_manual(self) -> None:
        tab = QWidget()
        self.manual_tab = tab
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 12, 14, 12)
        self.tabs.addTab(tab, "Detección manual")
        self._add_steps(layout, [
            "Con tu librería como la quieres, crea la base (una foto de sus archivos).",
            "Instala un asset a mano copiando su carpeta Content a la librería.",
            "Pulsa «Detectar»: los archivos nuevos se mostrarán aquí.",
            "Decide si quieres conservarlos como producto o enviarlos a recuperación.",
        ])
        row = QHBoxLayout()
        base_button = self.btn(tab, "1. Crear / actualizar base", self.on_base)
        detect_button = self.btn(tab, "2. Detectar instalación nueva", self.on_detect)
        row.addWidget(base_button)
        row.addWidget(detect_button)
        row.addStretch(1)
        layout.addLayout(row)
        self.new_info = QLabel("")
        self.new_info.setObjectName("InfoLabel")
        self.new_info.setWordWrap(True)
        layout.addWidget(self.new_info)
        self.new_tree = self._tree_with_detail(layout)
        actions = QHBoxLayout()
        actions.addWidget(self.btn(tab, "Conservar como producto…", self.on_keep,
                                   lambda: bool(self.pending.get("new")), "AccentButton"))
        actions.addWidget(self.btn(tab, "Mandar a cuarentena…", self.on_discard,
                                   lambda: bool(self.pending.get("new")), "DangerButton"))
        actions.addStretch(1)
        layout.addLayout(actions)

    def _tab_products(self) -> None:
        tab = QWidget()
        self.products_tab = tab
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 12, 14, 12)
        self.tabs.addTab(tab, "Productos")
        self._add_steps(layout, [
            "Aquí están los productos que instalaste o conservaste. Los nuevos quedan «en prueba».",
            "Si te gusta, pulsa «Conservar»; si no, «Desinstalar». Los detalles muestran dónde encontrarlo en Daz Studio.",
        ])
        self.prod_tree = self._tree_with_detail(layout)

        row1 = QHBoxLayout()
        row1.addWidget(self.btn(tab, "Desinstalar…", self.on_prod_remove, style="DangerButton"))
        row1.addWidget(self.btn(tab, "Conservar", self.on_prod_keep, style="AccentButton"))
        row1.addWidget(self.btn(tab, "Dónde está…", self.on_prod_where))
        row1.addStretch(1)
        layout.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(self.btn(tab, "Verificar restos", self.on_prod_verify))
        row2.addWidget(self.btn(tab, "Buscar archivos…", self.on_search))
        row2.addWidget(self.btn(tab, "Carpetas vacías…", self.on_clean_empty))
        row2.addWidget(self.btn(tab, "Reducir texturas…", self.on_prod_reduce,
                                lambda: self.pillow))
        row2.addWidget(self.btn(tab, "Restaurar texturas…", self.on_prod_restore))
        row2.addStretch(1)
        layout.addLayout(row2)

    def _tab_quarantine(self) -> None:
        tab = QWidget()
        self.quarantine_tab = tab
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 12, 14, 12)
        self.tabs.addTab(tab, "Cuarentena")
        self._add_steps(layout, [
            "Aquí están los archivos retirados de la librería: nada se elimina al enviarlo aquí.",
            "Puedes restaurar una carpeta o eliminarla definitivamente cuando ya no la necesites.",
        ])
        self.q_info = QLabel("")
        self.q_info.setObjectName("InfoLabel")
        self.q_info.setWordWrap(True)
        layout.addWidget(self.q_info)
        self.q_tree = self._tree_with_detail(layout)
        row = QHBoxLayout()
        row.addWidget(self.btn(tab, "Restaurar a la librería", self.on_q_restore,
                               style="AccentButton"))
        row.addWidget(self.btn(tab, "Eliminar definitivamente…", self.on_q_delete,
                               style="DangerButton"))
        row.addWidget(self.btn(tab, "Vaciar antiguas…", self.on_q_purge))
        row.addStretch(1)
        layout.addLayout(row)

    def _tab_textures(self) -> None:
        tab = QWidget()
        self.textures_tab = tab
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 12, 14, 12)
        self.tabs.addTab(tab, "Texturas")
        self._add_steps(layout, [
            "Elige el tamaño máximo y pulsa «Escanear»: buscaremos texturas grandes en Runtime/Textures.",
            "Revisa cuántas hay y cuánto espacio podrías ahorrar.",
            "Pulsa «Reducir» para comprimirlas en su sitio, sin respaldo. Puedes restaurarlas desde el ZIP original.",
        ])
        row = QHBoxLayout()
        max_label = QLabel("Máximo")
        max_label.setObjectName("TitleLabel")
        row.addWidget(max_label)
        config = dm.load_config()
        initial = config.get("tex_scan", 2048)
        if initial not in (1024, 2048, 4096):
            initial = 2048
        self.scan_group = QButtonGroup(self)
        self.scan_radios = {}
        for value in (1024, 2048, 4096):
            radio = QRadioButton(f"{value} px")
            radio.setChecked(value == initial)
            self.scan_group.addButton(radio, value)
            self.scan_radios[value] = radio
            row.addWidget(radio)
            radio.toggled.connect(lambda checked, v=value: checked and self._tex_limit_changed(v))
        row.addWidget(self.btn(tab, "Escanear", self.on_tex_scan,
                               lambda: self.pillow, "AccentButton"))
        if not self.pillow:
            unavailable = QLabel("Falta Pillow: instala con python -m pip install Pillow")
            unavailable.setObjectName("HintLabel")
            row.addWidget(unavailable)
        row.addStretch(1)
        layout.addLayout(row)

        self.tex_info = QLabel("" if self.pillow else
                               "Pillow no está instalado. El escaneo y la reducción de imágenes están desactivados.")
        self.tex_info.setObjectName("InfoLabel")
        self.tex_info.setWordWrap(True)
        layout.addWidget(self.tex_info)
        self.tex_tree = self._tree_with_detail(layout)
        footer = QHBoxLayout()
        footer.addWidget(self.btn(tab, "Reducir texturas…", self.on_tex_reduce,
                                  lambda: bool(self.tex_found and self.tex_found.get("grandes")),
                                  "DangerButton"))
        footer.addStretch(1)
        layout.addLayout(footer)

    # --------------------------------------------------------- árbol y detalles
    @staticmethod
    def _clear(tree: QTreeWidget) -> None:
        tree.clear()
        tree._rels = {}
        tree._meta = {}

    @staticmethod
    def root_of(tree: QTreeWidget) -> Optional[str]:
        item = tree.currentItem()
        if item is None:
            return None
        while item.parent() is not None:
            item = item.parent()
        value = item.data(0, Qt.ItemDataRole.UserRole)
        return value if isinstance(value, str) else item.text(0)

    def _product_label(
        self,
        name: str,
        data: Optional[dict[str, Any]] = None,
    ) -> str:
        data = data if isinstance(data, dict) else {}
        explicit_name = data.get("nombre_comercial") or data.get("product_name")
        if explicit_name:
            return str(explicit_name)
        if self.lib is not None and data.get("archivos"):
            try:
                commercial_name = guess_name(data["archivos"], self.lib)
            except (OSError, TypeError, ValueError):
                commercial_name = None
            if commercial_name:
                return commercial_name
        return name

    def fill_tree(
        self,
        tree: QTreeWidget,
        products: list[dict[str, Any]],
        select_first: bool = False,
    ) -> None:
        self._clear(tree)
        tree.setUpdatesEnabled(False)
        budget = MAX_TREE_FILES
        for product in products:
            rows = sorted(product["rows"], key=lambda row: row[0].casefold())
            key = product["key"]
            tree._rels[key] = [row[0] for row in rows]
            total = sum(row[1] for row in rows)
            meta = dict(product.get("meta", {}))
            meta.setdefault("n", len(rows))
            meta.setdefault("tam", total)
            tree._meta[key] = meta

            root = QTreeWidgetItem([
                product["name"], str(len(rows)), dm.human(total), product.get("summary", "")
            ])
            root.setData(0, Qt.ItemDataRole.UserRole, key)
            root.setForeground(0, QBrush(QColor(STATE_COLORS.get(product.get("tag", "product"), CYAN))))
            root.setExpanded(False)
            tree.addTopLevelItem(root)

            aggregate: dict[str, list[int]] = {}
            for row in rows:
                parts = row[0].split("/")
                for depth in range(1, len(parts)):
                    path = "/".join(parts[:depth])
                    values = aggregate.setdefault(path, [0, 0])
                    values[0] += 1
                    values[1] += row[1]

            directories: dict[str, QTreeWidgetItem] = {}
            reduced = set(product.get("reduce") or ())
            extra = 0
            for row in rows:
                rel, size, state = row[:3]
                if budget <= 0:
                    extra += 1
                    continue
                parts = rel.split("/")
                parent = root
                for depth in range(1, len(parts)):
                    path = "/".join(parts[:depth])
                    node = directories.get(path)
                    if node is None:
                        count, directory_size = aggregate[path]
                        node = QTreeWidgetItem([
                            parts[depth - 1], str(count), dm.human(directory_size), ""
                        ])
                        node.setData(0, Qt.ItemDataRole.UserRole, {"kind": "dir", "rel": path})
                        node.setForeground(0, QBrush(QColor(PURPLE)))
                        parent.addChild(node)
                        directories[path] = node
                    parent = node

                state_text = STATE_TEXT.get(state, "")
                tag = state
                if rel in reduced:
                    state_text = (state_text + " · " if state_text else "") + "se reducirá"
                    tag = "reducir"
                if len(row) > 3 and row[3]:
                    state_text = row[3]
                item = QTreeWidgetItem([parts[-1], "", dm.human(size), state_text])
                item.setData(0, Qt.ItemDataRole.UserRole, {"kind": "file", "rel": rel})
                item.setForeground(0, QBrush(QColor(STATE_COLORS.get(tag, FG))))
                parent.addChild(item)
                budget -= 1

            if extra:
                more = QTreeWidgetItem([f"… y {extra} archivos más", "", "", ""])
                more.setForeground(0, QBrush(QColor(COMMENT)))
                root.addChild(more)

        tree.setUpdatesEnabled(True)
        if select_first and products:
            tree.setCurrentItem(tree.topLevelItem(0))
        # Los productos y directorios quedan contraídos; el usuario los abre a demanda.

    def _update_tree_detail(self, tree: QTreeWidget) -> None:
        item = tree.currentItem()
        panel = tree._detail_panel
        if item is None or self.lib is None:
            panel.hide()
            tree._detail_target = None
            tree._detail_open.setEnabled(False)
            return

        root = item
        parts: list[str] = []
        while root.parent() is not None:
            parts.insert(0, root.text(0))
            root = root.parent()

        key = root.data(0, Qt.ItemDataRole.UserRole)
        meta = tree._meta.get(key, {})
        rels = tree._rels.get(key, [])
        selected_data = item.data(0, Qt.ItemDataRole.UserRole)
        is_directory = isinstance(selected_data, dict) and selected_data.get("kind") == "dir"
        is_file = isinstance(selected_data, dict) and selected_data.get("kind") == "file"

        # Miniatura de apoyo: solo se lee la del archivo seleccionado.
        if tree._detail_thumb_item is not None:
            tree._detail_thumb_item.setIcon(0, QIcon())
            tree._detail_thumb_item = None
        tree._detail_preview.clear()
        tree._detail_preview.hide()
        if is_file and parts and parts[-1].casefold().endswith(".duf"):
            asset_path = self.lib.joinpath(*parts)
            preview_path = Path(str(asset_path) + ".png")
            if preview_path.is_file():
                reader = QImageReader(str(preview_path))
                reader.setAutoTransform(True)
                original_size = reader.size()
                if original_size.isValid():
                    reader.setScaledSize(
                        original_size.scaled(
                            QSize(88, 88),
                            Qt.AspectRatioMode.KeepAspectRatio,
                        )
                    )
                image = reader.read()
                if not image.isNull():
                    pixmap = QPixmap.fromImage(image)
                    item.setIcon(0, QIcon(pixmap.scaled(
                        28, 28, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation
                    )))
                    tree._detail_thumb_item = item
                    tree._detail_preview.setPixmap(pixmap)
                    tree._detail_preview.show()

        lines = [f"<h3 style='color:{CYAN};'>{html.escape(meta.get('nombre') or root.text(0))}</h3>"]
        for label, value in (
            ("ZIP", meta.get("zip")),
            ("Producto", meta.get("producto")),
            ("Fecha", meta.get("fecha")),
            ("Estado", meta.get("estado")),
        ):
            if value not in (None, ""):
                lines.append(
                    f"<p><span style='color:{COMMENT};'>{label}:</span> "
                    f"{html.escape(str(value))}</p>"
                )
        if meta.get("n"):
            size_label = f"{meta['n']} · {dm.human(meta.get('tam', 0))}"
            lines.append(
                f"<p><span style='color:{COMMENT};'>Archivos:</span> {html.escape(size_label)}</p>"
            )
        if meta.get("tex"):
            lines.append(f"<p style='color:{YELLOW};'>{html.escape(meta['tex'])}</p>")

        target: Optional[tuple[Path, bool]] = None
        if parts:
            selected_path = "/".join(parts)
            lines.append(
                f"<p><span style='color:{COMMENT};'>Selección:</span> "
                f"{html.escape(selected_path)}</p>"
            )
            lines.append(f"<p style='color:{COMMENT};'>En Daz Studio, pestaña Content Library:</p>")
            folder = parts if is_directory else parts[:-1]
            if folder and folder[0].casefold() in dm.SUPPORT_TOP:
                lines.append(f"<p style='color:{YELLOW};'>Archivos de soporte: no aparecen como ítems.</p>")
            elif folder:
                lines.append(f"<p style='color:{GREEN};'>{html.escape(dm.daz_path(self.lib.name, folder))}</p>")
            target = (self.lib.joinpath(*parts), not is_directory)
        else:
            lines.append(f"<p style='color:{COMMENT};'>En Daz Studio, pestaña Content Library:</p>")
            views = dm.daz_view(rels)
            for view in views[:6]:
                lines.append(f"<p style='color:{GREEN};'>{html.escape(dm.daz_path(self.lib.name, view['ruta']))}</p>")
                if view["items"]:
                    item_text = ", ".join(view["items"])
                    if view["mas"]:
                        item_text += f" (+{view['mas']} más)"
                    lines.append(f"<p>Verás: {html.escape(item_text)}</p>")
                if view["subs"]:
                    lines.append(
                        f"<p style='color:{COMMENT};'>Subcarpetas: "
                        f"{html.escape(', '.join(view['subs']))}</p>"
                    )
            if not views and rels:
                lines.append(
                    f"<p style='color:{YELLOW};'>No aparece como ítem: son archivos de soporte "
                    "(por ejemplo morphs, que se usan desde Parameters).</p>"
                )
            if rels:
                if views:
                    target = (self.lib.joinpath(*views[0]["ruta"]), False)
                else:
                    loc = dm.product_locations(rels)[0][0]
                    target = ((self.lib / loc) if loc else self.lib, False)

        tree._detail_text.setHtml("".join(lines))
        tree._detail_target = target
        tree._detail_open.setEnabled(target is not None)
        panel.show()
        sizes = tree.parentWidget().sizes()
        if len(sizes) == 2 and sizes[1] < 20:
            tree.parentWidget().setSizes([max(650, sizes[0] - 280), 280])

    def _open_tree_target(self, tree: QTreeWidget) -> None:
        if not tree._detail_target:
            return
        path, is_file = tree._detail_target
        if not path.exists():
            while not path.exists() and path != path.parent:
                path = path.parent
            is_file = False
        open_in_explorer(path, is_file and path.is_file())

    def _report_move_result(self, result: Any) -> None:
        moved, errors = result
        self._report_move(moved, errors)

    # ------------------------------------------------------- botones y estado
    def refresh_buttons(self) -> None:
        for button, predicate in self.buttons:
            enabled = not self.busy
            if enabled and predicate is not None:
                try:
                    enabled = bool(predicate())
                except Exception:
                    enabled = False
            button.setEnabled(enabled)
        self.change_library_button.setEnabled(not self.busy)

    def set_busy(self, busy: bool, message: str = "") -> None:
        self.busy = busy
        if busy:
            self.status_label.setText(message or "Trabajando…")
            self.progress.setRange(0, 0)
            self.cancel_button.setVisible(self.cancel_ev is not None)
        else:
            self.progress.setRange(0, 1)
            self.progress.setValue(0)
            self.cancel_button.setVisible(False)
            self.cancel_ev = None
            self.status_label.setText("Listo.")
        self.refresh_buttons()

    def run_bg(
        self,
        work: Callable[[], Any],
        done: Callable[[Any], None],
        message: str = "Trabajando…",
    ) -> None:
        if self.busy:
            self.info("Espera un momento", "Hay una tarea en curso. Espera a que termine.")
            return
        self.set_busy(True, message)
        worker = Worker(work)
        self._active_worker = worker
        self._active_done = done
        worker.signals.finished.connect(
            self._on_worker_finished,
            Qt.ConnectionType.QueuedConnection,
        )
        try:
            self.thread_pool.start(worker)
        except Exception:
            self._active_worker = None
            self._active_done = None
            self.set_busy(False)
            raise

    def _on_worker_finished(self, result: Any, error: Any) -> None:
        done, self._active_done = self._active_done, None
        self._active_worker = None
        if done is None:
            self.set_busy(False)
            return
        self._finish_bg(done, result, error)

    def _finish_bg(
        self,
        done: Callable[[Any], None],
        result: Any,
        error: Any,
    ) -> None:
        self.set_busy(False)
        if error is not None:
            exc, tb = error
            self._show_error(exc, tb)
            return
        try:
            done(result)
        except Exception as exc:
            self._show_error(exc, traceback.format_exc())

    def _show_error(self, exc: Exception, trace: str) -> None:
        try:
            dm.ensure_dirs()
            with open(dm.DATA_DIR / "error.log", "a", encoding="utf-8") as stream:
                stream.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S}\n{trace}\n")
        except OSError:
            pass
        self.info(
            "Ocurrió un error",
            f"{type(exc).__name__}: {exc}\n\nDetalles guardados en:\n{dm.DATA_DIR / 'error.log'}",
            "error",
        )

    def info(self, title: str, message: str, kind: str = "info") -> None:
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(message)
        box.setStandardButtons(QMessageBox.StandardButton.Ok)
        box.setIcon({
            "info": QMessageBox.Icon.Information,
            "ask": QMessageBox.Icon.Question,
            "warn": QMessageBox.Icon.Warning,
            "error": QMessageBox.Icon.Critical,
        }.get(kind, QMessageBox.Icon.Information))
        box.exec()

    def confirm(
        self,
        title: str,
        message: str,
        yes: str = "Continuar",
        kind: str = "ask",
    ) -> bool:
        return self.choose(title, message, [(yes, True), ("Cancelar", False)], kind, 0) is True

    def choose(
        self,
        title: str,
        message: str,
        buttons: list[tuple[str, Any]],
        kind: str = "warn",
        default: int = 0,
    ) -> Any:
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(message)
        box.setIcon({
            "info": QMessageBox.Icon.Information,
            "ask": QMessageBox.Icon.Question,
            "warn": QMessageBox.Icon.Warning,
            "error": QMessageBox.Icon.Critical,
        }.get(kind, QMessageBox.Icon.Warning))
        qt_buttons = []
        for label, value in buttons:
            qt_button = box.addButton(label, QMessageBox.ButtonRole.ActionRole)
            qt_buttons.append((qt_button, value))
        if qt_buttons:
            box.setDefaultButton(qt_buttons[min(default, len(qt_buttons) - 1)][0])
            box.setEscapeButton(qt_buttons[-1][0])
        box.exec()
        clicked = box.clickedButton()
        for button, value in qt_buttons:
            if clicked is button:
                return value
        return buttons[-1][1] if buttons else None

    def ask_text(self, title: str, message: str, initial: str = "") -> Optional[str]:
        text, accepted = QInputDialog.getText(
            self,
            title,
            message,
            QLineEdit.EchoMode.Normal,
            initial,
        )
        return text if accepted else None

    def daz_ok(self) -> bool:
        if not dm.daz_running():
            return True
        return self.choose(
            "Daz Studio está abierto",
            "Daz Studio puede tener archivos en uso y algunos no se podrán mover.\n\n"
            "Lo mejor es cerrarlo antes de desinstalar.",
            [("Continuar igual", True), ("Cancelar", False)],
            "warn",
            1,
        ) is True

    # -------------------------------------------------------- biblioteca y config
    def _configured_library(self) -> Optional[Path]:
        try:
            value = dm.load_config().get("library")
        except (OSError, ValueError, TypeError):
            value = None
        if value and Path(value).is_dir():
            return Path(value)
        return None

    def _ask_library(self) -> Optional[Path]:
        selected = QFileDialog.getExistingDirectory(
            self,
            "Seleccionar biblioteca DAZ",
            str(DEFAULT_LIBRARY if DEFAULT_LIBRARY.is_dir() else Path.home()),
        )
        return Path(selected) if selected else None

    def _set_library(self, library: Path | str, persist: bool = True) -> None:
        path = Path(library).expanduser()
        if not path.is_dir():
            self.info("Librería", "La carpeta seleccionada no existe o no está disponible.", "error")
            return
        resolved = path.resolve()
        if resolved in [dm.APP_DIR, *dm.APP_DIR.parents]:
            self.info(
                "Daz Asset Manager",
                "La aplicación está dentro de la librería seleccionada.\n"
                "Muévela a otra carpeta (por ejemplo, Documentos) y vuelve a abrirla.",
                "error",
            )
            self.close()
            return
        self.lib = path
        self.lib_label.setText(str(path))
        if persist:
            config = dm.load_config()
            config["library"] = str(path)
            dm.CONFIG.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
        self.pending = {}
        self.zip_plan = []
        self.zip_paths = []
        self.tex_found = None
        self._clear(self.zip_tree)
        self._clear(self.new_tree)
        self._clear(self.prod_tree)
        self._clear(self.q_tree)
        self._clear(self.tex_tree)
        self.zip_info.clear()
        self.new_info.clear()
        self.q_info.clear()
        self.tex_info.setText(
            "" if self.pillow else
            "Pillow no está instalado. El escaneo y la reducción de imágenes están desactivados."
        )
        if not dm.BASELINE.exists():
            self.new_info.setText(
                "Aún no hay base. Si vas a instalar a mano, créala primero con tu librería como la quieres."
            )
        self.refresh_buttons()

    def on_change_lib(self) -> None:
        selected = self._ask_library()
        if not selected or self.lib is None or selected.resolve() == self.lib.resolve():
            return
        if not self.confirm(
            "Cambiar librería",
            "La base y los productos registrados pertenecen a la librería actual.\n"
            "Se guardará un respaldo y empezarás de cero con la nueva.",
            "Cambiar",
            "warn",
        ):
            return
        backup = dm.DATA_DIR / f"respaldo_{dm.stamp()}"
        backup.mkdir(parents=True, exist_ok=True)
        if dm.BASELINE.exists():
            shutil.move(str(dm.BASELINE), str(backup / "base.json"))
        if dm.PRODUCTS.exists():
            shutil.move(str(dm.PRODUCTS), str(backup / "productos"))
        dm.ensure_dirs()
        self._set_library(selected, persist=True)

    def _save_cfg(self, **values: Any) -> None:
        try:
            config = dm.load_config()
            config.update(values)
            dm.CONFIG.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
        except (OSError, ValueError):
            pass

    @staticmethod
    def _cfg_int(key: str, default: int) -> int:
        try:
            value = int(dm.load_config().get(key, default))
            return value if value > 0 else default
        except (TypeError, ValueError, OSError):
            return default

    # ------------------------------------------------------ inicio y navegación
    def _startup_checks(self) -> None:
        if self.lib is None or self.busy:
            return
        trial_days = self._cfg_int("dias_prueba", 7)
        quarantine_days = self._cfg_int("dias_cuarentena", 30)

        def work():
            trial = []
            for name, data in dm.load_products().items():
                days = dm.days_since(data.get("fecha"))
                if data.get("estado") == "prueba" and days >= trial_days:
                    trial.append((name, self._product_label(name, data), days))
            trial.sort(key=lambda item: (-item[2], item[1].casefold()))
            # En el arranque solo se consulta la antigüedad de las carpetas.
            # Calcular su tamaño exige recorrer recursivamente cada archivo y puede
            # bloquear durante mucho tiempo en cuarentenas grandes.
            old = []
            if dm.QUARANTINE.exists():
                old = [
                    folder.name
                    for folder in dm.QUARANTINE.iterdir()
                    if folder.is_dir() and dm.quarantine_age(folder) >= quarantine_days
                ]
            return trial, old

        def done(result):
            trial, old = result
            if trial:
                lines = [f"  {label}  ({days} días)" for _key, label, days in trial[:12]]
                if len(trial) > 12:
                    lines.append(f"  … y {len(trial) - 12} más")
                action = self.choose(
                    "Productos en prueba",
                    f"{len(trial)} producto(s) llevan {trial_days} días o más «en prueba»:\n\n"
                    + "\n".join(lines)
                    + "\n\nDecide si los conservas o desinstalas en la pestaña Productos.",
                    [("Ver productos", "go"), ("Más tarde", None)],
                    "ask",
                    0,
                )
                if action == "go":
                    self.tabs.setCurrentWidget(self.products_tab)
            if old:
                action = self.choose(
                    "Cuarentena antigua",
                    f"{len(old)} carpeta(s) tienen {quarantine_days} días o más.\n\n"
                    "¿Eliminarlas definitivamente? No se puede deshacer.",
                    [("Eliminar", True), ("Ahora no", False)],
                    "warn",
                    1,
                )
                if action is True:
                    self._purge_quarantine(quarantine_days)

        self.run_bg(work, done, "Revisando productos y cuarentena...")

    def _bind_keys(self) -> None:
        shortcut_tabs = (
            self.zip_tab,
            self.manual_tab,
            self.products_tab,
            self.quarantine_tab,
            self.textures_tab,
        )
        for index, widget in enumerate(shortcut_tabs, 1):
            shortcut = self.addAction(f"Tab {index}")
            shortcut.setShortcut(f"Ctrl+{index}")
            shortcut.triggered.connect(
                lambda checked=False, target=widget: self.tabs.setCurrentWidget(target)
            )
        open_action = self.addAction("Elegir ZIP")
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self.on_pick_zip)
        refresh_action = self.addAction("Actualizar")
        refresh_action.setShortcut("F5")
        refresh_action.triggered.connect(self._refresh_current)
        delete_action = self.addAction("Eliminar seleccionado")
        delete_action.setShortcut("Delete")
        delete_action.triggered.connect(self._on_delete_key)
        cancel_action = self.addAction("Cancelar tarea")
        cancel_action.setShortcut("Escape")
        cancel_action.triggered.connect(self._cancel_tex)

    def _on_tab(self, index: int) -> None:
        if self.busy:
            return
        widget = self.tabs.widget(index)
        if widget is self.products_tab:
            self.refresh_products()
        elif widget is self.quarantine_tab:
            self.refresh_quarantine()

    def _refresh_current(self) -> None:
        if self.busy or self.lib is None:
            return
        widget = self.tabs.currentWidget()
        if widget is self.zip_tab and self.zip_paths:
            self.load_zips(self.zip_paths)
        elif widget is self.products_tab:
            self.refresh_products()
        elif widget is self.quarantine_tab:
            self.refresh_quarantine()

    def _on_delete_key(self) -> None:
        if self.busy or self.lib is None:
            return
        widget = self.tabs.currentWidget()
        if widget is self.products_tab:
            self.on_prod_remove()
        elif widget is self.quarantine_tab:
            self.on_q_delete()

    def _cancel_tex(self) -> None:
        if self.cancel_ev is not None and not self.cancel_ev.is_set():
            self.cancel_ev.set()
            self.status_label.setText("Cancelando…")

    # ------------------------------------------------------------ árbol common
    def _report_move(
        self,
        moved: list[str],
        errors: list[tuple[str, str]],
        notes: tuple | list = (),
        detail: tuple | list = (),
    ) -> None:
        lines = [f"Se movieron {len(moved)} archivos a cuarentena."] + list(notes)
        if errors:
            lines.extend([
                "",
                f"ATENCIÓN: {len(errors)} archivos NO se pudieron mover. Lo más probable "
                "es que estén en uso: cierra Daz Studio y repite la operación.",
                f"Ejemplo: {errors[0][0]}",
            ])
        try:
            report = dm.DATA_DIR / "ultimo_informe.txt"
            body = [
                f"Informe {datetime.now():%Y-%m-%d %H:%M:%S}",
                f"Movidos: {len(moved)}",
                f"No movidos: {len(errors)}",
            ]
            body += [f"NO MOVIDO  {rel}  ->  {error}" for rel, error in errors] + list(detail)
            report.write_text("\n".join(body), encoding="utf-8")
            if errors or detail:
                lines.extend(["", f"Detalle completo en:\n{report}"])
        except OSError:
            pass
        self.info("Listo", "\n".join(lines), "warn" if errors else "info")

    # -------------------------------------------------------------- instalar ZIP
    def on_pick_zip(self) -> None:
        if self.busy:
            return
        start = Path.home() / "Downloads"
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Elige uno o varios ZIP",
            str(start if start.is_dir() else Path.home()),
            "Archivos ZIP (*.zip);;Todos los archivos (*.*)",
        )
        if paths:
            self.load_zips(paths)

    def on_zip_clear(self) -> None:
        self.zip_plan = []
        self.zip_paths = []
        self._clear(self.zip_tree)
        self.zip_info.clear()
        self.refresh_buttons()

    def load_zips(self, paths: list[str]) -> None:
        if self.busy:
            self.info("Espera un momento", "Hay una tarea en curso. Espera a que termine.")
            return
        zips = [
            path for path in dict.fromkeys(str(Path(value)) for value in paths)
            if path.lower().endswith(".zip") and os.path.isfile(path)
        ]
        if not zips:
            self.info("Sin ZIP", "No encontré archivos .zip en lo que elegiste.")
            return
        self.zip_paths = zips
        texture_limit = self.tex_group.checkedId() if self.pillow else 0

        reduced_owned: set[str] = set()
        for data in dm.load_products().values():
            if data.get("texturas"):
                reduced_owned.update(rel.lower() for rel in data.get("archivos", []))

        def work():
            plan, errors = [], []
            crc_cache = _load_crc_cache()
            crc_cache_dirty: set[str] = set()
            for path in zips:
                name = Path(path).name
                print(f"Analizando {name}...")
                try:
                    entries = dm.zip_entries(path)
                    meta = dm.zip_meta(path)
                    # Las dimensiones solo hacen falta cuando se ha pedido reducir
                    # texturas. En modo Originales evitamos descomprimirlas al analizar.
                    dims = dm.zip_texture_dims(path, entries) if texture_limit else []
                except Exception as exc:
                    errors.append(f"{name}: {exc}")
                    continue

                rows, entry_map = [], {}
                counts = {"new": 0, "same": 0, "diff": 0}
                for entry in entries:
                    target = dm.target(self.lib, entry["rel"])
                    if target is None:
                        continue
                    try:
                        target_stat = os.stat(dm.lp(target))
                        is_regular_file = stat.S_ISREG(target_stat.st_mode)
                    except OSError:
                        target_stat = None
                        is_regular_file = False

                    if is_regular_file and target_stat is not None:
                        try:
                            same = target_stat.st_size == entry["size"]
                            if same:
                                same = (
                                    _cached_crc32_file(
                                        target, target_stat, crc_cache, crc_cache_dirty
                                    )
                                    == entry["crc"]
                                )
                        except OSError:
                            same = False
                        if (
                            not same
                            and entry["rel"].lower() in reduced_owned
                            and dm.is_texture(entry["rel"])
                        ):
                            same = True
                        state = "same" if same else "diff"
                    else:
                        state = "new"

                    counts[state] += 1
                    rows.append((entry["rel"], entry["size"], state))
                    entry_map[entry["rel"]] = entry["entry"]

                plan.append({
                    "path": path,
                    "name": meta["nombre"] or Path(path).stem,
                    "meta": meta,
                    "dims": dims,
                    "dims_ready": bool(texture_limit) or not self.pillow,
                    "rows": rows,
                    "entries": entry_map,
                    "counts": counts,
                })
            if crc_cache_dirty:
                _save_crc_cache(crc_cache)
            return plan, errors, texture_limit

        def done(result):
            plan, errors, analyzed_texture_limit = result
            current_texture_limit = self.tex_group.checkedId() if self.pillow else 0
            # Si el usuario cambió el modo durante el análisis, repetimos con el
            # ajuste actual para no mostrar estimaciones incompletas.
            if current_texture_limit != analyzed_texture_limit:
                self.load_zips(self.zip_paths)
                return
            self.zip_plan = plan
            self._render_zip()
            self.refresh_buttons()
            if errors:
                self.info("Problemas con algunos ZIP", "\n".join(errors), "error")

        self.run_bg(work, done, "Analizando ZIP...")

    def _on_tex_choice(self, value: int) -> None:
        self._save_cfg(tex_max=value)
        if self.zip_plan and value and any(
            not product.get("dims_ready", False) for product in self.zip_plan
        ):
            self.load_zips(self.zip_paths)
            return
        if self.zip_plan:
            self._render_zip()

    def _render_zip(self) -> None:
        plan = self.zip_plan
        limit = self.tex_group.checkedId() if self.pillow else 0
        products, total_new, total_same, total_diff = [], 0, 0, 0
        texture_count = old_size = new_size = 0
        for product in plan:
            counts, meta = product["counts"], product["meta"]
            bits = [f"{counts['new']} nuevos"]
            if counts["same"]:
                bits.append(f"{counts['same']} iguales")
            if counts["diff"]:
                bits.append(f"{counts['diff']} distintos")
            reduce, texture_note = set(), ""
            if limit:
                todo = {row[0] for row in product["rows"] if row[2] in ("new", "diff")}
                dims = [dim for dim in product["dims"] if dim[0] in todo]
                count, old, new = dm.estimate_reduction(dims, limit)
                if count:
                    reduce = {dim[0] for dim in dims if max(dim[1], dim[2]) > limit}
                    texture_note = (
                        f"Texturas: {count} se reducirán a máx. {limit} px "
                        f"({dm.human(old)} → ~{dm.human(new)})"
                    )
                    texture_count += count
                    old_size += old
                    new_size += new
            pid = meta.get("producto_id")
            if pid and meta.get("parte") and meta["parte"] > 1:
                pid = f"{pid} (parte {meta['parte']})"
            product_meta = {
                "nombre": product["name"],
                "zip": meta.get("zip_nombre"),
                "producto": pid,
                "estado": "por instalar",
                "tex": texture_note,
            }
            products.append({
                "key": product["path"],
                "name": product["name"],
                "rows": product["rows"],
                "reduce": reduce,
                "meta": product_meta,
                "summary": " · ".join(bits),
            })
            total_new += counts["new"]
            total_same += counts["same"]
            total_diff += counts["diff"]

        self.fill_tree(self.zip_tree, products, select_first=True)
        if not plan:
            self.zip_info.clear()
            self.install_button.setToolTip("Analiza uno o varios ZIP para comprobar qué archivos se pueden instalar.")
            return

        message = f"{len(plan)} ZIP · {total_new} archivos nuevos"
        if total_same:
            message += f" · {total_same} ya existen iguales"
        if total_diff:
            message += f" · {total_diff} existen distintos"
        if total_new == 0 and total_diff == 0:
            message += "\nTodo el contenido ya está instalado. No hay archivos que copiar."
            self.install_button.setToolTip(
                "No hay archivos nuevos ni diferentes. Todos los archivos del ZIP ya existen iguales en la biblioteca."
            )
        else:
            self.install_button.setToolTip(
                "Instala los archivos nuevos y permite reemplazar los que tienen contenido diferente."
            )
        if texture_count:
            message += (
                f"\nTexturas: {texture_count} se reducirán a máx. {limit} px · "
                f"{dm.human(old_size)} → ~{dm.human(new_size)}"
            )
        self.zip_info.setText(message)

    def on_install(self) -> None:
        plan = [
            product for product in self.zip_plan
            if product["counts"]["new"] or product["counts"]["diff"]
        ]
        if not plan:
            same_count = sum(
                product["counts"].get("same", 0) for product in self.zip_plan
            )
            if same_count:
                self.info(
                    "Nada que instalar",
                    f"El análisis encontró {same_count} archivos y todos ya existen "
                    "iguales en la biblioteca. No es necesario copiarlos otra vez.",
                )
            else:
                self.info(
                    "Nada que instalar",
                    "No hay archivos nuevos ni archivos diferentes que instalar.",
                )
            return

        new_count = sum(product["counts"]["new"] for product in plan)
        diff_count = sum(product["counts"]["diff"] for product in plan)
        max_side = (self.tex_group.checkedId() or None) if self.pillow else None
        overwrite = False
        if diff_count:
            choice = self.choose(
                "Archivos que ya existen",
                f"{diff_count} archivos ya existen con contenido DIFERENTE.\n\n"
                "Sobrescribir: primero se creará y verificará una copia de cada original "
                "en el respaldo de esta instalación.\n"
                "Omitir: esos archivos se dejarán como están.\n"
                "Si falla un respaldo, no se sobrescribirá ningún archivo del paquete.",
                [("Sobrescribir", "over"), ("Omitir", "skip"), ("Cancelar", None)],
                "warn",
                1,
            )
            if choice is None:
                return
            overwrite = choice == "over"

        todo = new_count + (diff_count if overwrite else 0)
        if todo == 0:
            self.info(
                "Nada que instalar",
                "Solo había archivos distintos y elegiste omitirlos.",
            )
            return
        if not diff_count and not self.confirm(
            "Instalar",
            f"Se instalarán {todo} archivos de {len(plan)} producto(s) en tu librería.",
            "Instalar",
        ):
            return

        def work():
            results, errors = [], []
            for product in plan:
                rows = product["rows"]
                items = [
                    (row[0], product["entries"][row[0]], row[2])
                    for row in rows
                ]
                meta = product["meta"]
                extra = {
                    "zip": product["path"],
                    "zip_nombre": meta.get("zip_nombre"),
                    "nombre_comercial": meta.get("nombre") or product["name"],
                    "producto_id": meta.get("producto_id"),
                    "parte": meta.get("parte"),
                    "global_id": meta.get("global_id"),
                    "product_store_idx": meta.get("product_store_idx"),
                    "product_file_guid": meta.get("product_file_guid"),
                    "product_tags": meta.get("product_tags", []),
                    "install_types": meta.get("install_types", []),
                    "user_order_date": meta.get("user_order_date"),
                    "installer_date": meta.get("installer_date"),
                }
                try:
                    result = dm.install_package_transaction(
                        self.lib,
                        product["path"],
                        items,
                        product["name"],
                        "ZIP: " + Path(product["path"]).name,
                        extra=extra,
                        overwrite=overwrite,
                        max_side=max_side,
                    )
                except Exception as exc:  # noqa: BLE001
                    errors.append(
                        f"{product['name']}: {type(exc).__name__}: {exc}"
                    )
                    continue

                if not result["escritos"]:
                    continue
                display_name = str(meta.get("nombre") or product["name"])
                results.append((
                    display_name,
                    len(result["escritos"]),
                    list(result["escritos"]),
                    result,
                ))
            return results, errors

        def done(result):
            results, errors = result
            if errors:
                self.info(
                    "Errores durante la instalación",
                    "\n".join(errors),
                    "error",
                )
            if results:
                installed = sum(row[1] for row in results)
                replaced = sum(len(row[3]["reemplazados"]) for row in results)
                note = f"Se instalaron {installed} archivos."
                if replaced:
                    note += (
                        f" Se reemplazaron {replaced} archivos; sus originales "
                        "quedaron respaldados y verificados para poder restaurarlos."
                    )
                saved = sum(row[3]["ahorro"] for row in results)
                if saved:
                    note += f" Texturas reducidas: ahorro de {dm.human(saved)}."
                entries = []
                for name, _count, rels, result_data in results:
                    extra_note = (
                        f"Texturas: {result_data['reducidas']} reducidas a máx. "
                        f"{max_side} px (ahorro {dm.human(result_data['ahorro'])})"
                        if result_data["reducidas"] else None
                    )
                    entries.append((name, rels, extra_note))
                LocationsDialog(
                    self, entries, "Instalado: dónde encontrarlo", note
                ).exec()
            elif not errors:
                self.info(
                    "Instalación terminada",
                    "No se instaló nada: los archivos ya estaban presentes o se omitieron.",
                )
            self.load_zips(self.zip_paths)

        self.run_bg(work, done, "Instalando y verificando respaldos...")
    def on_zip_remove(self) -> None:
        products = dm.load_products()
        targets, shared_total = [], 0
        for product in self.zip_plan:
            present = [row[0] for row in product["rows"] if row[2] in ("same", "diff")]
            zip_set = {row[0].lower() for row in product["rows"]}
            same = {
                name for name, data in products.items()
                if data["archivos"] and {rel.lower() for rel in data["archivos"]} <= zip_set
            }
            safe, shared = dm.split_shared(present, products, same)
            shared_total += len(shared)
            if safe:
                targets.append((product["name"], safe))
        if not targets:
            self.info(
                "Nada que quitar",
                "Ninguno de esos archivos se puede quitar (no están en la librería o son de otros productos).",
            )
            return
        total = sum(len(files) for _name, files in targets)
        message = f"Se moverán {total} archivos a cuarentena (se pueden restaurar)."
        if shared_total:
            message += f"\n{shared_total} archivos son de otros productos registrados y se respetan."
        message += "\nSi comparten archivos con productos sin registrar, también se irán."
        if not self.confirm("Quitar de la librería", message, "Mover a cuarentena", "warn"):
            return
        if not self.daz_ok():
            return

        def work():
            moved_all, errors_all = [], []
            for name, files in targets:
                _dest, moved, errors = dm.quarantine(self.lib, files, name)
                dm.forget(moved)
                moved_all.extend(moved)
                errors_all.extend(errors)
            return moved_all, errors_all

        def done(result):
            moved, errors = result
            notes = [f"{shared_total} archivos se respetaron (son de otros productos)."] if shared_total else []
            self._report_move(moved, errors, notes)
            self.load_zips(self.zip_paths)

        self.run_bg(work, done, "Moviendo archivos...")

    # -------------------------------------------------------- detección manual
    def on_base(self) -> None:
        if dm.BASELINE.exists() and not self.confirm(
            "Actualizar base",
            "Todo lo que hay ahora en la librería (incluido lo que no hayas revisado) "
            "pasará a ser lo que quieres conservar.",
            "Actualizar",
            "warn",
        ):
            return

        def work():
            snapshot = dm.scan(self.lib)
            dm.save_baseline(snapshot)
            return len(snapshot)

        def done(count):
            self.pending = {}
            self._clear(self.new_tree)
            self.new_info.setText(
                f"Base guardada con {count} archivos. Ya puedes instalar un asset a mano."
            )
            self.refresh_buttons()

        self.run_bg(work, done, "Escaneando la librería...")

    def on_detect(self) -> None:
        def work():
            baseline = dm.load_baseline()
            if baseline is None:
                return None
            current = dm.scan(self.lib)
            new = sorted(value[0] for key, value in current.items() if key not in baseline)
            changed = sorted(
                value[0] for key, value in current.items()
                if key in baseline and (baseline[key][1], baseline[key][2]) != (value[1], value[2])
            )
            gone = [key for key in baseline if key not in current]
            sizes = {rel: current[rel.lower()][1] for rel in new}
            return {
                "base": baseline,
                "cur": current,
                "new": new,
                "changed": changed,
                "gone": gone,
                "sizes": sizes,
            }

        def done(result):
            if result is None:
                self.info("Falta la base", "Primero pulsa «1. Crear / actualizar base».")
                return
            self.pending = result
            self.refresh_buttons()
            self._clear(self.new_tree)
            extra = ""
            if result["changed"]:
                extra += (
                    f"  {len(result['changed'])} archivos existentes fueron sobrescritos (no se tocarán)."
                )
            if result["gone"]:
                extra += f"  {len(result['gone'])} archivos de la base ya no existen."
            if not result["new"]:
                self.pending = {}
                self.refresh_buttons()
                self.new_info.setText("No hay archivos nuevos respecto a la base." + extra)
                return
            total = sum(result["sizes"].values())
            self.new_info.setText(
                f"{len(result['new'])} archivos nuevos ({dm.human(total)})." + extra
            )
            name = guess_name(result["new"], self.lib) or "Instalación detectada"
            rows = [(rel, result["sizes"][rel], "new") for rel in result["new"]]
            self.fill_tree(
                self.new_tree,
                [{
                    "key": "detectada",
                    "name": name,
                    "rows": rows,
                    "summary": "pendiente de decidir",
                    "meta": {"nombre": name, "estado": "pendiente de decidir"},
                }],
                select_first=True,
            )

        self.run_bg(work, done, "Comparando con la base...")

    def _suggest_name(self) -> str:
        return guess_name(self.pending["new"], self.lib) or f"instalacion_{dm.stamp()}"

    def on_keep(self) -> None:
        pending = self.pending
        if not pending.get("new"):
            return
        name = self.ask_text(
            "Conservar como producto",
            f"Nombre para identificar estos {len(pending['new'])} archivos:",
            self._suggest_name(),
        )
        if name is None:
            return
        name = name.strip() or self._suggest_name()

        def work():
            commercial_name = guess_name(pending["new"], self.lib)
            saved = dm.save_product(
                name,
                pending["new"],
                "instalación detectada",
                extra={"nombre_comercial": commercial_name or name},
            )
            new_baseline = {key: value for key, value in pending["base"].items() if key in pending["cur"]}
            for rel in pending["new"] + pending["changed"]:
                new_baseline[rel.lower()] = pending["cur"][rel.lower()]
            dm.save_baseline(new_baseline)
            return saved

        def done(saved):
            self.pending = {}
            self._clear(self.new_tree)
            saved_data = dm.load_products().get(saved, {})
            label = self._product_label(saved, saved_data)
            self.new_info.setText(f"Producto «{label}» conservado y añadido a la base.")
            self.refresh_buttons()

        self.run_bg(work, done, "Guardando...")

    def on_discard(self) -> None:
        pending = self.pending
        if not pending.get("new"):
            return
        name = self.ask_text(
            "Mandar a cuarentena",
            f"Se moverán {len(pending['new'])} archivos a cuarentena (podrás restaurarlos). "
            "Nombre de la carpeta:",
            self._suggest_name(),
        )
        if name is None:
            return
        name = name.strip() or self._suggest_name()

        def work():
            _dest, moved, errors = dm.quarantine(self.lib, pending["new"], name)
            dm.forget(moved)
            return moved, errors

        def done(result):
            moved, errors = result
            self.pending = {}
            self._clear(self.new_tree)
            self.new_info.setText(f"{len(moved)} archivos movidos a cuarentena.")
            self.refresh_buttons()
            self._report_move(moved, errors)

        self.run_bg(work, done, "Moviendo archivos...")

    # -------------------------------------------------------------- productos
    def refresh_products(self) -> None:
        selected = self.root_of(self.prod_tree)

        def work():
            output = []
            for name, data in sorted(dm.load_products().items()):
                rows, missing, total = [], 0, 0
                for rel in data["archivos"]:
                    target = dm.target(self.lib, rel)
                    try:
                        size = os.stat(dm.lp(target)).st_size if target else 0
                        state = "present" if target and dm.isfile(target) else "missing"
                    except OSError:
                        size, state = 0, "missing"
                    missing += state == "missing"
                    total += size
                    rows.append((rel, size, state))

                date_text, state_text = data.get("fecha", ""), data.get("estado")
                tag = "product"
                if state_text == "prueba":
                    days = dm.days_since(date_text)
                    summary = f"en prueba · {date_text[:10]}" + (f" ({days} d)" if days else "")
                    tag = "prueba"
                elif state_text == "conservado":
                    summary = f"conservado · {date_text[:10]}"
                else:
                    summary = date_text
                if missing:
                    summary += f" · {missing} faltan"

                texture_data = data.get("texturas")
                texture_note = (
                    f"Texturas reducidas a máx. {texture_data['max']} px: "
                    f"{texture_data['reducidas']} archivos, ahorro {dm.human(texture_data['ahorro'])}"
                    if texture_data else ""
                )
                product_id = data.get("producto_id")
                if product_id and data.get("parte") and data["parte"] > 1:
                    product_id = f"{product_id} (parte {data['parte']})"
                display_name = self._product_label(name, data)
                meta = {
                    "nombre": display_name,
                    "zip": data.get("zip_nombre"),
                    "producto": product_id,
                    "fecha": date_text,
                    "estado": {"prueba": "en prueba", "conservado": "conservado"}.get(state_text),
                    "tam": total,
                    "tex": texture_note,
                }
                output.append({
                    "key": name,
                    "name": display_name,
                    "rows": rows,
                    "summary": summary,
                    "tag": tag,
                    "meta": meta,
                    "_status_priority": {"prueba": 0, "conservado": 1}.get(state_text, 2),
                })
            output.sort(
                key=lambda product: (
                    product["_status_priority"],
                    product["name"].casefold(),
                    str(product["key"]).casefold(),
                )
            )
            for product in output:
                product.pop("_status_priority", None)
            return output

        def done(products):
            self.fill_tree(self.prod_tree, products)
            if selected:
                self._select_tree_root(self.prod_tree, selected)

        self.run_bg(work, done, "Leyendo productos...")

    @staticmethod
    def _select_tree_root(tree: QTreeWidget, key: str) -> None:
        for index in range(tree.topLevelItemCount()):
            item = tree.topLevelItem(index)
            if item.data(0, Qt.ItemDataRole.UserRole) == key:
                tree.setCurrentItem(item)
                return

    def on_prod_keep(self) -> None:
        name = self.root_of(self.prod_tree)
        data = dm.load_products().get(name) if name else None
        if data is None:
            self.info("Productos", "Elige un producto de la lista.")
            return
        label = self._product_label(name, data)
        if data.get("estado") == "conservado":
            self.info("Productos", f"«{label}» ya está conservado.")
            return

        def work():
            return dm.accept_product(self.lib, name)

        def done(_result):
            self.refresh_products()
            self.info(
                "Producto conservado",
                f"«{label}» quedó conservado. La BASE se actualizó con sus archivos "
                "en este momento, no durante la instalación de prueba.",
            )

        self.run_bg(work, done, "Conservando producto y actualizando BASE...")

    def on_prod_remove(self) -> None:
        name = self.root_of(self.prod_tree)
        if name is None:
            self.info("Productos", "Elige un producto de la lista.")
            return
        products = dm.load_products()
        if name not in products:
            self.refresh_products()
            return

        product_data = products[name]
        label = self._product_label(name, product_data)
        installation_id = product_data.get("instalacion_id")
        if installation_id:
            owned_count = len(product_data.get("archivos", []))
            message = (
                f"Se desinstalará «{label}» mediante su registro de instalación.\n\n"
                f"Se revisarán {owned_count} archivos:\n"
                "• Los archivos nuevos que sigan intactos se retirarán.\n"
                "• Los archivos reemplazados recuperarán su respaldo verificado.\n"
                "• Los archivos modificados externamente se conservarán y se informará del conflicto.\n"
                "• Los archivos compartidos con otros productos se respetarán."
            )
            if not self.confirm("Desinstalar y restaurar", message, "Desinstalar", "warn"):
                return
            if not self.daz_ok():
                return

            def work():
                return dm.rollback_installation(
                    self.lib, installation_id, remove_product_record=True
                )

            def done(result):
                if result["conflictos"]:
                    details = "\n".join(result["conflictos"][:8])
                    if len(result["conflictos"]) > 8:
                        details += f"\n… y {len(result['conflictos']) - 8} conflictos más."
                    self.info(
                        "Reversión incompleta",
                        "Algunos archivos habían cambiado desde la instalación y se conservaron "
                        "para evitar borrar modificaciones externas.\n\n"
                        + details
                        + "\n\nEl registro del producto se mantiene para que puedas revisar "
                        "la operación.",
                        "warn",
                    )
                else:
                    message = (
                        f"«{label}» se desinstaló. "
                        f"Restaurados: {len(result['restaurados'])}; "
                        f"archivos nuevos retirados: {len(result['eliminados'])}."
                    )
                    if result["compartidos"]:
                        message += (
                            f" Se conservaron {len(result['compartidos'])} archivos "
                            "compartidos con otros productos."
                        )
                    self.info("Desinstalación completada", message)
                self.refresh_products()

            self.run_bg(work, done, "Restaurando el estado anterior...")
            return

        safe, shared = dm.split_shared(products[name]["archivos"], products, {name})
        existing = [rel for rel in safe if dm.exists_rel(self.lib, rel)]
        if not existing:
            self.info("Productos", "No quedan archivos de este producto en la librería.")
            return

        existing_set = set(existing)
        notes, detail = [], []
        message = f"Se moverán {len(existing)} archivos de «{label}» a cuarentena."
        gone = [rel for rel in safe if rel not in existing_set]
        if gone:
            notes.append(f"{len(gone)} archivos del producto ya no estaban en la librería.")
            detail.extend(f"YA NO ESTABA  {rel}" for rel in gone)
        if shared:
            owners = sorted({owner for values in shared.values() for owner in values})
            message += f"\n{len(shared)} archivos también son de otros productos y se respetan."
            notes.append(
                f"{len(shared)} archivos se respetaron porque también son de: {', '.join(owners)}."
            )
            detail.extend(
                f"RESPETADO (de {', '.join(owners_list)})  {rel}"
                for rel, owners_list in shared.items()
            )
        views = dm.daz_view(existing)
        if views:
            message += "\n\nEn Daz Studio:\n" + "\n".join(
                "  " + dm.daz_path(self.lib.name, view["ruta"]) for view in views[:4]
            )
        if not self.confirm("Desinstalar", message, "Desinstalar", "warn"):
            return
        if not self.daz_ok():
            return

        def work():
            _dest, moved, errors = dm.quarantine(self.lib, existing, label)
            dm.forget(moved)
            return moved, errors

        def done(result):
            moved, errors = result
            self._report_move(moved, errors, notes, detail)
            self.refresh_products()

        self.run_bg(work, done, "Moviendo archivos...")

    def on_prod_where(self) -> None:
        name = self.root_of(self.prod_tree)
        rels = self.prod_tree._rels.get(name) if name else None
        if not rels:
            self.info("Productos", "Elige un producto de la lista.")
            return
        data = dm.load_products().get(name, {})
        label = self._product_label(name, data)
        LocationsDialog(self, [(label, rels, None)], f"Dónde está: {label}").exec()

    def on_prod_reduce(self) -> None:
        name = self.root_of(self.prod_tree)
        rels = self.prod_tree._rels.get(name) if name else None
        if not rels:
            self.info("Productos", "Elige un producto de la lista.")
            return
        label = self._product_label(name, dm.load_products().get(name, {}))
        limit = self.choose(
            "Reducir texturas",
            f"Tamaño máximo para las texturas de «{label}».\n"
            "Se comprimen en su sitio, sin respaldo (puedes volver a sacarlas del ZIP original).",
            [("2048 px", 2048), ("1024 px", 1024), ("Cancelar", None)],
            "ask",
            0,
        )
        if limit is None:
            return

        def done(result):
            big = result["grandes"]
            if not big:
                self.info(
                    "Reducir texturas",
                    f"Ninguna textura de este producto supera {limit} px ({result['total']} revisadas).",
                )
                return
            old = sum(item["tam"] for item in big)
            new = sum(item["nuevo"] for item in big)
            if self.confirm(
                "Reducir texturas",
                f"{len(big)} de {result['total']} texturas superan {limit} px.\n"
                f"{dm.human(old)} → ~{dm.human(new)} (ahorro ~{dm.human(old - new)}).\n\n"
                "Sin respaldo. ¿Continuar?",
                "Reducir",
                "warn",
            ) and self.daz_ok():
                self._tex_compress([item["rel"] for item in big], limit)

        self.run_bg(
            lambda: dm.scan_textures(self.lib, limit, only=rels),
            done,
            "Revisando texturas...",
        )

    def on_prod_restore(self) -> None:
        name = self.root_of(self.prod_tree)
        data = dm.load_products().get(name) if name else None
        if data is None:
            self.info("Productos", "Elige un producto de la lista.")
            return
        label = self._product_label(name, data)
        if not data.get("zip"):
            self.info(
                "Restaurar texturas",
                "Este producto no viene de un ZIP instalado con esta herramienta: no hay de dónde restaurar.",
                "warn",
            )
            return
        if not data.get("texturas"):
            self.info("Restaurar texturas", "No hay texturas reducidas registradas para este producto.")
            return
        if not os.path.isfile(data["zip"]):
            self.info("Restaurar texturas", f"No puedo restaurar: el ZIP original ya no está en:\n{data['zip']}", "warn")
            return
        if not self.confirm(
            "Restaurar texturas",
            f"Se volverán a extraer del ZIP las texturas originales de «{label}».\n"
            "Ocuparán más espacio otra vez.",
            "Restaurar",
        ):
            return
        if not self.daz_ok():
            return

        def done(result):
            if result is None:
                self.info("Restaurar texturas", "No se encontró el ZIP original.", "warn")
                return
            count, errors = result
            message = f"Se restauraron {count} texturas a su tamaño original."
            if errors:
                message += f"\n{len(errors)} no se pudieron restaurar (¿en uso?). Ejemplo: {errors[0][0]}"
            self.info("Restaurar texturas", message, "warn" if errors else "info")
            self.refresh_products()

        self.run_bg(lambda: dm.restore_textures(self.lib, data), done, "Restaurando texturas...")

    # --------------------------------------------------------------- texturas
    def _tex_compress(
        self,
        rels: list[str],
        limit: int,
        after: Optional[Callable[[Any], None]] = None,
    ) -> None:
        self.cancel_ev = threading.Event()
        event = self.cancel_ev

        def done(result):
            lines = [
                f"Se redujeron {result['hechas']} texturas · ahorro {dm.human(result['ahorro'])}."
            ]
            if result["cancelado"]:
                lines.append("Cancelaste a mitad: lo ya reducido se queda así; el resto sigue igual.")
            if result["errores"]:
                lines.append(
                    f"{len(result['errores'])} no se pudieron reducir (¿en uso?). "
                    f"Ejemplo: {result['errores'][0][0]}"
                )
            self.info("Texturas", "\n".join(lines), "warn" if result["errores"] else "info")
            if after:
                after(result)
            if self.tabs.currentWidget() is self.products_tab:
                self.refresh_products()

        self.run_bg(
            lambda: dm.compress_textures(self.lib, rels, limit, cancel=event),
            done,
            "Reduciendo texturas...",
        )
        self.cancel_button.setVisible(True)

    def _tex_limit_changed(self, value: int) -> None:
        self._save_cfg(tex_scan=value)
        self.tex_found = None
        self._clear(self.tex_tree)
        self.tex_info.clear()
        self.refresh_buttons()

    def on_tex_scan(self) -> None:
        limit = self.scan_group.checkedId()

        def done(result):
            big = result["grandes"]
            self.tex_found = dict(result, limit=limit)
            self.refresh_buttons()
            if not big:
                self._clear(self.tex_tree)
                self.tex_info.setText(
                    f"Ninguna de las {result['total']} texturas supera {limit} px. No hay nada que reducir."
                )
                return
            groups: dict[tuple[int, str], list[dict[str, Any]]] = {}
            for item in big:
                maximum = max(item["w"], item["h"])
                key = (
                    (0, "Más de 4096 px (8K o más)")
                    if maximum > 4096
                    else (1, "De 2049 a 4096 px (4K)")
                    if maximum > 2048
                    else (2, "De 1025 a 2048 px (2K)")
                )
                groups.setdefault(key, []).append(item)
            products = []
            for key in sorted(groups):
                items = groups[key]
                old = sum(item["tam"] for item in items)
                new = sum(item["nuevo"] for item in items)
                rows = [
                    (
                        item["rel"],
                        item["tam"],
                        "reducir",
                        f"{item['w']}×{item['h']} → ~{dm.human(item['nuevo'])}",
                    )
                    for item in items
                ]
                products.append({
                    "key": key[1],
                    "name": key[1],
                    "rows": rows,
                    "summary": f"ahorro ~{dm.human(old - new)}",
                })
            self.fill_tree(self.tex_tree, products)
            old = sum(item["tam"] for item in big)
            new = sum(item["nuevo"] for item in big)
            self.tex_info.setText(
                f"{len(big)} de {result['total']} texturas superan {limit} px · "
                f"{dm.human(old)} → ~{dm.human(new)} (ahorro ~{dm.human(old - new)})"
            )

        self.run_bg(lambda: dm.scan_textures(self.lib, limit), done, "Escaneando texturas...")

    def on_tex_reduce(self) -> None:
        found = self.tex_found
        if not found or not found["grandes"]:
            return
        big, limit = found["grandes"], found["limit"]
        old = sum(item["tam"] for item in big)
        new = sum(item["nuevo"] for item in big)
        if not self.confirm(
            "Reducir texturas",
            f"Se comprimirán {len(big)} texturas a máx. {limit} px EN SU SITIO, sin respaldo.\n"
            f"{dm.human(old)} → ~{dm.human(new)}.\n\n"
            "Si lo necesitas, «Restaurar texturas» las vuelve a sacar del ZIP.",
            "Reducir",
            "warn",
        ):
            return
        if not self.daz_ok():
            return

        def after(_result):
            self.tex_found = None
            self._clear(self.tex_tree)
            self.tex_info.setText("Hecho. Vuelve a escanear para comprobar el resultado.")
            self.refresh_buttons()

        self._tex_compress([item["rel"] for item in big], limit, after)

    # --------------------------------------------------- verificar, buscar, limpiar
    def on_prod_verify(self) -> None:
        name = self.root_of(self.prod_tree)
        products = dm.load_products()
        if name is None or name not in products:
            self.info("Productos", "Elige un producto de la lista.")
            return

        label = self._product_label(name, products[name])

        def work():
            return label, products[name], dm.leftovers(
                self.lib, products[name]["archivos"], products, {name}
            )

        def done(result):
            product_name, data, leftover = result
            remaining, shared = leftover["quedan"], leftover["compartidos"]
            lines = [f"«{product_name}»: {len(data['archivos'])} archivos registrados."]
            if remaining:
                lines.append(f"{len(remaining)} siguen en tu librería (se quitan con «Desinstalar»).")
            if shared:
                lines.append(f"{len(shared)} son compartidos con otros productos y se respetan.")
            if not remaining and not shared:
                lines.append("Ya no queda ninguno en tu librería.")
            lines.append(
                "\nSi el asset sigue apareciendo en Daz Studio, usa «Buscar archivos…» con su nombre. "
                "Si solo ves el icono, puede ser la base Smart Content de Daz (Content DB Editor)."
            )
            try:
                report = dm.DATA_DIR / "ultimo_informe.txt"
                report.write_text(
                    "\n".join(
                        [f"Verificación de {product_name}"]
                        + [f"QUEDA  {rel}" for rel in remaining]
                        + [f"COMPARTIDO  {rel}  <- {', '.join(owners)}" for rel, owners in shared.items()]
                    ),
                    encoding="utf-8",
                )
            except OSError:
                pass
            self.info("Verificar restos", "\n".join(lines), "warn" if remaining else "info")

        self.run_bg(work, done, "Verificando producto...")

    def on_search(self) -> None:
        keyword = self.ask_text(
            "Buscar archivos en la librería",
            "Escribe parte del nombre del asset (o su número de producto). "
            "Se buscarán rutas que contengan ese texto:",
            "",
        )
        if keyword is None:
            return
        keyword = keyword.strip()
        if len(keyword) < 3:
            self.info("Buscar", "Escribe al menos 3 letras.")
            return

        def work():
            rows = []
            for rel in dm.search_files(self.lib, keyword):
                try:
                    size = os.stat(dm.lp(self.lib / rel)).st_size
                except OSError:
                    size = 0
                rows.append((rel, size, "present"))
            return rows

        def done(rows):
            if not rows:
                self.info("Buscar", f"No hay archivos con «{keyword}» en su ruta.")
            else:
                dialog = SearchResultsDialog(self, keyword, rows)
                dialog.exec()

        self.run_bg(work, done, "Buscando archivos...")

    def on_clean_empty(self) -> None:
        def work():
            return dm.pending_empty_dirs(self.lib)

        def done(directories):
            if not directories:
                self.info(
                    "Carpetas vacías",
                    "No hay carpetas pendientes.\n\nAl desinstalar, las carpetas que quedan vacías "
                    "ya se borran solas. Aquí solo aparecen las que no se pudieron borrar en su "
                    "momento (archivos en uso) y ya están vacías. Las carpetas vacías que existían "
                    "antes nunca se tocan.",
                )
                return
            examples = "\n".join(
                "  " + os.path.relpath(path, self.lib).replace("\\", "/")
                for path in directories[:10]
            )
            more = f"\n  … y {len(directories) - 10} más" if len(directories) > 10 else ""
            if self.confirm(
                "Carpetas vacías",
                f"{len(directories)} carpetas que esta herramienta dejó pendientes ya están vacías:\n\n"
                f"{examples}{more}",
                "Borrarlas",
                "warn",
            ):
                count = dm.remove_pending_dirs(self.lib, directories)
                self.info("Listo", f"Se borraron {count} carpetas vacías.")

        self.run_bg(work, done, "Buscando carpetas vacías...")

    # --------------------------------------------------------------- cuarentena
    def refresh_quarantine(self) -> None:
        quarantine_days = self._cfg_int("dias_cuarentena", 30)

        def work():
            output, total_size = [], 0
            folders = sorted(
                (path for path in dm.QUARANTINE.iterdir() if path.is_dir()),
                reverse=True,
            )
            for folder in folders:
                rows, size_sum = [], 0
                top = dm.lp(folder)
                for root, _directories, files in os.walk(top):
                    for filename in files:
                        full = os.path.join(root, filename)
                        try:
                            size = os.stat(full).st_size
                        except OSError:
                            size = 0
                        size_sum += size
                        rows.append((
                            os.path.relpath(full, top).replace("\\", "/"),
                            size,
                            "present",
                        ))
                days = dm.quarantine_age(folder)
                when = "hoy" if days == 0 else "hace 1 día" if days == 1 else f"hace {days} días"
                output.append({
                    "key": folder.name,
                    "name": folder.name,
                    "rows": rows,
                    "summary": when,
                    "dias": days,
                    "tag": "prueba" if days >= quarantine_days else "product",
                })
                total_size += size_sum
            return output, total_size

        def done(result):
            products, total = result
            self.fill_tree(self.q_tree, products)
            if not products:
                self.q_info.setText("La cuarentena está vacía.")
                return
            old_count = sum(1 for item in products if item["dias"] >= quarantine_days)
            message = f"{len(products)} carpetas · {dm.human(total)} en total"
            if old_count:
                message += f" · {old_count} con {quarantine_days} días o más (en amarillo)"
            self.q_info.setText(message)

        self.run_bg(work, done, "Leyendo cuarentena...")

    def on_q_purge(self) -> None:
        default_days = self._cfg_int("dias_cuarentena", 30)
        text, accepted = QInputDialog.getText(
            self,
            "Vaciar cuarentena antigua",
            "Se eliminarán DEFINITIVAMENTE las carpetas con al menos estos días de antigüedad:",
            QLineEdit.EchoMode.Normal,
            str(default_days),
        )
        if not accepted:
            return
        try:
            days = int(text.strip())
            if days < 0:
                raise ValueError
        except ValueError:
            self.info("Vaciar antiguas", "Escribe un número de días (por ejemplo 30).", "warn")
            return

        def done(old):
            if not old:
                self.info("Vaciar antiguas", f"No hay carpetas con {days} días o más.")
                return
            total = sum(item["tam"] for item in old)
            if self.choose(
                "Vaciar antiguas",
                f"{len(old)} carpeta(s) con {days} días o más ({dm.human(total)}) "
                "se eliminarán para siempre. No se puede deshacer.",
                [("Eliminar", True), ("Cancelar", False)],
                "error",
                1,
            ) is True:
                self._purge_quarantine(days)

        self.run_bg(
            lambda: [item for item in dm.quarantine_info() if item["dias"] >= days],
            done,
            "Calculando...",
        )

    def _purge_quarantine(self, days: int) -> None:
        def done(result):
            count, freed = result
            self.info("Cuarentena", f"Se eliminaron {count} carpeta(s) y se liberaron {dm.human(freed)}.")
            if self.tabs.currentWidget() is self.quarantine_tab:
                self.refresh_quarantine()

        self.run_bg(lambda: dm.purge_quarantine(days), done, "Vaciando cuarentena...")

    def on_q_restore(self) -> None:
        key = self.root_of(self.q_tree)
        if key is None:
            self.info("Cuarentena", "Elige una carpeta de la lista.")
            return
        folder = dm.QUARANTINE / key

        def work():
            return dm.restore_quarantine(self.lib, folder)

        def done(result):
            restored, skipped, errors = result
            message = f"Se restauraron {len(restored)} archivos."
            if skipped:
                message += f"\n{len(skipped)} ya existían en la librería y se dejaron en cuarentena."
            if errors:
                message += f"\n{len(errors)} no se pudieron restaurar (¿en uso?)."
            message += "\n\nConsejo: usa «Detección manual» para volver a registrarlos como producto."
            self.info("Restaurado", message)
            self.refresh_quarantine()

        self.run_bg(work, done, "Restaurando...")

    def on_q_delete(self) -> None:
        key = self.root_of(self.q_tree)
        if key is None:
            self.info("Cuarentena", "Elige una carpeta de la lista.")
            return
        if not self.confirm(
            "Eliminar definitivamente",
            f"Se borrará para siempre:\n{key}\n\nEsto NO se puede deshacer.",
            "Eliminar",
            "error",
        ):
            return
        folder = dm.QUARANTINE / key

        def work():
            shutil.rmtree(dm.lp(folder), ignore_errors=True)

        self.run_bg(work, lambda _result: self.refresh_quarantine(), "Eliminando...")

    def closeEvent(self, event) -> None:
        if self.busy:
            QMessageBox.warning(
                self,
                "Tarea en curso",
                "Espera a que termine la operación antes de cerrar Daz Manager.",
            )
            event.ignore()
            return
        self.thread_pool.clear()
        super().closeEvent(event)


def main(argv: Optional[list[str]] = None) -> int:
    args = list(sys.argv if argv is None else argv)
    app = QApplication(args)
    app.setApplicationName("Daz Asset Manager")
    app.setOrganizationName("YagiSenpai")
    window = DazManagerWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
