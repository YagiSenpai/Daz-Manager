#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Primera GUI PySide6: explorador compacto de la biblioteca DAZ.

Esta pantalla es un prototipo funcional e independiente de la GUI Tkinter
anterior. Solo navega y muestra información; no modifica archivos DAZ.
"""
from __future__ import annotations

import json
import os
import sys
from collections import OrderedDict
from pathlib import Path
from typing import Optional

from PySide6.QtCore import (
    QDir,
    QObject,
    QSize,
    Qt,
    QSortFilterProxyModel,
    QRunnable,
    QThreadPool,
    Signal,
    Slot,
    QUrl,
)
from PySide6.QtGui import (
    QDesktopServices,
    QIcon,
    QImage,
    QImageReader,
    QPalette,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFileSystemModel,
    QFrame,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTreeView,
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QStyleFactory,
)

from core import manager as dm


THUMBNAIL_SIZE = 44
THUMBNAIL_CACHE_LIMIT = 160
THUMBNAIL_PENDING_LIMIT = 48
DEFAULT_LIBRARY = Path(r"C:\Users\Public\Documents\My DAZ 3D Library")


def is_preview_sidecar(filename: str) -> bool:
    """Indica si un PNG es una miniatura auxiliar y no un asset independiente."""
    name = filename.casefold()
    return name.endswith(".duf.png") or name.endswith(".tip.png")


def find_asset_thumbnail(asset_path: str) -> Optional[str]:
    """Devuelve la miniatura .duf.png asociada, si existe.

    No busca recursivamente ni inspecciona otras carpetas: solo consulta los
    dos nombres laterales definidos junto al archivo .duf.
    """
    asset = Path(asset_path)
    if asset.suffix.casefold() != ".duf":
        return None

    preview = Path(str(asset) + ".png")
    if preview.is_file():
        return str(preview)

    return None


def format_size(size: int) -> str:
    value = float(max(0, size))
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


class _ThumbnailSignals(QObject):
    loaded = Signal(str, QImage)


class _ThumbnailTask(QRunnable):
    """Lee y reduce una imagen fuera del hilo de la interfaz."""

    def __init__(self, path: str, signals: _ThumbnailSignals) -> None:
        super().__init__()
        self.path = path
        self.signals = signals

    def run(self) -> None:
        image = QImage()
        try:
            reader = QImageReader(self.path)
            reader.setAutoTransform(True)
            original = reader.size()
            if original.isValid() and (
                original.width() > THUMBNAIL_SIZE
                or original.height() > THUMBNAIL_SIZE
            ):
                scaled = original.scaled(
                    QSize(THUMBNAIL_SIZE, THUMBNAIL_SIZE),
                    Qt.AspectRatioMode.KeepAspectRatio,
                )
                reader.setScaledSize(scaled)
            image = reader.read()
        except Exception:
            image = QImage()

        self.signals.loaded.emit(self.path, image)


class ThumbnailFileSystemModel(QFileSystemModel):
    """Modelo de archivos con miniaturas bajo demanda y caché acotada.

    QFileSystemModel enumera directorios de forma diferida. Este modelo no
    escanea la librería completa y solo solicita una imagen cuando la vista
    consulta DecorationRole para una fila visible.
    """

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setFilter(QDir.Filter.AllEntries | QDir.Filter.NoDotAndDotDot)
        self.setOption(
            QFileSystemModel.Option.DontUseCustomDirectoryIcons,
            True,
        )

        self._cache: OrderedDict[str, QIcon] = OrderedDict()
        self._failed: OrderedDict[str, None] = OrderedDict()
        self._in_flight: set[str] = set()
        self._signals = _ThumbnailSignals(self)
        self._signals.loaded.connect(
            self._on_thumbnail_loaded,
            Qt.ConnectionType.QueuedConnection,
        )

        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(2)
        self._pool.setExpiryTimeout(30000)

    @staticmethod
    def _cache_key(path: str) -> str:
        return os.path.normcase(os.path.abspath(path))

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if (
            index.isValid()
            and index.column() == 0
            and role == Qt.ItemDataRole.DecorationRole
            and not self.isDir(index)
            and self.fileName(index).casefold().endswith(".duf")
        ):
            asset_path = self.filePath(index)
            thumbnail = find_asset_thumbnail(asset_path)
            if thumbnail:
                key = self._cache_key(thumbnail)
                icon = self._cache.get(key)
                if icon is not None:
                    self._cache.move_to_end(key)
                    return icon
                if key not in self._failed:
                    self._request_thumbnail(thumbnail)

        return super().data(index, role)

    def _request_thumbnail(self, path: str) -> None:
        key = self._cache_key(path)
        if key in self._in_flight or len(self._in_flight) >= THUMBNAIL_PENDING_LIMIT:
            return

        self._in_flight.add(key)
        self._pool.start(_ThumbnailTask(path, self._signals))

    @Slot(str, QImage)
    def _on_thumbnail_loaded(self, path: str, image: QImage) -> None:
        key = self._cache_key(path)
        self._in_flight.discard(key)

        if not image.isNull():
            icon = QIcon(QPixmap.fromImage(image))
            self._cache[key] = icon
            self._cache.move_to_end(key)
            self._failed.pop(key, None)
            while len(self._cache) > THUMBNAIL_CACHE_LIMIT:
                self._cache.popitem(last=False)
        else:
            # Evita volver a intentar en cada repintado una miniatura dañada.
            self._failed[key] = None
            self._failed.move_to_end(key)
            while len(self._failed) > THUMBNAIL_CACHE_LIMIT:
                self._failed.popitem(last=False)

        index = self.index(str(Path(path).with_suffix("")))
        if index.isValid():
            self.dataChanged.emit(
                index,
                index,
                [Qt.ItemDataRole.DecorationRole],
            )

    @property
    def thumbnail_cache_size(self) -> int:
        return len(self._cache)

    @property
    def thumbnail_pending_count(self) -> int:
        return len(self._in_flight)


class FolderOnlyProxyModel(QSortFilterProxyModel):
    """Proxy que presenta exclusivamente carpetas en el árbol lateral."""

    def filterAcceptsRow(self, source_row: int, source_parent) -> bool:
        model = self.sourceModel()
        if model is None:
            return False
        index = model.index(source_row, 0, source_parent)
        return index.isValid() and model.isDir(index)


class AssetListProxyModel(QSortFilterProxyModel):
    """Oculta los PNG auxiliares y filtra por nombre dentro de la carpeta actual."""

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.setFilterKeyColumn(0)
        self.setDynamicSortFilter(True)

    def filterAcceptsRow(self, source_row: int, source_parent) -> bool:
        model = self.sourceModel()
        if model is None:
            return False

        index = model.index(source_row, 0, source_parent)
        if not index.isValid():
            return False

        if not model.isDir(index) and is_preview_sidecar(model.fileName(index)):
            return False

        return super().filterAcceptsRow(source_row, source_parent)


class ExplorerWindow(QMainWindow):
    """Ventana inicial de Daz Manager: localizar assets con ayuda visual."""

    def __init__(
        self,
        library: Optional[str | Path] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Daz Manager")
        self.resize(1120, 760)
        self.setMinimumSize(850, 560)

        self._library_path: Optional[Path] = None
        self._current_directory: Optional[Path] = None

        self._configure_style()
        self._build_ui()
        self._connect_signals()

        selected = Path(library) if library else self._configured_library()
        if selected is None and DEFAULT_LIBRARY.is_dir():
            selected = DEFAULT_LIBRARY
        if selected is not None and selected.is_dir():
            self.set_library(selected)
        else:
            self.statusBar().showMessage(
                "Selecciona tu biblioteca DAZ para empezar a explorar."
            )

    def _configure_style(self) -> None:
        app = QApplication.instance()
        if app is None:
            return

        app.setStyle(QStyleFactory.create("Fusion"))
        palette = QPalette()
        palette.setColor(QPalette.ColorRole.Window, Qt.GlobalColor.darkGray)
        palette.setColor(QPalette.ColorRole.WindowText, Qt.GlobalColor.white)
        palette.setColor(QPalette.ColorRole.Base, Qt.GlobalColor.black)
        palette.setColor(QPalette.ColorRole.AlternateBase, Qt.GlobalColor.darkGray)
        palette.setColor(QPalette.ColorRole.Text, Qt.GlobalColor.white)
        palette.setColor(QPalette.ColorRole.Button, Qt.GlobalColor.darkGray)
        palette.setColor(QPalette.ColorRole.ButtonText, Qt.GlobalColor.white)
        palette.setColor(QPalette.ColorRole.Highlight, Qt.GlobalColor.darkCyan)
        palette.setColor(QPalette.ColorRole.HighlightedText, Qt.GlobalColor.white)
        app.setPalette(palette)

        app.setStyleSheet(
            """
            QMainWindow, QWidget { background: #25272d; color: #e6e7eb; }
            QLineEdit {
                background: #1d1f24; border: 1px solid #454952;
                border-radius: 4px; padding: 7px;
            }
            QPushButton {
                background: #383c45; border: 1px solid #4a4f59;
                border-radius: 4px; padding: 7px 12px;
            }
            QPushButton:hover { background: #454a55; }
            QTreeView, QTableView {
                background: #1f2127; alternate-background-color: #252830;
                border: 1px solid #3d414a; selection-background-color: #454b58;
                selection-color: #ffffff;
            }
            QHeaderView::section {
                background: #30343c; color: #d9dce3;
                padding: 6px; border: 0; border-right: 1px solid #454952;
            }
            QSplitter::handle { background: #353941; }
            QStatusBar { background: #202228; color: #b7bbc4; }
            """
        )

    def _build_ui(self) -> None:
        central = QWidget(self)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(14, 12, 14, 8)
        root_layout.setSpacing(9)

        top = QHBoxLayout()
        title = QLabel("Explorar")
        title.setStyleSheet("font-size: 17px; font-weight: 600;")
        top.addWidget(title)

        self.library_label = QLabel("Biblioteca no seleccionada")
        self.library_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.library_label.setStyleSheet("color: #aeb4c0;")
        top.addWidget(self.library_label, 1)

        self.change_library_button = QPushButton("Cambiar biblioteca…")
        top.addWidget(self.change_library_button)
        root_layout.addLayout(top)

        search_row = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Buscar en esta carpeta…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setEnabled(False)
        search_row.addWidget(self.search_edit, 1)

        self.folder_hint = QLabel("Selecciona una carpeta para ver su contenido.")
        self.folder_hint.setStyleSheet("color: #aeb4c0;")
        search_row.addWidget(self.folder_hint)
        root_layout.addLayout(search_row)

        self.filesystem_model = ThumbnailFileSystemModel(self)
        self.folder_proxy = FolderOnlyProxyModel(self)
        self.folder_proxy.setSourceModel(self.filesystem_model)
        self.folder_proxy.setDynamicSortFilter(True)

        self.asset_proxy = AssetListProxyModel(self)
        self.asset_proxy.setSourceModel(self.filesystem_model)

        self.splitter = QSplitter(Qt.Orientation.Horizontal, central)
        self.splitter.setChildrenCollapsible(False)

        folder_panel = QWidget()
        folder_layout = QVBoxLayout(folder_panel)
        folder_layout.setContentsMargins(0, 0, 6, 0)
        folder_layout.setSpacing(5)
        folder_heading = QLabel("Carpetas")
        folder_heading.setStyleSheet("font-weight: 600;")
        folder_layout.addWidget(folder_heading)

        self.folder_tree = QTreeView()
        self.folder_tree.setModel(self.folder_proxy)
        self.folder_tree.setHeaderHidden(True)
        self.folder_tree.setAnimated(False)
        self.folder_tree.setUniformRowHeights(True)
        self.folder_tree.setIndentation(16)
        for column in range(1, self.filesystem_model.columnCount()):
            self.folder_tree.hideColumn(column)
        folder_layout.addWidget(self.folder_tree, 1)
        self.splitter.addWidget(folder_panel)

        content_panel = QWidget()
        content_layout = QVBoxLayout(content_panel)
        content_layout.setContentsMargins(6, 0, 6, 0)
        content_layout.setSpacing(5)
        content_heading = QLabel("Contenido")
        content_heading.setStyleSheet("font-weight: 600;")
        content_layout.addWidget(content_heading)

        self.content_view = QTreeView()
        self.content_view.setModel(self.asset_proxy)
        self.content_view.setRootIsDecorated(False)
        self.content_view.setItemsExpandable(False)
        self.content_view.setExpandsOnDoubleClick(False)
        self.content_view.setUniformRowHeights(True)
        self.content_view.setAlternatingRowColors(True)
        self.content_view.setSortingEnabled(True)
        self.content_view.setIconSize(QSize(THUMBNAIL_SIZE, THUMBNAIL_SIZE))
        self.content_view.setSelectionBehavior(
            QTreeView.SelectionBehavior.SelectRows
        )
        self.content_view.setSelectionMode(
            QTreeView.SelectionMode.SingleSelection
        )
        self.content_view.header().setStretchLastSection(False)
        self.content_view.header().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        self.content_view.header().setSectionResizeMode(
            1, QHeaderView.ResizeMode.ResizeToContents
        )
        self.content_view.header().setSectionResizeMode(
            2, QHeaderView.ResizeMode.ResizeToContents
        )
        self.content_view.header().setSectionResizeMode(
            3, QHeaderView.ResizeMode.ResizeToContents
        )
        self.content_view.setColumnWidth(0, 420)
        self.content_view.setColumnWidth(1, 90)
        self.content_view.setColumnWidth(2, 100)
        self.content_view.setColumnWidth(3, 150)
        content_layout.addWidget(self.content_view, 1)
        self.splitter.addWidget(content_panel)

        self.details_panel = self._build_details_panel()
        self.splitter.addWidget(self.details_panel)
        self.details_panel.hide()

        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 0)
        self.splitter.setSizes([230, 890, 0])
        root_layout.addWidget(self.splitter, 1)

        self.setCentralWidget(central)
        self.statusBar().showMessage("Listo.")

    def _build_details_panel(self) -> QWidget:
        panel = QFrame()
        panel.setMinimumWidth(220)
        panel.setMaximumWidth(310)
        panel.setFrameShape(QFrame.Shape.StyledPanel)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        heading_row = QHBoxLayout()
        heading = QLabel("Detalles")
        heading.setStyleSheet("font-weight: 600;")
        heading_row.addWidget(heading)
        heading_row.addStretch(1)
        self.hide_details_button = QPushButton("Ocultar")
        self.hide_details_button.setMaximumWidth(78)
        heading_row.addWidget(self.hide_details_button)
        layout.addLayout(heading_row)

        self.detail_name = QLabel("—")
        self.detail_name.setWordWrap(True)
        self.detail_name.setStyleSheet("font-weight: 600;")
        layout.addWidget(self.detail_name)

        self.detail_type = QLabel("")
        self.detail_size = QLabel("")
        self.detail_modified = QLabel("")
        for widget in (self.detail_type, self.detail_size, self.detail_modified):
            widget.setStyleSheet("color: #b7bbc4;")
            widget.setWordWrap(True)
            layout.addWidget(widget)

        location_heading = QLabel("Ubicación")
        location_heading.setStyleSheet("font-weight: 600; margin-top: 8px;")
        layout.addWidget(location_heading)

        self.detail_path = QLabel("")
        self.detail_path.setWordWrap(True)
        self.detail_path.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.detail_path.setStyleSheet("color: #aeb4c0;")
        layout.addWidget(self.detail_path)

        self.open_folder_button = QPushButton("Abrir carpeta")
        layout.addWidget(self.open_folder_button)
        layout.addStretch(1)
        return panel

    def _connect_signals(self) -> None:
        self.change_library_button.clicked.connect(self.choose_library)
        self.folder_tree.clicked.connect(self._on_folder_selected)
        self.content_view.selectionModel().currentChanged.connect(
            self._on_asset_selected
        )
        self.content_view.doubleClicked.connect(self._on_asset_activated)
        self.search_edit.textChanged.connect(self.asset_proxy.setFilterFixedString)
        self.hide_details_button.clicked.connect(self._hide_details)
        self.open_folder_button.clicked.connect(self._open_selected_folder)
        self.filesystem_model.directoryLoaded.connect(self._on_directory_loaded)

    def _configured_library(self) -> Optional[Path]:
        try:
            configured = dm.load_config().get("library")
        except (OSError, ValueError, TypeError):
            configured = None
        if configured:
            candidate = Path(configured)
            if candidate.is_dir():
                return candidate
        return None

    def choose_library(self) -> None:
        start = str(self._library_path or Path.home())
        selected = QFileDialog.getExistingDirectory(
            self,
            "Seleccionar biblioteca DAZ",
            start,
        )
        if selected:
            self.set_library(Path(selected))
            self._save_library_setting(selected)

    def set_library(self, library: str | Path) -> None:
        path = Path(library).expanduser()
        if not path.is_dir():
            QMessageBox.warning(
                self,
                "Carpeta no encontrada",
                "La carpeta seleccionada no existe o no está disponible.",
            )
            return

        self._library_path = path.resolve()
        self._current_directory = self._library_path
        self.library_label.setText(str(self._library_path))
        self.folder_hint.setText(self._library_path.name or str(self._library_path))
        self.search_edit.clear()
        self.search_edit.setEnabled(True)

        source_root = self.filesystem_model.setRootPath(str(self._library_path))
        folder_root = self.folder_proxy.mapFromSource(source_root)
        asset_root = self.asset_proxy.mapFromSource(source_root)
        self.folder_tree.setRootIndex(folder_root)
        self.content_view.setRootIndex(asset_root)
        self.folder_tree.setCurrentIndex(folder_root)
        self.content_view.clearSelection()
        self._hide_details()
        self.statusBar().showMessage("Biblioteca lista para explorar.")

    def _set_current_directory(self, path: Path) -> None:
        if not path.is_dir():
            return

        source_index = self.filesystem_model.index(str(path))
        if not source_index.isValid():
            return

        self._current_directory = path
        self.content_view.setRootIndex(
            self.asset_proxy.mapFromSource(source_index)
        )
        self.content_view.clearSelection()
        self._hide_details()
        self.folder_hint.setText(path.name or str(path))
        self.statusBar().showMessage(f"Carpeta: {path}")

    @Slot()
    def _on_folder_selected(self, proxy_index) -> None:
        if not proxy_index.isValid():
            return
        source_index = self.folder_proxy.mapToSource(proxy_index)
        path = Path(self.filesystem_model.filePath(source_index))
        if path.is_dir():
            self._set_current_directory(path)

    @Slot()
    def _on_asset_activated(self, proxy_index) -> None:
        if not proxy_index.isValid():
            return
        source_index = self.asset_proxy.mapToSource(proxy_index)
        if not source_index.isValid() or not self.filesystem_model.isDir(source_index):
            return

        path = Path(self.filesystem_model.filePath(source_index))
        folder_index = self.folder_proxy.mapFromSource(source_index)
        if folder_index.isValid():
            self.folder_tree.setCurrentIndex(folder_index)
            self.folder_tree.scrollTo(folder_index)
        self._set_current_directory(path)

    @Slot()
    def _on_asset_selected(self, current, _previous) -> None:
        if not current.isValid():
            self._hide_details()
            return

        source_index = self.asset_proxy.mapToSource(current.siblingAtColumn(0))
        if not source_index.isValid():
            self._hide_details()
            return

        path = Path(self.filesystem_model.filePath(source_index))
        info = self.filesystem_model.fileInfo(source_index)
        self.detail_name.setText(path.name)
        self.detail_type.setText(
            "Carpeta" if info.isDir() else (path.suffix.upper() or "Archivo")
        )
        self.detail_size.setText(
            "" if info.isDir() else f"Tamaño: {format_size(info.size())}"
        )
        modified = info.lastModified()
        self.detail_modified.setText(
            f"Modificado: {modified.toString('yyyy-MM-dd HH:mm')}"
            if modified.isValid()
            else ""
        )
        self.detail_path.setText(str(path))
        self.details_panel.show()
        self._resize_splitter_for_details()

    def _resize_splitter_for_details(self) -> None:
        sizes = self.splitter.sizes()
        if len(sizes) == 3 and sizes[2] == 0:
            total = max(1, sum(sizes))
            self.splitter.setSizes(
                [max(180, int(total * 0.20)), max(450, int(total * 0.57)), 260]
            )

    def _hide_details(self) -> None:
        self.details_panel.hide()
        sizes = self.splitter.sizes()
        if len(sizes) == 3:
            self.splitter.setSizes([230, max(500, sum(sizes) - 230), 0])

    def _open_selected_folder(self) -> None:
        selected = self.content_view.currentIndex()
        if not selected.isValid():
            return
        source_index = self.asset_proxy.mapToSource(selected.siblingAtColumn(0))
        if not source_index.isValid():
            return

        selected_path = Path(self.filesystem_model.filePath(source_index))
        target = selected_path if selected_path.is_dir() else selected_path.parent
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    def _save_library_setting(self, path: str) -> None:
        try:
            config = dm.load_config()
            config["library"] = path
            dm.CONFIG.parent.mkdir(parents=True, exist_ok=True)
            dm.CONFIG.write_text(
                json.dumps(config, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except (OSError, ValueError, TypeError):
            self.statusBar().showMessage(
                "Biblioteca seleccionada; no se pudo guardar la preferencia.",
                7000,
            )

    @Slot(str)
    def _on_directory_loaded(self, path: str) -> None:
        if self._current_directory and os.path.normcase(path) == os.path.normcase(
            str(self._current_directory)
        ):
            self.statusBar().showMessage("Listo.")

    def closeEvent(self, event) -> None:
        # No esperar indefinidamente: las lecturas son pequeñas y están limitadas.
        self.filesystem_model._pool.waitForDone(300)
        super().closeEvent(event)


def main(argv: Optional[list[str]] = None) -> int:
    args = list(sys.argv if argv is None else argv)
    app = QApplication(args)
    app.setApplicationName("Daz Manager")
    app.setOrganizationName("YagiSenpai")

    window = ExplorerWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
