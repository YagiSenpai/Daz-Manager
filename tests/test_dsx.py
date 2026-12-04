"""Pruebas del análisis seguro de Manifest.dsx y Supplement.dsx."""
from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from core import manager as dm


GLOBAL_ID = "efed632b-f748-4c10-b467-d43fadb8d82e"
PRODUCT_GUID = "8c843235-46af-8eef-eb28-41094d9d57c9"


def manifest_xml(files: str, extra: str = "") -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<DAZInstallManifest VERSION="0.1">'
        f'<GlobalID VALUE="{GLOBAL_ID}"/>'
        f'{extra}{files}'
        '</DAZInstallManifest>'
    )


def file_entry(value: str, action: str = "Install", target: str = "Content",
               extra_attrs: str = "") -> str:
    return (
        f'<File TARGET="{target}" ACTION="{action}" VALUE="{value}" '
        f'{extra_attrs}/>'
    )


def write_zip(path: Path, files: dict[str, str]) -> None:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, value in files.items():
            archive.writestr(name, value)


class DsxPackageTests(unittest.TestCase):
    def test_synthetic_asset_archives_are_scannable(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            for category in ("Character", "Clothing", "Hair", "Pose"):
                with self.subTest(category=category):
                    archive = Path(folder) / f"{category}.zip"
                    supplement = (
                        '<?xml version="1.0" encoding="UTF-8"?>'
                        '<ProductSupplement VERSION="0.1">'
                        f'<ProductName VALUE="Commercial {category}"/>'
                        '<InstallTypes VALUE="Content"/>'
                        '</ProductSupplement>'
                    )
                    write_zip(archive, {
                        "Supplement.dsx": supplement,
                        f"Content/People/Test/{category}.duf": "{}",
                        f"Content/Runtime/Support/{category}.dsx": "<Metadata/>",
                    })

                    entries = dm.zip_entries(archive)
                    meta = dm.zip_meta(archive)

                    self.assertTrue(entries)
                    destinations = [entry["rel"].casefold() for entry in entries]
                    self.assertEqual(len(destinations), len(set(destinations)))
                    self.assertEqual(meta["zip_nombre"], f"{category}.zip")
                    self.assertEqual(meta["nombre"], f"Commercial {category}")

    def test_root_manifest_and_supplement_are_parsed(self) -> None:
        archive = Path(tempfile.gettempdir()) / "unused"
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "IM00016280-01_Test.zip"
            manifest = manifest_xml(
                file_entry("Content/People/Test/Figure.duf")
                + file_entry("Content/Runtime/Support/Metadata.dsx")
            )
            supplement = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<ProductSupplement VERSION="0.1">'
                '<ProductName VALUE="Test &amp; Example"/>'
                '<ProductStoreIDX VALUE="16280-1"/>'
                f'<ProductFileGuid VALUE="{PRODUCT_GUID}"/>'
                '<InstallTypes VALUE="Content"/>'
                '<ProductTags VALUE="DAZStudio4_5,DSON_Poser"/>'
                '<UserOrderDate VALUE="2026-01-02T03:04:05Z"/>'
                '<InstallerDate VALUE="2026-01-03T03:04:05Z"/>'
                '</ProductSupplement>'
            )
            write_zip(archive, {
                "Manifest.dsx": manifest,
                "Supplement.dsx": supplement,
                "Content/People/Test/Figure.duf": "{}",
                "Content/Runtime/Support/Metadata.dsx": "<Metadata/>",
                "Content/Documentation/Readme.txt": "not declared for install",
            })

            entries = dm.zip_entries(archive)
            meta = dm.zip_meta(archive)

            self.assertEqual(
                [item["rel"] for item in entries],
                ["People/Test/Figure.duf", "Runtime/Support/Metadata.dsx"],
            )
            self.assertEqual(meta["nombre"], "Test & Example")
            self.assertEqual(meta["global_id"], GLOBAL_ID)
            self.assertEqual(meta["product_store_idx"], "16280-1")
            self.assertEqual(meta["product_file_guid"], PRODUCT_GUID)
            self.assertEqual(meta["install_types"], ["Content"])
            self.assertEqual(meta["product_tags"], ["DAZStudio4_5", "DSON_Poser"])
            self.assertEqual(meta["user_order_date"], "2026-01-02T03:04:05Z")
            self.assertEqual(meta["installer_date"], "2026-01-03T03:04:05Z")
            self.assertEqual(meta["producto_id"], "16280")
            self.assertEqual(meta["parte"], 1)
            self.assertTrue(meta["manifest_present"])
            self.assertTrue(meta["supplement_present"])

    def test_runtime_support_dsx_provides_commercial_name_when_root_supplement_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "support-name.zip"
            write_zip(archive, {
                "Content/People/Test/Figure.duf": "{}",
                "Content/Runtime/Support/DAZ_3D_12345_Internal_Name.dsx": (
                    '<Metadata><Product VALUE="Commercial Product Name"/></Metadata>'
                ),
            })

            meta = dm.zip_meta(archive)

            self.assertEqual(meta["nombre"], "Commercial Product Name")
            self.assertFalse(meta["supplement_present"])

    def test_nested_runtime_support_dsx_files_are_installed_without_root_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "nested-dsx.zip"
            write_zip(archive, {
                "Content/People/Test/Figure.duf": "{}",
                "Content/Runtime/Support/Manifest.dsx": "<RuntimeManifest/>",
                "Content/Runtime/Support/Supplement.dsx": "<RuntimeSupplement/>",
            })

            entries = dm.zip_entries(archive)
            meta = dm.zip_meta(archive)

            self.assertEqual(
                {item["rel"] for item in entries},
                {
                    "People/Test/Figure.duf",
                    "Runtime/Support/Manifest.dsx",
                    "Runtime/Support/Supplement.dsx",
                },
            )
            self.assertFalse(meta["manifest_present"])
            self.assertFalse(meta["supplement_present"])
            self.assertIsNone(meta["global_id"])
            self.assertIsNone(meta["nombre"])

    def test_nested_dsx_files_are_preserved_even_when_root_controls_exist(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "root-and-nested.zip"
            manifest = manifest_xml(
                file_entry("Content/Runtime/Support/Manifest.dsx")
                + file_entry("Content/Runtime/Support/Supplement.dsx")
            )
            write_zip(archive, {
                "Manifest.dsx": manifest,
                "Content/Runtime/Support/Manifest.dsx": "<RuntimeManifest/>",
                "Content/Runtime/Support/Supplement.dsx": "<RuntimeSupplement/>",
            })

            entries = dm.zip_entries(archive)

            self.assertEqual(
                [item["rel"] for item in entries],
                ["Runtime/Support/Manifest.dsx", "Runtime/Support/Supplement.dsx"],
            )

    def test_manifest_only_installs_files_declared_in_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "declared-only.zip"
            manifest = manifest_xml(file_entry("Content/People/Test/Figure.duf"))
            write_zip(archive, {
                "Manifest.dsx": manifest,
                "Content/People/Test/Figure.duf": "{}",
                "Content/Documentation/Readme.txt": "ignored by manifest",
            })

            entries = dm.zip_entries(archive)

            self.assertEqual([item["rel"] for item in entries], ["People/Test/Figure.duf"])

    def test_manifest_resolves_values_relative_to_content_root(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "relative-content.zip"
            manifest = manifest_xml(file_entry("People/Test/Figure.duf"))
            write_zip(archive, {
                "Manifest.dsx": manifest,
                "Package/Content/People/Test/Figure.duf": "{}",
            })

            entries = dm.zip_entries(archive)

            self.assertEqual([item["rel"] for item in entries], ["People/Test/Figure.duf"])
            self.assertEqual(entries[0]["entry"], "Package/Content/People/Test/Figure.duf")

    def test_unsupported_install_types_are_blocked(self) -> None:
        for install_type in ("Software", "Plugin", "Content,Software"):
            with self.subTest(install_type=install_type), tempfile.TemporaryDirectory() as folder:
                archive = Path(folder) / "unsupported-install-type.zip"
                supplement = (
                    '<ProductSupplement VERSION="0.1">'
                    f'<InstallTypes VALUE="{install_type}"/>'
                    '</ProductSupplement>'
                )
                write_zip(archive, {
                    "Supplement.dsx": supplement,
                    "Content/People/Test/Figure.duf": "{}",
                })

                with self.assertRaisesRegex(dm.PackageManifestError, "InstallTypes"):
                    dm.zip_entries(archive)

    def test_manifest_rejects_unsupported_action_and_target(self) -> None:
        variants = (
            (file_entry("Content/People/Test/Figure.duf", action="Execute"), "ACTION"),
            (file_entry("Content/People/Test/Figure.duf", target="Application"), "TARGET"),
        )
        for entry, expected in variants:
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as folder:
                archive = Path(folder) / "unsupported.zip"
                write_zip(archive, {
                    "Manifest.dsx": manifest_xml(entry),
                    "Content/People/Test/Figure.duf": "{}",
                })
                with self.assertRaisesRegex(dm.PackageManifestError, expected):
                    dm.zip_entries(archive)

    def test_manifest_rejects_traversal_and_missing_files(self) -> None:
        values = (
            ("Content/../outside.txt", "ruta VALUE no válida"),
            ("Content/People/Missing.duf", "no existe"),
        )
        for value, expected in values:
            with self.subTest(value=value), tempfile.TemporaryDirectory() as folder:
                archive = Path(folder) / "invalid-path.zip"
                write_zip(archive, {
                    "Manifest.dsx": manifest_xml(file_entry(value)),
                    "Content/People/Existing.duf": "{}",
                })
                with self.assertRaisesRegex(dm.PackageManifestError, expected):
                    dm.zip_entries(archive)

    def test_manifest_rejects_duplicate_root_control_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "duplicate-control.zip"
            manifest = manifest_xml(file_entry("Content/People/Test/Figure.duf"))
            write_zip(archive, {
                "Manifest.dsx": manifest,
                "./Manifest.dsx": manifest,
                "Content/People/Test/Figure.duf": "{}",
            })

            with self.assertRaisesRegex(dm.PackageManifestError, "más de un Manifest.dsx"):
                dm.zip_entries(archive)

    def test_manifest_rejects_entities_and_malformed_xml(self) -> None:
        samples = (
            '<!DOCTYPE DAZInstallManifest [<!ENTITY x "x">]>'
            '<DAZInstallManifest VERSION="0.1">'
            '<File TARGET="Content" ACTION="Install" VALUE="Content/People/A.duf"/>'
            '</DAZInstallManifest>',
            '<DAZInstallManifest VERSION="0.1"><File>',
        )
        for xml in samples:
            with self.subTest(xml=xml[:20]), tempfile.TemporaryDirectory() as folder:
                archive = Path(folder) / "invalid-xml.zip"
                write_zip(archive, {
                    "Manifest.dsx": xml,
                    "Content/People/A.duf": "{}",
                })
                with self.assertRaises(dm.PackageManifestError):
                    dm.zip_entries(archive)

    def test_manifest_rejects_duplicate_install_destinations(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "duplicate-target.zip"
            manifest = manifest_xml(
                file_entry("Content/People/Test/Figure.duf")
                + file_entry("People/Test/Figure.duf")
            )
            write_zip(archive, {
                "Manifest.dsx": manifest,
                "Content/People/Test/Figure.duf": "{}",
            })

            with self.assertRaisesRegex(dm.PackageManifestError, "más de una vez"):
                dm.zip_entries(archive)


if __name__ == "__main__":
    unittest.main()
