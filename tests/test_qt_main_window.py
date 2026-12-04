"""Pruebas de la GUI PySide6 de gestión de assets."""
from __future__ import annotations

import os
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QThread

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core import manager as dm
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

    def _wait_for_idle(self, window: DazManagerWindow, timeout: float = 5.0) -> None:
        deadline = time.monotonic() + timeout
        while window.busy and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)
        self.app.processEvents()

    def test_background_worker_finishes_on_gui_thread(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            window = DazManagerWindow(library=root, persist_library=False)
            results: list[int] = []
            callback_threads = []
            try:
                window.run_bg(
                    lambda: 42,
                    lambda value: (
                        results.append(value),
                        callback_threads.append(QThread.currentThread()),
                    ),
                )
                self._wait_for_idle(window)
                self.assertFalse(window.busy, "El trabajo en segundo plano no terminó")
                self.assertEqual(results, [42])
                self.assertEqual(callback_threads, [self.app.thread()])
                self.assertIsNone(window._active_worker)
            finally:
                if window.busy:
                    window.thread_pool.waitForDone(5000)
                    window.set_busy(False)
                window.close()

    def test_startup_checks_do_not_walk_quarantine_contents(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            library = root / "library"
            library.mkdir()
            quarantine = root / "quarantine"
            recent = quarantine / (datetime.now().strftime("%Y%m%d_%H%M%S") + "_recent")
            recent.mkdir(parents=True)
            (recent / "placeholder.bin").write_bytes(b"x")

            window = DazManagerWindow(library=library, persist_library=False)
            try:
                with (
                    patch.object(dm, "QUARANTINE", quarantine),
                    patch.object(dm, "load_products", return_value={}),
                    patch.object(
                        dm,
                        "dir_stats",
                        side_effect=AssertionError("El inicio no debe recorrer la cuarentena"),
                    ),
                    patch.object(window, "_cfg_int", side_effect=lambda _key, default: default),
                ):
                    window._startup_checks()
                    self._wait_for_idle(window)
                    self.assertFalse(window.busy, "La comprobación inicial no terminó")
            finally:
                if window.busy:
                    window.thread_pool.waitForDone(5000)
                    window.set_busy(False)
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
