"""Pruebas básicas de la nueva estructura y compatibilidad de entrada."""
from __future__ import annotations

import importlib
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class ProjectStructureTests(unittest.TestCase):
    def test_core_keeps_data_directory_at_project_root(self) -> None:
        manager = importlib.import_module("core.manager")
        self.assertEqual(manager.APP_DIR, ROOT)
        self.assertEqual(manager.DATA_DIR, ROOT / "daz_manager_datos")
        self.assertEqual(manager.CONFIG, ROOT / "daz_manager_datos" / "config.json")

    def test_legacy_core_entrypoint_exports_existing_api(self) -> None:
        implementation = importlib.import_module("core.manager")
        compatibility = importlib.import_module("daz_manager")

        self.assertIs(compatibility.main, implementation.main)
        self.assertIs(compatibility.ensure_dirs, implementation.ensure_dirs)
        self.assertEqual(compatibility.QUARANTINE, implementation.QUARANTINE)

    def test_core_utility_smoke_check(self) -> None:
        manager = importlib.import_module("core.manager")
        self.assertEqual(manager.human(0), "0 B")
        self.assertEqual(manager.human(1024), "1.0 KB")

    def test_gui_module_imports_without_creating_a_window(self) -> None:
        # La GUI usa stdout/stderr como canal de estado para pythonw.
        # Restauramos ambos después del import para no afectar al runner.
        stdout, stderr = sys.stdout, sys.stderr
        try:
            gui = importlib.import_module("ui.main_window")
        finally:
            sys.stdout, sys.stderr = stdout, stderr

        self.assertEqual(gui.APP_DIR, ROOT)
        self.assertIsNotNone(gui.App)
        self.assertTrue(callable(gui.main))

    def test_legacy_gui_entrypoint_exposes_the_same_main(self) -> None:
        implementation = importlib.import_module("ui.main_window")
        compatibility = importlib.import_module("daz_manager_gui")

        self.assertIs(compatibility.main, implementation.main)
        self.assertEqual(compatibility.APP_DIR, ROOT)


if __name__ == "__main__":
    unittest.main()
