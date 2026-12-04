"""Pruebas de la GUI PySide6 de gestión de assets."""
from __future__ import annotations

import os
import tempfile
import time
import unittest
import zipfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QEvent, QThread, Qt

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QPushButton

from core import manager as dm
from ui.qt_main_window import (
    DazManagerWindow,
    InteractiveButton,
    LUCIDE_TAB_ICONS,
    _cached_crc32_file,
    _lucide_icon,
    crc32_file,
    guess_name,
)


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

    def test_catppuccin_mocha_palette_is_used(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "People").mkdir()
            window = DazManagerWindow(library=root, persist_library=False)
            try:
                stylesheet = window.styleSheet()
                self.assertIn("#1e1e2e", stylesheet)
                self.assertIn("#181825", stylesheet)
                self.assertIn("#cdd6f4", stylesheet)
                self.assertIn("#cba6f7", stylesheet)
                self.assertNotIn("#282a36", stylesheet)
            finally:
                window.close()

    def test_lucide_tab_icons_render_without_external_assets(self) -> None:
        expected = {
            "Instalar ZIP": "package-open",
            "Detección manual": "scan-search",
            "Productos": "boxes",
            "Cuarentena": "archive",
            "Texturas": "image",
        }
        self.assertEqual(LUCIDE_TAB_ICONS, expected)
        for icon_name in expected.values():
            with self.subTest(icon=icon_name):
                self.assertFalse(_lucide_icon(icon_name, "#cba6f7").isNull())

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

    def test_buttons_use_contextual_hand_cursor(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            window = DazManagerWindow(library=Path(folder), persist_library=False)
            try:
                buttons = window.findChildren(InteractiveButton)
                self.assertTrue(buttons)
                self.assertEqual(
                    len(buttons),
                    len(window.findChildren(QPushButton)),
                    "Todos los botones de la ventana deben usar el cursor contextual",
                )

                button = window.install_button
                button.setEnabled(True)
                self.app.sendEvent(button, QEvent(QEvent.Type.Enter))
                self.assertEqual(button.cursor().shape(), Qt.CursorShape.PointingHandCursor)

                button.setEnabled(False)
                self.app.sendEvent(button, QEvent(QEvent.Type.Enter))
                self.assertEqual(button.cursor().shape(), Qt.CursorShape.ArrowCursor)

                self.app.sendEvent(button, QEvent(QEvent.Type.Leave))
                self.assertEqual(button.cursor().shape(), Qt.CursorShape.ArrowCursor)
            finally:
                window.close()

    def test_install_button_invokes_install_action(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            window = DazManagerWindow(library=root, persist_library=False)
            try:
                window.zip_plan = [{
                    "counts": {"new": 1, "same": 0, "diff": 0},
                    "rows": [("People/Test/Test.duf", 2, "new")],
                    "name": "Test",
                    "path": str(root / "Test.zip"),
                    "entries": {},
                    "meta": {},
                }]
                window.refresh_buttons()
                self.assertTrue(window.install_button.isEnabled())
                with (
                    patch.object(window, "confirm", return_value=True),
                    patch.object(window, "run_bg") as run_bg,
                ):
                    window.install_button.click()
                    run_bg.assert_called_once()
            finally:
                window.close()

    def test_install_action_uses_transactional_manager_api(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            window = DazManagerWindow(library=root, persist_library=False)
            result = {
                "instalacion_id": "a" * 32,
                "nombre": "Test",
                "escritos": ["People/Test/Test.duf"],
                "identicos": [],
                "omitidos": [],
                "reemplazados": [],
                "errores": [],
                "reducidas": 0,
                "ahorro": 0,
                "tam": 2,
                "manifest": str(root / "manifest.json"),
            }
            window.zip_plan = [{
                "counts": {"new": 1, "same": 0, "diff": 0},
                "rows": [("People/Test/Test.duf", 2, "new")],
                "name": "Test",
                "path": str(root / "Test.zip"),
                "entries": {"People/Test/Test.duf": "Content/People/Test/Test.duf"},
                "meta": {"zip_nombre": "Test.zip", "global_id": "global-id"},
            }]
            try:
                with (
                    patch.object(window, "confirm", return_value=True),
                    patch.object(window, "run_bg", side_effect=lambda work, _done, *_args: work()),
                    patch.object(dm, "install_package_transaction", return_value=result) as transaction,
                ):
                    window.on_install()

                transaction.assert_called_once()
                args, kwargs = transaction.call_args
                self.assertEqual(args[0], root)
                self.assertEqual(
                    args[2],
                    [("People/Test/Test.duf", "Content/People/Test/Test.duf", "new")],
                )
                self.assertFalse(kwargs["overwrite"])
                self.assertEqual(kwargs["extra"]["global_id"], "global-id")
            finally:
                window.close()

    def test_transactional_product_removal_uses_rollback_api(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            window = DazManagerWindow(library=root, persist_library=False)
            products = {
                "Test": {
                    "nombre": "Test",
                    "estado": "prueba",
                    "instalacion_id": "b" * 32,
                    "archivos": ["People/Test/Test.duf"],
                }
            }
            rollback_result = {
                "restaurados": [],
                "eliminados": ["People/Test/Test.duf"],
                "compartidos": [],
                "conflictos": [],
            }
            try:
                with (
                    patch.object(window, "root_of", return_value="Test"),
                    patch.object(window, "confirm", return_value=True),
                    patch.object(window, "daz_ok", return_value=True),
                    patch.object(dm, "load_products", return_value=products),
                    patch.object(dm, "rollback_installation", return_value=rollback_result) as rollback,
                    patch.object(window, "run_bg", side_effect=lambda work, _done, *_args: work()),
                ):
                    window.on_prod_remove()

                rollback.assert_called_once_with(
                    root, "b" * 32, remove_product_record=True
                )
            finally:
                window.close()

    def test_identical_zip_disables_install_button_and_explains_why(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            window = DazManagerWindow(library=root, persist_library=False)
            try:
                window.zip_plan = [{
                    "path": str(root / "AlreadyInstalled.zip"),
                    "name": "Already Installed",
                    "meta": {"nombre": "Already Installed"},
                    "dims": [],
                    "rows": [("People/Test/Test.duf", 2, "same")],
                    "entries": {},
                    "counts": {"new": 0, "same": 5233, "diff": 0},
                }]
                window._render_zip()
                window.refresh_buttons()

                self.assertFalse(window.install_button.isEnabled())
                self.assertIn("ya está instalado", window.zip_info.text().casefold())
                self.assertIn("QPushButton#AccentButton:disabled", window.styleSheet())
                self.assertIn("ya existen iguales", window.install_button.toolTip().casefold())

                with patch.object(window, "info") as show_info:
                    window.on_install()
                    show_info.assert_called_once()
                    self.assertEqual(show_info.call_args.args[0], "Nada que instalar")
            finally:
                window.close()

    def test_zip_analysis_skips_texture_header_reads_in_original_mode(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            library = root / "library"
            library.mkdir()
            archive = root / "sample.zip"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("Content/People/Test/Test.duf", "{}")

            window = DazManagerWindow(library=library, persist_library=False)
            try:
                with patch.object(window, "_save_cfg"):
                    window.tex_radios[0].setChecked(True)
                with (
                    patch.object(dm, "load_products", return_value={}),
                    patch.object(dm, "zip_texture_dims") as texture_dims,
                ):
                    window.load_zips([str(archive)])
                    self._wait_for_idle(window)
                    self.assertFalse(window.busy)
                    texture_dims.assert_not_called()
                    self.assertEqual(len(window.zip_plan), 1)
                    self.assertTrue(window.install_button.isEnabled())
            finally:
                if window.busy:
                    window.thread_pool.waitForDone(5000)
                    window.set_busy(False)
                window.close()

    def test_crc_cache_reuses_digest_until_file_changes(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "cached.bin"
            path.write_bytes(b"first")
            cache: dict[str, list[int]] = {}
            dirty: set[str] = set()
            with patch("ui.qt_main_window.crc32_file", return_value=123) as digest:
                first_stat = os.stat(path)
                self.assertEqual(_cached_crc32_file(path, first_stat, cache, dirty), 123)
                self.assertEqual(_cached_crc32_file(path, first_stat, cache, dirty), 123)
                self.assertEqual(digest.call_count, 1)

                path.write_bytes(b"second-content")
                second_stat = os.stat(path)
                self.assertEqual(_cached_crc32_file(path, second_stat, cache, dirty), 123)
                self.assertEqual(digest.call_count, 2)
            self.assertEqual(len(dirty), 1)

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

    def test_tabs_are_movable_have_icons_and_keep_handlers_after_reordering(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            window = DazManagerWindow(library=Path(folder), persist_library=False)
            try:
                self.assertTrue(window.tabs.isMovable())
                self.assertEqual(window.tabs.iconSize().width(), 20)
                self.assertEqual(window.tabs.count(), len(LUCIDE_TAB_ICONS))
                self.assertTrue(
                    all(not window.tabs.tabIcon(i).isNull() for i in range(window.tabs.count()))
                )
                action_buttons = window.findChildren(QPushButton)
                self.assertTrue(action_buttons)
                self.assertTrue(
                    all(button.icon().isNull() for button in action_buttons),
                    "Los iconos deben estar únicamente en las pestañas superiores.",
                )
                with patch.object(window, "_save_cfg") as save_cfg:
                    window.tabs.tabBar().moveTab(2, 0)
                    save_cfg.assert_called_once_with(
                        tab_order=[
                            "Productos", "Instalar ZIP", "Detección manual",
                            "Cuarentena", "Texturas",
                        ]
                    )
                with patch.object(window, "refresh_products") as refresh:
                    window._on_tab(window.tabs.indexOf(window.products_tab))
                    refresh.assert_called_once()
            finally:
                window.close()

    def test_product_tree_items_are_collapsed_until_opened_manually(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            window = DazManagerWindow(library=Path(folder), persist_library=False)
            try:
                window.fill_tree(
                    window.prod_tree,
                    [{
                        "key": "product-id",
                        "name": "Commercial Product",
                        "rows": [("People/Artist/Asset.duf", 12, "present")],
                        "summary": "en prueba",
                    }],
                )
                root = window.prod_tree.topLevelItem(0)
                self.assertEqual(root.text(0), "Commercial Product")
                self.assertFalse(root.isExpanded())
                self.assertGreater(root.childCount(), 0)
                self.assertFalse(root.child(0).isExpanded())
            finally:
                window.close()

    def test_product_list_uses_commercial_names_and_prioritizes_trial_state(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            library = Path(folder)
            support = library / "Runtime" / "Support" / "DAZ_3D_12345_Internal_Name.dsx"
            support.parent.mkdir(parents=True)
            support.write_text(
                '<Metadata><Product VALUE="Commercial DSX"/></Metadata>',
                encoding="utf-8",
            )
            window = DazManagerWindow(library=library, persist_library=False)
            products = {
                "old-dsx-record": {
                    "nombre": "old-dsx-record",
                    "fecha": "2026-11-30 10:00",
                    "estado": None,
                    "archivos": ["Runtime/Support/DAZ_3D_12345_Internal_Name.dsx"],
                },
                "legacy-record": {
                    "nombre": "legacy-record", "nombre_comercial": "Commercial Legacy",
                    "fecha": "2026-12-01 10:00", "estado": None, "archivos": [],
                },
                "accepted-record": {
                    "nombre": "accepted-record", "nombre_comercial": "Commercial Accepted",
                    "fecha": "2026-12-02 10:00", "estado": "conservado", "archivos": [],
                },
                "trial-record": {
                    "nombre": "trial-record", "nombre_comercial": "Commercial Trial",
                    "fecha": "2026-12-03 10:00", "estado": "prueba", "archivos": [],
                },
            }
            try:
                with (
                    patch.object(dm, "load_products", return_value=products),
                    patch.object(
                        window, "run_bg",
                        side_effect=lambda work, done, *_args: done(work()),
                    ),
                ):
                    window.refresh_products()
                roots = [
                    window.prod_tree.topLevelItem(i)
                    for i in range(window.prod_tree.topLevelItemCount())
                ]
                self.assertEqual(
                    [root.text(0) for root in roots],
                    [
                        "Commercial Trial",
                        "Commercial Accepted",
                        "Commercial DSX",
                        "Commercial Legacy",
                    ],
                )
                self.assertEqual(
                    roots[0].data(0, Qt.ItemDataRole.UserRole),
                    "trial-record",
                )
            finally:
                window.close()

    def test_guess_name_uses_commercial_value_from_support_dsx(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            library = Path(folder)
            support = library / "Runtime" / "Support" / "DAZ_3D_12345_Internal_Name.dsx"
            support.parent.mkdir(parents=True)
            support.write_text(
                '<Metadata><Product VALUE="Commercial Product Name"/></Metadata>',
                encoding="utf-8",
            )
            self.assertEqual(
                guess_name(["Runtime/Support/DAZ_3D_12345_Internal_Name.dsx"], library),
                "Commercial Product Name",
            )

    def test_helper_functions(self) -> None:
        self.assertEqual(
            guess_name(["Runtime/Support/DAZ_3D_12345_Product.dsx"]),
            "Product",
        )
        self.assertIsNone(guess_name(["People/Genesis 9/Poses/Pose.duf"]))

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.bin"
            path.write_bytes(b"Daz Manager")
            self.assertGreater(crc32_file(path), 0)


if __name__ == "__main__":
    unittest.main()
