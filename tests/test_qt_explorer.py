"""Pruebas del prototipo de explorador PySide6."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from ui.qt_explorer import (
    ExplorerWindow,
    THUMBNAIL_CACHE_LIMIT,
    THUMBNAIL_PENDING_LIMIT,
    find_asset_thumbnail,
    format_size,
    is_preview_sidecar,
)


class QtExplorerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_preview_sidecars_are_recognised(self) -> None:
        self.assertTrue(is_preview_sidecar("Asset.duf.png"))
        self.assertTrue(is_preview_sidecar("Asset.tip.png"))
        self.assertFalse(is_preview_sidecar("Asset.png"))
        self.assertFalse(is_preview_sidecar("Asset.duf"))

    def test_thumbnail_lookup_uses_only_duf_sidecar(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            asset = Path(folder) / "Product.duf"
            preview = Path(str(asset) + ".png")
            asset.write_text("{}", encoding="utf-8")
            preview.write_bytes(b"image")
            self.assertEqual(find_asset_thumbnail(str(asset)), str(preview))
            self.assertIsNone(find_asset_thumbnail(str(Path(folder) / "Other.dsf")))

    def test_size_formatting(self) -> None:
        self.assertEqual(format_size(0), "0 B")
        self.assertEqual(format_size(1024), "1.0 KB")

    def test_thumbnail_limits_are_small_and_finite(self) -> None:
        self.assertLessEqual(THUMBNAIL_CACHE_LIMIT, 256)
        self.assertLessEqual(THUMBNAIL_PENDING_LIMIT, 64)

    def test_window_initialises_without_scanning_or_modifying_library(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "People").mkdir()
            (root / "Runtime").mkdir()
            marker = root / "People" / "Keep.duf"
            marker.write_text("{}", encoding="utf-8")

            window = ExplorerWindow(library=root)
            try:
                self.assertEqual(window._library_path, root.resolve())
                self.assertEqual(Path(window.filesystem_model.rootPath()), root.resolve())
                self.assertTrue(marker.exists())
                self.assertTrue(window.details_panel.isHidden())
                self.assertEqual(window.filesystem_model._pool.maxThreadCount(), 2)
            finally:
                window.close()


if __name__ == "__main__":
    unittest.main()
