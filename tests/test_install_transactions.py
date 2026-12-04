"""Pruebas de instalación transaccional, respaldos y reversión."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from core import manager as dm


class InstallationTransactionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.library = self.root / "library"
        self.library.mkdir()
        self.data = self.root / "manager-data"
        self.products = self.data / "productos"
        self.installations = self.data / "instalaciones"
        self.baseline = self.data / "base.json"
        self.quarantine = self.data / "cuarentena"
        self.patchers = [
            patch.object(dm, "DATA_DIR", self.data),
            patch.object(dm, "PRODUCTS", self.products),
            patch.object(dm, "INSTALLATIONS", self.installations),
            patch.object(dm, "BASELINE", self.baseline),
            patch.object(dm, "QUARANTINE", self.quarantine),
        ]
        for item in self.patchers:
            item.start()
        dm.ensure_dirs()

    def tearDown(self) -> None:
        for item in reversed(self.patchers):
            item.stop()
        self.temp.cleanup()

    def make_zip(self, files: dict[str, bytes]) -> Path:
        path = self.root / "package.zip"
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, data in files.items():
                archive.writestr(name, data)
        return path

    def install(self, archive: Path, entries, overwrite=False):
        return dm.install_package_transaction(
            self.library,
            archive,
            entries,
            "Test Product",
            "ZIP: package.zip",
            extra={"global_id": "test-global-id"},
            overwrite=overwrite,
        )

    def manifest(self, installation_id: str) -> dict:
        path = self.installations / installation_id / "manifest.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def test_new_files_are_registered_as_trial_without_updating_baseline(self) -> None:
        (self.library / "People").mkdir()
        dm.save_baseline(dm.scan(self.library))
        initial_baseline = dm.load_baseline()
        archive = self.make_zip({
            "Content/People/Test/New.duf": b"new asset",
        })

        result = self.install(
            archive,
            [("People/Test/New.duf", "Content/People/Test/New.duf", "new")],
        )

        installed = self.library / "People" / "Test" / "New.duf"
        self.assertEqual(installed.read_bytes(), b"new asset")
        self.assertEqual(dm.load_baseline(), initial_baseline)
        product = dm.load_products()[result["nombre"]]
        self.assertEqual(product["estado"], "prueba")
        self.assertEqual(product["instalacion_id"], result["instalacion_id"])
        self.assertEqual(product["archivos"], ["People/Test/New.duf"])
        record = self.manifest(result["instalacion_id"])
        self.assertEqual(record["status"], "prueba")
        self.assertEqual(record["files"][0]["status"], "installed")
        self.assertEqual(
            record["files"][0]["installed_sha256"],
            hashlib.sha256(b"new asset").hexdigest(),
        )

    def test_replaced_files_have_verified_backup_and_rollback_restores_them(self) -> None:
        destination = self.library / "People" / "Test" / "Existing.duf"
        destination.parent.mkdir(parents=True)
        destination.write_bytes(b"original content")
        archive = self.make_zip({
            "Content/People/Test/Existing.duf": b"replacement content",
        })

        result = self.install(
            archive,
            [("People/Test/Existing.duf", "Content/People/Test/Existing.duf", "diff")],
            overwrite=True,
        )

        self.assertEqual(destination.read_bytes(), b"replacement content")
        record = self.manifest(result["instalacion_id"])
        file_record = record["files"][0]
        backup = self.installations / result["instalacion_id"] / "backups" / "People" / "Test" / "Existing.duf"
        self.assertEqual(backup.read_bytes(), b"original content")
        self.assertEqual(
            hashlib.sha256(backup.read_bytes()).hexdigest(),
            file_record["original"]["sha256"],
        )
        self.assertEqual(result["reemplazados"], ["People/Test/Existing.duf"])

        rollback = dm.rollback_installation(
            self.library, result["instalacion_id"], remove_product_record=True
        )

        self.assertEqual(destination.read_bytes(), b"original content")
        self.assertEqual(rollback["restaurados"], ["People/Test/Existing.duf"])
        self.assertFalse(dm.load_products())
        self.assertEqual(self.manifest(result["instalacion_id"])["status"], "rolled_back")

    def test_backup_failure_aborts_before_any_library_file_is_written(self) -> None:
        original = self.library / "People" / "Test" / "Existing.duf"
        original.parent.mkdir(parents=True)
        original.write_bytes(b"do not overwrite")
        archive = self.make_zip({
            "Content/People/Test/Existing.duf": b"replacement",
            "Content/People/Test/New.duf": b"new",
        })
        entries = [
            ("People/Test/Existing.duf", "Content/People/Test/Existing.duf", "diff"),
            ("People/Test/New.duf", "Content/People/Test/New.duf", "new"),
        ]

        with patch.object(dm.shutil, "copy2", side_effect=PermissionError("backup denied")):
            with self.assertRaisesRegex(dm.InstallationTransactionError, "revertidos"):
                self.install(archive, entries, overwrite=True)

        self.assertEqual(original.read_bytes(), b"do not overwrite")
        self.assertFalse((self.library / "People" / "Test" / "New.duf").exists())
        self.assertFalse(dm.load_products())

    def test_failure_during_second_commit_rolls_back_first_commit(self) -> None:
        original = self.library / "People" / "Test" / "Existing.duf"
        original.parent.mkdir(parents=True)
        original.write_bytes(b"old")
        archive = self.make_zip({
            "Content/People/Test/Existing.duf": b"new version",
            "Content/People/Test/New.duf": b"new file",
        })
        entries = [
            ("People/Test/Existing.duf", "Content/People/Test/Existing.duf", "diff"),
            ("People/Test/New.duf", "Content/People/Test/New.duf", "new"),
        ]
        real_commit = dm._commit_install_temp
        calls = 0

        def fail_second(tmp, dst):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("simulated disk error")
            return real_commit(tmp, dst)

        with patch.object(dm, "_commit_install_temp", side_effect=fail_second):
            with self.assertRaisesRegex(dm.InstallationTransactionError, "revertidos"):
                self.install(archive, entries, overwrite=True)

        self.assertEqual(original.read_bytes(), b"old")
        self.assertFalse((self.library / "People" / "Test" / "New.duf").exists())
        self.assertFalse(dm.load_products())

    def test_external_modification_is_preserved_and_product_record_remains(self) -> None:
        archive = self.make_zip({
            "Content/People/Test/New.duf": b"installed",
        })
        result = self.install(
            archive,
            [("People/Test/New.duf", "Content/People/Test/New.duf", "new")],
        )
        destination = self.library / "People" / "Test" / "New.duf"
        destination.write_bytes(b"user changed this after install")

        rollback = dm.rollback_installation(
            self.library, result["instalacion_id"], remove_product_record=True
        )

        self.assertEqual(destination.read_bytes(), b"user changed this after install")
        self.assertEqual(len(rollback["conflictos"]), 1)
        self.assertIn(result["nombre"], dm.load_products())
        self.assertEqual(
            self.manifest(result["instalacion_id"])["status"],
            "rollback_incomplete",
        )

    def test_acceptance_updates_baseline_and_uninstall_restores_accepted_state(self) -> None:
        existing = self.library / "People" / "Test" / "Existing.duf"
        existing.parent.mkdir(parents=True)
        existing.write_bytes(b"old")
        dm.save_baseline(dm.scan(self.library))
        initial_baseline = dm.load_baseline()
        archive = self.make_zip({
            "Content/People/Test/Existing.duf": b"new version",
            "Content/People/Test/New.duf": b"new file",
        })
        result = self.install(
            archive,
            [
                ("People/Test/Existing.duf", "Content/People/Test/Existing.duf", "diff"),
                ("People/Test/New.duf", "Content/People/Test/New.duf", "new"),
            ],
            overwrite=True,
        )

        self.assertEqual(dm.load_baseline(), initial_baseline)
        self.assertTrue(dm.accept_product(self.library, result["nombre"]))
        accepted_baseline = dm.load_baseline()
        self.assertIn("people/test/new.duf", accepted_baseline)
        self.assertEqual(dm.load_products()[result["nombre"]]["estado"], "conservado")

        rollback = dm.rollback_installation(
            self.library, result["instalacion_id"], remove_product_record=True
        )
        restored_baseline = dm.load_baseline()

        self.assertEqual(existing.read_bytes(), b"old")
        self.assertFalse((self.library / "People" / "Test" / "New.duf").exists())
        self.assertNotIn("people/test/new.duf", restored_baseline)
        self.assertEqual(restored_baseline["people/test/existing.duf"][1], len(b"old"))
        self.assertEqual(rollback["restaurados"], ["People/Test/Existing.duf"])
        self.assertFalse(dm.load_products())

    def test_internal_texture_transform_updates_hash_without_changing_trial_baseline(self) -> None:
        archive = self.make_zip({
            "Content/Runtime/Textures/Test/Texture.jpg": b"original texture bytes",
        })
        (self.library / "Runtime").mkdir()
        dm.save_baseline(dm.scan(self.library))
        baseline_before = dm.load_baseline()
        result = self.install(
            archive,
            [("Runtime/Textures/Test/Texture.jpg", "Content/Runtime/Textures/Test/Texture.jpg", "new")],
        )
        destination = self.library / "Runtime" / "Textures" / "Test" / "Texture.jpg"
        destination.write_bytes(b"texture reduced by Daz Manager")

        dm.refresh_baseline(self.library, ["Runtime/Textures/Test/Texture.jpg"])
        dm.sync_installation_hashes(self.library, ["Runtime/Textures/Test/Texture.jpg"])

        self.assertEqual(dm.load_baseline(), baseline_before)
        file_record = self.manifest(result["instalacion_id"])["files"][0]
        self.assertEqual(
            file_record["installed_sha256"],
            hashlib.sha256(destination.read_bytes()).hexdigest(),
        )

        rollback = dm.rollback_installation(
            self.library, result["instalacion_id"], remove_product_record=True
        )
        self.assertFalse(destination.exists())
        self.assertFalse(rollback["conflictos"])

    def test_shared_file_is_preserved_when_uninstalling_one_product(self) -> None:
        archive = self.make_zip({
            "Content/People/Test/Shared.duf": b"shared asset",
        })
        result = self.install(
            archive,
            [("People/Test/Shared.duf", "Content/People/Test/Shared.duf", "new")],
        )
        dm.save_product("Other Product", ["People/Test/Shared.duf"], "manual")

        rollback = dm.rollback_installation(
            self.library, result["instalacion_id"], remove_product_record=True
        )

        shared_file = self.library / "People" / "Test" / "Shared.duf"
        self.assertEqual(shared_file.read_bytes(), b"shared asset")
        self.assertEqual(len(rollback["compartidos"]), 1)
        self.assertNotIn(result["nombre"], dm.load_products())
        self.assertIn("Other Product", dm.load_products())


if __name__ == "__main__":
    unittest.main()
