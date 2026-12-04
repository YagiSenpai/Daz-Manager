"""Pruebas de la GUI PySide6 de gestión de assets."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from ui.qt_main_window import DazManagerWindow, crc32_file, guess_name


class QtMainWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_original_five_workflows_are_present(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("People", "data", "Runtime"):
                (root / name).mkdir()
            window = DazManagerWindow(library=root, persist_library=False)
            try:
                self.assertEqual(window.tabs.count(), 5)
                self.assertEqual(
                    [window.tabs.tabText(i) for i in range(window.tabs.count())],
                    ["Instalar ZIP", "Detección manual", "Productos", "Cuarentena", "Texturas"],
                )
                self.assertIsNotNone(window.install_button)
                self.assertIsNotNone(window.zone)
                self.assertIsNotNone(window.new_tree)
                self.assertIsNotNone(window.prod_tree)
                self.assertIsNotNone(window.q_tree)
                self.assertIsNotNone(window.tex_tree)
            finally:
                window.close()

    def test_dracula_palette_is_used(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "People").mkdir()
            window = DazManagerWindow(library=root, persist_library=False)
            try:
                stylesheet = window.styleSheet()
                self.assertIn("#282a36", stylesheet)
                self.assertIn("#21222c", stylesheet)
                self.assertIn("#bd93f9", stylesheet)
            finally:
                window.close()

    def test_window_initialisation_does_not_change_library_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "People").mkdir()
            (root / "data").mkdir()
            (root / "Runtime").mkdir()
            marker = root / "People" / "Keep.duf"
            marker.write_text("{}", encoding="utf-8")

            window = DazManagerWindow(library=root, persist_library=False)
            try:
                self.assertEqual(window.lib, root)
                self.assertTrue(marker.exists())
                self.assertEqual(marker.read_text(encoding="utf-8"), "{}")
            finally:
                window.close()

    def test_helper_functions(self) -> None:
        self.assertEqual(
            guess_name(["Runtime/Support/DAZ_3D_12345_Product.dsx"]),
            "DAZ_3D_12345_Product",
        )
        self.assertIsNone(guess_name(["People/Genesis 9/Poses/Pose.duf"]))

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.bin"
            path.write_bytes(b"Daz Manager")
            self.assertGreater(crc32_file(path), 0)


if __name__ == "__main__":
    unittest.main()
