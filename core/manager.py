#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daz Asset Manager
=================
Ayuda a instalar y desinstalar assets de Daz Studio a mano, sin dejar basura.

Idea:
  1) Tu librería "buena" se guarda como BASE (una foto de todos sus archivos).
  2) Instalas un asset a mano (copiando el ZIP a la librería).
  3) El script compara contra la BASE: lo nuevo es el asset.
     - Si te gusta: lo CONSERVAS (se registra como producto y pasa a la base).
     - Si no: lo mandas a CUARENTENA (no se borra de verdad, se puede restaurar).
  También puede desinstalar desde el ZIP original o por producto registrado.

Solo usa la librería estándar de Python (3.8 o superior).
No pongas este script dentro de tu librería de contenido.
"""
import xml.etree.ElementTree as ET
import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]  # raíz del proyecto
DATA_DIR = APP_DIR / "daz_manager_datos"
CONFIG = DATA_DIR / "config.json"
BASELINE = DATA_DIR / "base.json"
PRODUCTS = DATA_DIR / "productos"
QUARANTINE = DATA_DIR / "cuarentena"
INSTALLATIONS = DATA_DIR / "instalaciones"
PENDING = DATA_DIR / "carpetas_pendientes.json"

IGNORE_NAMES = {"thumbs.db", ".ds_store", "desktop.ini"}
ZIP_IGNORE = {"manifest.dsx", "supplement.dsx"}  # Solo se excluyen en la raíz del ZIP.
MAX_DSX_BYTES = 5_000_000
IS_WIN = os.name == "nt"

class PackageManifestError(ValueError):
    """El manifiesto DSX no puede procesarse de forma segura."""


# ------------------------------------------------- archivos (Windows-friendly)
def lp(p):
    """Ruta extendida de Windows: permite rutas de más de 260 caracteres."""
    p = os.path.abspath(str(p))
    if IS_WIN and not p.startswith("\\\\?\\"):
        return "\\\\?\\UNC\\" + p[2:] if p.startswith("\\\\") else "\\\\?\\" + p
    return p


def isfile(p):
    return os.path.isfile(lp(p))


def _remove(p):
    try:
        os.remove(lp(p))
    except PermissionError:
        os.chmod(lp(p), stat.S_IWRITE)      # quizá es de solo lectura
        os.remove(lp(p))


def move_file(src, dst):
    """Mueve un archivo (también entre discos). Si no puede quitar el original,
    deshace la copia y avisa con una excepción: nunca deja duplicados."""
    os.makedirs(lp(os.path.dirname(str(dst))), exist_ok=True)
    try:
        os.replace(lp(src), lp(dst))
        return
    except OSError:
        pass
    shutil.copy2(lp(src), lp(dst))
    try:
        _remove(src)
    except OSError:
        try:
            _remove(dst)
        except OSError:
            pass
        raise


# ----------------------------------------------------------------- utilidades
def ensure_dirs():
    for d in (DATA_DIR, PRODUCTS, QUARANTINE, INSTALLATIONS):
        d.mkdir(parents=True, exist_ok=True)


def _atomic_write_json(path, data):
    """Escribe JSON en temporal y lo sustituye solo cuando está completo."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with open(lp(tmp), "x", encoding="utf-8") as stream:
            json.dump(data, stream, indent=1, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(lp(tmp), lp(path))
    except Exception:
        try:
            os.remove(lp(tmp))
        except OSError:
            pass
        raise


def _sha256_file(path):
    digest = hashlib.sha256()
    size = 0
    with open(lp(path), "rb") as stream:
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            digest.update(chunk)
    return size, digest.hexdigest()


def human(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def confirm(msg):
    return input(f"{msg} [s/N]: ").strip().lower() in ("s", "si", "sí", "y", "yes")


def safe_name(name):
    cleaned = "".join(c if (c.isalnum() or c in " -_.") else "_" for c in name).strip()
    return cleaned or "producto"


def stamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def load_config():
    if CONFIG.exists():
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    return {}


def get_library():
    cfg = load_config()
    lib = cfg.get("library")
    if lib and Path(lib).is_dir():
        return Path(lib)
    while True:
        p = input("Ruta de tu librería de contenido\n"
                  "(ej. C:\\Users\\TuUsuario\\Documents\\DAZ 3D\\Studio\\My Library): ")
        p = p.strip().strip('"')
        if Path(p).is_dir():
            cfg["library"] = p
            CONFIG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
            return Path(p)
        print("Esa carpeta no existe, intenta de nuevo.")


def target(lib, rel):
    """Ruta absoluta de rel dentro de lib; None si se sale de la librería."""
    p = (lib / rel).resolve()
    try:
        p.relative_to(lib.resolve())
    except ValueError:
        return None
    return p


# ------------------------------------------------------------- escaneo / base
def scan(lib):
    """Devuelve {ruta_en_minúsculas: (ruta_original, tamaño, mtime_ns)}."""
    result = {}
    count = 0
    for root, _dirs, files in os.walk(lib):
        for f in files:
            if f.lower() in IGNORE_NAMES:
                continue
            full = os.path.join(root, f)
            try:
                st = os.stat(lp(full))
            except OSError:
                continue
            rel = os.path.relpath(full, lib).replace("\\", "/")
            result[rel.lower()] = (rel, st.st_size, st.st_mtime_ns)
            count += 1
            if count % 2000 == 0:
                print(f"\r  Escaneando... {count} archivos", end="", flush=True)
    print(f"\r  Escaneo listo: {count} archivos.          ")
    return result


def save_baseline(snap):
    if BASELINE.exists():
        shutil.copy2(BASELINE, DATA_DIR / "base.anterior.json")
    data = {v[0]: [v[1], v[2]] for v in snap.values()}
    _atomic_write_json(BASELINE, data)


def load_baseline():
    if not BASELINE.exists():
        return None
    data = json.loads(BASELINE.read_text(encoding="utf-8"))
    return {k.lower(): (k, v[0], v[1]) for k, v in data.items()}


# ------------------------------------------------------------------ productos
def load_products():
    out = {}
    for f in sorted(PRODUCTS.glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        d["_path"] = f
        out[d["nombre"]] = d
    return out


def save_product(name, files, origin, extra=None):
    if (PRODUCTS / (safe_name(name) + ".json")).exists():
        name = f"{name}_{stamp()}"
    d = {"nombre": name,
         "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
         "origen": origin,
         "archivos": sorted(files)}
    d.update(extra or {})
    _atomic_write_json(PRODUCTS / (safe_name(name) + ".json"), d)
    return name


def split_shared(rels, products, exclude=()):
    """Separa archivos que pertenecen a OTROS productos registrados."""
    owners = {}
    for name, d in products.items():
        if name in exclude:
            continue
        for f in d["archivos"]:
            owners.setdefault(f.lower(), []).append(name)
    ok, shared = [], {}
    for r in rels:
        o = owners.get(r.lower())
        if o:
            shared[r] = o
        else:
            ok.append(r)
    return ok, shared


def forget(removed):
    """Quita archivos eliminados de la base y de los registros de productos."""
    rs = {r.lower() for r in removed}
    base = load_baseline()
    if base is not None:
        save_baseline({k: v for k, v in base.items() if k not in rs})
    for _name, d in load_products().items():
        rest = [f for f in d["archivos"] if f.lower() not in rs]
        if len(rest) == len(d["archivos"]):
            continue
        path = d.pop("_path")
        if rest:
            d["archivos"] = rest
            d.pop("tamano", None)
            path.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
        else:
            path.unlink()


# ----------------------------------------------------------------- cuarentena
def exists_rel(lib, rel):
    t = target(lib, rel)
    return bool(t) and isfile(t)


def _try_rmdir(d):
    """Borra la carpeta si está vacía o solo tiene basura de Windows (Thumbs.db...)."""
    try:
        names = os.listdir(lp(d))
        if any(n.lower() not in IGNORE_NAMES for n in names):
            return False
        for n in names:
            _remove(os.path.join(str(d), n))
        os.rmdir(lp(d))
        return True
    except OSError:
        return False


def prune_empty(lib, rels):
    """Quita las carpetas que quedaron vacías al mover esos archivos (nunca las de
    primer nivel: People, data, Runtime...). Devuelve cuántas."""
    libr = lib.resolve()
    dirs = {(libr / r).parent for r in rels}
    removed = 0
    for d in sorted(dirs, key=lambda p: len(p.parts), reverse=True):
        while d != libr and libr in d.parents and len(d.relative_to(libr).parts) >= 2:
            if not _try_rmdir(d):
                break
            removed += 1
            d = d.parent
    return removed


def _load_pending():
    try:
        return set(json.loads(PENDING.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return set()


def _add_pending(rels):
    """Recuerda las carpetas de archivos que NO se pudieron mover (p. ej. en uso),
    para limpiarlas luego si quedan vacías. Así nunca se tocan carpetas vacías ajenas."""
    pend = _load_pending()
    for r in rels:
        parts = r.split("/")[:-1]
        for i in range(2, len(parts) + 1):
            pend.add("/".join(parts[:i]))
    if pend:
        PENDING.write_text(json.dumps(sorted(pend), ensure_ascii=False), encoding="utf-8")


def pending_empty_dirs(lib):
    """Carpetas recordadas por _add_pending que ya están vacías (o solo con Thumbs.db)."""
    gone, out = set(), []        # de la más profunda a la menos; solo carpetas recordadas
    for rel in sorted(_load_pending(), key=lambda r: -r.count("/")):
        p = os.path.join(str(lib), *rel.split("/"))
        try:
            names = os.listdir(lp(p))
        except OSError:
            continue
        if all(n.lower() in IGNORE_NAMES or os.path.join(p, n) in gone for n in names):
            gone.add(p)
            out.append(p)
    return out


def remove_pending_dirs(lib, paths):
    """Borra esas carpetas (en el orden dado: hijas antes que padres). Una carpeta que
    tenga cualquier otra cosa dentro, aunque sea una carpeta vacía ajena, no se toca."""
    n = sum(1 for p in paths if _try_rmdir(p))
    keep = {r for r in _load_pending() if os.path.isdir(lp(os.path.join(str(lib), *r.split("/"))))}
    PENDING.write_text(json.dumps(sorted(keep), ensure_ascii=False), encoding="utf-8")
    return n


def quarantine(lib, rels, label):
    dest_root = QUARANTINE / f"{stamp()}_{safe_name(label)}"
    moved, errors = [], []
    for rel in rels:
        src = target(lib, rel)
        if not src or not isfile(src):
            continue
        try:
            move_file(src, dest_root / rel)
            moved.append(rel)
        except OSError as e:
            errors.append((rel, str(e)))
    prune_empty(lib, moved)
    _add_pending([r for r, _e in errors])
    return dest_root, moved, errors


def restore_quarantine(lib, folder):
    """Devuelve una carpeta de cuarentena a la librería. -> (restaurados, omitidos, errores)"""
    restored, skipped, errors = [], [], []
    top = lp(folder)
    for root, _d, files in os.walk(top):
        for f in files:
            src = os.path.join(root, f)
            rel = os.path.relpath(src, top).replace("\\", "/")
            dst = Path(lib) / rel
            if isfile(dst):
                skipped.append(rel)
                continue
            try:
                move_file(src, dst)
                restored.append(rel)
            except OSError as e:
                errors.append((rel, str(e)))
    if not skipped and not errors:
        shutil.rmtree(top, ignore_errors=True)
    return restored, skipped, errors


def dir_stats(folder):
    count = size = 0
    for root, _d, files in os.walk(lp(folder)):
        for f in files:
            count += 1
            try:
                size += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return count, size


def summarize(lib, rels, sample=12):
    groups, total = {}, 0
    for r in rels:
        top = r.split("/")[0]
        try:
            sz = os.stat(lp(lib / r)).st_size
        except OSError:
            sz = 0
        g = groups.setdefault(top, [0, 0])
        g[0] += 1
        g[1] += sz
        total += sz
    print(f"  Total: {len(rels)} archivos ({human(total)})")
    for top, (c, s) in sorted(groups.items()):
        print(f"   - {top}: {c} archivos ({human(s)})")
    print("  Ejemplos:")
    for r in rels[:sample]:
        print("    " + r)
    if len(rels) > sample:
        print(f"    ... y {len(rels) - sample} más")


def report_move(dest, moved, errors):
    print(f"\n  Movidos a cuarentena: {len(moved)} archivos")
    print(f"  Carpeta: {dest}")
    if errors:
        print(f"  ATENCIÓN: {len(errors)} archivos no se pudieron mover (¿en uso?):")
        for rel, e in errors[:5]:
            print(f"    {rel}: {e}")


# ------------------------------------------------------------------- acciones
def action_base(lib):
    if BASELINE.exists():
        print("Ya existe una base. Actualizarla significa que TODO lo que hay ahora en la\n"
              "librería (incluido lo que no hayas revisado) pasa a ser 'lo que quiero conservar'.")
        if not confirm("¿Actualizar la base?"):
            return
    snap = scan(lib)
    save_baseline(snap)
    print(f"Base guardada con {len(snap)} archivos.")


def ask_name():
    n = input("Nombre del producto (Enter = automático): ").strip()
    return n or f"instalacion_{stamp()}"


def action_detect(lib):
    base = load_baseline()
    if base is None:
        print("Primero crea la base (opción 1).")
        return
    cur = scan(lib)
    new = sorted(v[0] for k, v in cur.items() if k not in base)
    changed = sorted(v[0] for k, v in cur.items()
                     if k in base and (base[k][1], base[k][2]) != (v[1], v[2]))
    gone = [k for k in base if k not in cur]

    if gone:
        print(f"  Nota: {len(gone)} archivos de la base ya no existen (los borraste tú).")
    if changed:
        print(f"\n  AVISO: {len(changed)} archivos existentes fueron SOBRESCRITOS por la instalación.")
        print("  Estos nunca se borran automáticamente (podrían ser de otro producto):")
        for r in changed[:8]:
            print("    " + r)
        if len(changed) > 8:
            print(f"    ... y {len(changed) - 8} más")
    if not new:
        print("\nNo hay archivos nuevos respecto a la base.")
        return

    print(f"\nArchivos NUEVOS desde la base:")
    summarize(lib, new)
    choice = input("\n¿Qué hacer? [C]onservar / [B]orrar (cuarentena) / [N]ada: ").strip().lower()
    if choice == "c":
        name = save_product(ask_name(), new, "instalación detectada")
        nb = {k: v for k, v in base.items() if k in cur}
        for r in new + changed:
            nb[r.lower()] = cur[r.lower()]
        save_baseline(nb)
        print(f"Producto '{name}' registrado y añadido a la base.")
    elif choice == "b":
        name = ask_name()
        if not confirm(f"¿Mover {len(new)} archivos a cuarentena?"):
            return
        dest, moved, errors = quarantine(lib, new, name)
        report_move(dest, moved, errors)
        forget(moved)
        if changed:
            print("  Los archivos sobrescritos se quedaron como están (no se tocaron).")
    else:
        print("No se hizo nada.")


def _zip_fix_name(info):
    """Nombre del archivo dentro del ZIP; corrige los ZIP sin marca UTF-8."""
    n = info.filename
    if not (info.flag_bits & 0x800):
        try:    # Python lo leyó como cp437; si en realidad era UTF-8, se corrige
            n = n.encode("cp437").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return n.replace("\\", "/")


def _zip_safe_parts(name):
    """Normaliza una ruta interna y rechaza rutas absolutas o con traversal."""
    value = str(name).replace("\\", "/")
    if value.startswith("/") or re.match(r"^[A-Za-z]:", value):
        return None
    parts = []
    for part in value.split("/"):
        if part in ("", "."):
            continue
        if part == ".." or ":" in part or "\x00" in part:
            return None
        parts.append(part)
    return parts


def _is_root_dsx(info, filename):
    """True solo para Manifest/Supplement ubicados en la raíz real del ZIP."""
    if info.is_dir() or info.filename.endswith(("/", "\\")):
        return False
    parts = _zip_safe_parts(_zip_fix_name(info))
    return bool(parts and len(parts) == 1 and parts[0].casefold() == filename.casefold())


def _find_root_dsx(z, filename):
    matches = [info for info in z.infolist() if _is_root_dsx(info, filename)]
    if len(matches) > 1:
        raise PackageManifestError(
            f"El ZIP contiene más de un {filename} en la raíz; no se puede determinar cuál usar."
        )
    return matches[0] if matches else None


def _xml_local_name(tag):
    return str(tag).rsplit("}", 1)[-1]


def _read_dsx_root(z, filename, expected_root):
    """Lee un DSX de control de la raíz y valida su XML sin resolver entidades."""
    info = _find_root_dsx(z, filename)
    if info is None:
        return None
    if info.file_size > MAX_DSX_BYTES:
        raise PackageManifestError(
            f"{filename} supera el límite seguro de {MAX_DSX_BYTES // 1000000} MB."
        )
    try:
        raw = z.read(info)
        if len(raw) > MAX_DSX_BYTES:
            raise PackageManifestError(f"{filename} supera el límite seguro de tamaño.")
        decoded = raw.decode("utf-8-sig")
    except (OSError, UnicodeDecodeError, RuntimeError, zipfile.BadZipFile) as exc:
        raise PackageManifestError(f"No se pudo leer {filename}: {exc}") from exc

    upper = decoded.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        raise PackageManifestError(
            f"{filename} contiene declaraciones DTD/ENTITY no admitidas."
        )
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise PackageManifestError(f"{filename} no contiene XML válido: {exc}") from exc

    if _xml_local_name(root.tag).casefold() != expected_root.casefold():
        raise PackageManifestError(
            f"{filename} debe tener un elemento raíz {expected_root}."
        )
    version = root.attrib.get("VERSION")
    if version and version.strip() != "0.1":
        raise PackageManifestError(
            f"{filename} usa VERSION={version!r}; solo se admite la versión 0.1."
        )
    return root


def _dsx_value(root, element_name):
    """Devuelve el primer atributo VALUE de un elemento hijo, si existe."""
    if root is None:
        return None
    for child in list(root):
        if _xml_local_name(child.tag).casefold() == element_name.casefold():
            value = child.attrib.get("VALUE")
            if value is not None:
                value = value.strip()
                return value or None
    return None


def _dsx_csv(root, element_name):
    value = _dsx_value(root, element_name)
    return [part.strip() for part in value.split(",") if part.strip()] if value else []


def dsx_product_name(raw, filename=None):
    """Extrae el nombre comercial de un DSX de soporte, con fallback conservador."""
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    if not isinstance(raw, (bytes, bytearray)) or len(raw) > MAX_DSX_BYTES:
        raw = b""

    if raw:
        try:
            decoded = bytes(raw).decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                decoded = bytes(raw).decode("utf-16")
            except UnicodeDecodeError:
                decoded = ""
        upper = decoded.upper()
        if decoded and "<!DOCTYPE" not in upper and "<!ENTITY" not in upper:
            try:
                root = ET.fromstring(decoded)
            except ET.ParseError:
                root = None
            if root is not None:
                for wanted in ("productname", "product"):
                    for element in root.iter():
                        if _xml_local_name(element.tag).casefold() != wanted:
                            continue
                        value = (element.attrib.get("VALUE") or "").strip()
                        if value:
                            return value

    if filename:
        stem = Path(str(filename).replace("\\", "/")).stem
        match = re.match(r"^(.*?)_(\d+)_(.+)$", stem)
        if match:
            return match.group(3).replace("_", " ").strip() or None
    return None


def _validate_supported_install_types(supplement_root):
    """Solo admite paquetes de contenido; Software/Plugin requieren otro destino."""
    types = _dsx_csv(supplement_root, "InstallTypes")
    unsupported = [value for value in types if value.casefold() != "content"]
    if unsupported:
        values = ", ".join(unsupported)
        raise PackageManifestError(
            "Supplement.dsx declara InstallTypes no compatibles con una biblioteca "
            f"de contenido: {values}. Solo se admite Content."
        )


def _manifest_entries(z, infos, manifest_root):
    """Resuelve exclusivamente File/TARGET=Content/ACTION=Install del manifiesto."""
    root_allowed = {
        "globalid", "productname", "productstoreidx", "productfileguid",
        "producttags", "installtypes", "userorderdate", "installerdate",
    }
    file_records = []
    for child in list(manifest_root):
        tag = _xml_local_name(child.tag).casefold()
        if tag in root_allowed:
            continue
        if tag != "file":
            raise PackageManifestError(
                f"Manifest.dsx contiene el elemento {tag!r}, que todavía no está soportado."
            )

        attrs = {key.upper(): (value or "").strip() for key, value in child.attrib.items()}
        action = attrs.get("ACTION", "").casefold()
        target = attrs.get("TARGET", "").casefold()
        if action != "install" or target != "content":
            raise PackageManifestError(
                "Manifest.dsx contiene una entrada no compatible: "
                f"ACTION={attrs.get('ACTION') or '(ausente)'!r}, "
                f"TARGET={attrs.get('TARGET') or '(ausente)'!r}. "
                "Solo se admite ACTION=Install con TARGET=Content."
            )

        for flag_name in ("EXECUTEONINSTALL", "EXECUTEONUNINSTALL", "EXECUTEELEVATED"):
            flag = attrs.get(flag_name, "").casefold()
            if flag not in ("", "false", "0", "no"):
                raise PackageManifestError(
                    f"Manifest.dsx solicita {flag_name}; las acciones ejecutables no están soportadas."
                )
        if attrs.get("VARIABLE"):
            raise PackageManifestError(
                "Manifest.dsx solicita una variable de instalación; SetVariable no está soportado."
            )
        platform = attrs.get("PLATFORM", "").casefold()
        if platform and platform != "pc":
            raise PackageManifestError(
                f"Manifest.dsx usa PLATFORM={attrs['PLATFORM']!r}; solo se admite PC."
            )
        bitarch = attrs.get("BITARCH", "")
        if bitarch and bitarch != "64":
            raise PackageManifestError(
                f"Manifest.dsx usa BITARCH={bitarch!r}; solo se admite 64 bits."
            )

        value = attrs.get("VALUE")
        parts = _zip_safe_parts(value) if value else None
        if not parts or len(parts) < 2:
            raise PackageManifestError(
                f"Manifest.dsx contiene una ruta VALUE no válida: {value!r}."
            )
        file_records.append((value, parts))

    if not file_records:
        raise PackageManifestError(
            "Manifest.dsx no contiene entradas File compatibles para instalar."
        )

    archive_records = []
    has_content = False
    for info in infos:
        if info.is_dir() or info.filename.endswith(("/", "\\")):
            continue
        if _is_root_dsx(info, "manifest.dsx") or _is_root_dsx(info, "supplement.dsx"):
            continue
        parts = _zip_safe_parts(_zip_fix_name(info))
        if not parts:
            continue
        content_idx = next(
            (index for index, part in enumerate(parts[:2]) if part.casefold() == "content"),
            None,
        )
        if content_idx is not None:
            has_content = True
        archive_records.append((info, parts, content_idx))

    raw_index = {}
    for info, parts, content_idx in archive_records:
        key = "/".join(parts).casefold()
        raw_index.setdefault(key, []).append((info, parts, content_idx))

    rel_index = {}
    for info, parts, content_idx in archive_records:
        if has_content:
            rel_parts = parts[content_idx + 1:] if content_idx is not None else []
        else:
            rel_parts = parts
        if len(rel_parts) < 2:
            continue
        rel = "/".join(rel_parts)
        rel_index.setdefault(rel.casefold(), []).append((info, rel))

    out, selected = [], set()
    installed_paths = set()
    for original_value, value_parts in file_records:
        full_key = "/".join(value_parts).casefold()
        direct = raw_index.get(full_key)
        if direct:
            candidates = direct
            if len(candidates) != 1:
                raise PackageManifestError(
                    f"La ruta {original_value!r} aparece varias veces en el ZIP."
                )
            info, archive_parts, content_idx = candidates[0]
            if has_content:
                rel_parts = (
                    archive_parts[content_idx + 1:]
                    if content_idx is not None else []
                )
            else:
                rel_parts = archive_parts
            if len(rel_parts) < 2:
                raise PackageManifestError(
                    f"La ruta {original_value!r} no está dentro de una ruta de contenido válida."
                )
            rel = "/".join(rel_parts)
        else:
            value_content_idx = next(
                (index for index, part in enumerate(value_parts[:2])
                 if part.casefold() == "content"),
                None,
            )
            rel_parts = (
                value_parts[value_content_idx + 1:]
                if value_content_idx is not None else value_parts
            )
            rel_key = "/".join(rel_parts).casefold()
            candidates = rel_index.get(rel_key, [])
            if not candidates:
                raise PackageManifestError(
                    f"Manifest.dsx referencia {original_value!r}, pero ese archivo no existe "
                    "en el ZIP o no puede resolverse dentro de Content."
                )
            if len(candidates) != 1:
                raise PackageManifestError(
                    f"Manifest.dsx referencia {original_value!r}, pero coincide con varias "
                    "entradas del ZIP."
                )
            info, rel = candidates[0]

        rel_key = rel.casefold()
        if rel_key in installed_paths:
            raise PackageManifestError(
                f"Manifest.dsx referencia más de una vez el destino {rel!r}."
            )
        installed_paths.add(rel_key)
        selected.add(info.filename)
        out.append({
            "rel": rel,
            "entry": info.filename,
            "size": info.file_size,
            "crc": info.CRC,
        })

    skipped = [
        info.filename for info in infos
        if not info.is_dir() and info.filename not in selected
    ]
    return out, skipped


def zip_scan(zpath):
    """-> (entradas, ignorados). Entrada: {rel, entry, size, crc}.

    Los manifiestos de control solo se reconocen en la raíz del ZIP. Si existe
    Manifest.dsx, sus entradas File son la fuente de verdad: únicamente se
    admiten ACTION=Install y TARGET=Content. Sin manifiesto se mantiene el
    análisis heurístico anterior, preservando los DSX anidados en el contenido.
    """
    with zipfile.ZipFile(zpath) as z:
        infos = [
            info for info in z.infolist()
            if not info.is_dir() and not info.filename.endswith(("/", "\\"))
        ]
        supplement_root = _read_dsx_root(z, "Supplement.dsx", "ProductSupplement")
        _validate_supported_install_types(supplement_root)
        manifest_root = _read_dsx_root(z, "Manifest.dsx", "DAZInstallManifest")
        if manifest_root is not None:
            return _manifest_entries(z, infos, manifest_root)

    items = []
    for info in infos:
        parts = _zip_safe_parts(_zip_fix_name(info))
        if parts is None:
            items.append((info, [], None))
            continue
        idx = next(
            (k for k, part in enumerate(parts[:2]) if part.casefold() == "content"),
            None,
        )
        items.append((info, parts, idx))
    has_content = any(idx is not None for _info, _parts, idx in items)
    out, skipped = [], []
    for info, parts, idx in items:
        # Manifest.dsx y Supplement.dsx son archivos de control solo en la raíz.
        is_control = len(parts) == 1 and parts[0].casefold() in ZIP_IGNORE
        if has_content:
            parts = parts[idx + 1:] if idx is not None else []
        ok = (
            not is_control and len(parts) >= 2
            and all(part not in ("..", "") and ":" not in part for part in parts)
        )
        if ok:
            out.append({
                "rel": "/".join(parts),
                "entry": info.filename,
                "size": info.file_size,
                "crc": info.CRC,
            })
        else:
            skipped.append(info.filename)
    return out, skipped

def zip_entries(zpath):
    return zip_scan(zpath)[0]


def zip_files(zpath):
    ents, skipped = zip_scan(zpath)
    return [e["rel"] for e in ents], skipped


def product_locations(rels):
    """Dónde quedó un producto: [(carpeta_común_más_profunda, nº_archivos)],
    una por carpeta raíz (People, data, Runtime...)."""
    groups = {}
    for r in rels:
        parts = r.split("/")[:-1]
        groups.setdefault(parts[0] if parts else "", []).append(parts)
    return [("/".join(os.path.commonprefix(pl)), len(pl)) for _t, pl in sorted(groups.items())]


def leftovers(lib, rels, products, exclude=()):
    """De los archivos de un producto: cuáles siguen en la librería y por qué."""
    ok, shared = split_shared(rels, products, exclude)
    return {"quedan": [r for r in ok if exists_rel(lib, r)],
            "compartidos": {r: o for r, o in shared.items() if exists_rel(lib, r)}}


def search_files(lib, text, limit=5000):
    """Archivos de la librería cuya ruta contiene el texto (sin distinguir mayúsculas)."""
    t, out, top = text.lower().strip(), [], str(lib)
    for root, _d, files in os.walk(top):
        for f in files:
            if f.lower() in IGNORE_NAMES:
                continue
            rel = os.path.relpath(os.path.join(root, f), top).replace("\\", "/")
            if t in rel.lower():
                out.append(rel)
                if len(out) >= limit:
                    return sorted(out)
    return sorted(out)


def daz_running():
    """True si Daz Studio parece estar abierto (solo se comprueba en Windows)."""
    if not IS_WIN:
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq DAZStudio.exe", "/NH"],
                             capture_output=True, text=True, timeout=6,
                             creationflags=0x08000000).stdout
        return "dazstudio.exe" in out.lower()
    except Exception:  # noqa: BLE001
        return False


def action_zip(lib):
    zp = input("Ruta del ZIP (puedes arrastrarlo a esta ventana): ").strip().strip('"')
    if not Path(zp).is_file():
        print("Ese archivo no existe.")
        return
    try:
        files, skipped = zip_files(zp)
    except (zipfile.BadZipFile, PackageManifestError) as exc:
        print(f"No se puede analizar el ZIP: {exc}")
        return
    present = []
    for r in files:
        if exists_rel(lib, r):
            present.append(r)
    print(f"\n  El ZIP trae {len(files)} archivos de contenido "
          f"({len(skipped)} ignorados: manifest, readme, etc.).")
    print(f"  De esos, {len(present)} están en tu librería.")
    if not present:
        print("  Nada que borrar. (Si esperabas encontrarlos, el ZIP puede tener una\n"
              "  estructura distinta a la habitual.)")
        return

    products = load_products()
    zipset = {r.lower() for r in files}
    same = {n for n, d in products.items()
            if d["archivos"] and {f.lower() for f in d["archivos"]} <= zipset}
    ok, shared = split_shared(present, products, same)
    if shared:
        print(f"\n  {len(shared)} archivos pertenecen a OTROS productos registrados y se omiten:")
        for r, owners in list(shared.items())[:6]:
            print(f"    {r}  <- {', '.join(owners)}")
    if not ok:
        print("  No queda nada que borrar.")
        return
    print("\n  Se moverán a cuarentena:")
    summarize(lib, ok)
    print("  (Si compartes archivos con productos NO registrados, también se irán;\n"
          "   por eso van a cuarentena y se pueden restaurar.)")
    if not confirm("¿Continuar?"):
        return
    dest, moved, errors = quarantine(lib, ok, Path(zp).stem)
    report_move(dest, moved, errors)
    forget(moved)


def action_list():
    products = load_products()
    if not products:
        print("No hay productos registrados todavía.")
        return []
    names = sorted(products)
    for i, n in enumerate(names, 1):
        d = products[n]
        print(f"  {i}. {n}  ({len(d['archivos'])} archivos, {d['fecha']})")
    return names


def pick(prompt, maxn):
    s = input(prompt).strip()
    if s.isdigit() and 1 <= int(s) <= maxn:
        return int(s)
    return None


def action_uninstall_registered(lib):
    names = action_list()
    if not names:
        return
    n = pick("\nNúmero del producto a desinstalar (Enter = cancelar): ", len(names))
    if n is None:
        return
    name = names[n - 1]
    products = load_products()
    files = products[name]["archivos"]
    ok, shared = split_shared(files, products, {name})
    existing = [r for r in ok if exists_rel(lib, r)]
    if shared:
        print(f"  {len(shared)} archivos también pertenecen a otros productos y se omiten.")
    if not existing:
        print("  No quedan archivos de este producto en la librería.")
        return
    summarize(lib, existing)
    if not confirm(f"¿Mover '{name}' a cuarentena?"):
        return
    dest, moved, errors = quarantine(lib, existing, name)
    report_move(dest, moved, errors)
    forget(moved)


def action_quarantine(lib):
    folders = sorted(p for p in QUARANTINE.iterdir() if p.is_dir())
    if not folders:
        print("La cuarentena está vacía.")
        return
    for i, f in enumerate(folders, 1):
        c, s = dir_stats(f)
        print(f"  {i}. {f.name}  ({c} archivos, {human(s)})")
    sel = input("\nNúmero de carpeta (o 'todo' para eliminar todas; Enter = cancelar): ").strip().lower()
    if sel == "todo":
        if input("Escribe ELIMINAR para borrar TODA la cuarentena de forma definitiva: ") == "ELIMINAR":
            for f in folders:
                shutil.rmtree(f, ignore_errors=True)
            print("Cuarentena vaciada.")
        return
    if not (sel.isdigit() and 1 <= int(sel) <= len(folders)):
        return
    folder = folders[int(sel) - 1]
    act = input("[R]estaurar a la librería / [E]liminar definitivamente: ").strip().lower()
    if act == "e":
        if input("Escribe ELIMINAR para confirmar: ") == "ELIMINAR":
            shutil.rmtree(folder, ignore_errors=True)
            print("Eliminado.")
    elif act == "r":
        restored, skipped, errors = restore_quarantine(lib, folder)
        print(f"Restaurados: {len(restored)}. Omitidos (ya existían): {len(skipped)}.")
        if errors:
            print(f"ATENCIÓN: {len(errors)} archivos no se pudieron restaurar.")
        print("Tip: usa la opción 2 para volver a registrarlos como producto.")


# ------------------------------------------------- metadatos y ruta en Daz Studio
def zip_meta(zpath):
    """Metadatos de los DSX de control ubicados en la raíz del ZIP."""
    name = Path(zpath).name
    meta = {
        "zip": str(zpath),
        "zip_nombre": name,
        "nombre": None,
        "global_id": None,
        "producto_id": None,
        "parte": None,
        "product_store_idx": None,
        "product_file_guid": None,
        "product_tags": [],
        "install_types": [],
        "user_order_date": None,
        "installer_date": None,
        "manifest_present": False,
        "supplement_present": False,
    }
    match = re.search(r"IM0*([0-9]+)-([0-9]+)", name, re.I)
    if match:
        meta["producto_id"], meta["parte"] = match.group(1), int(match.group(2))

    with zipfile.ZipFile(zpath) as z:
        manifest = _read_dsx_root(z, "Manifest.dsx", "DAZInstallManifest")
        supplement = _read_dsx_root(z, "Supplement.dsx", "ProductSupplement")
        meta["manifest_present"] = manifest is not None
        meta["supplement_present"] = supplement is not None
        if manifest is not None:
            meta["global_id"] = _dsx_value(manifest, "GlobalID")
        if supplement is not None:
            meta["nombre"] = _dsx_value(supplement, "ProductName")
            meta["product_store_idx"] = _dsx_value(supplement, "ProductStoreIDX")
            meta["product_file_guid"] = _dsx_value(supplement, "ProductFileGuid")
            meta["product_tags"] = _dsx_csv(supplement, "ProductTags")
            meta["install_types"] = _dsx_csv(supplement, "InstallTypes")
            meta["user_order_date"] = _dsx_value(supplement, "UserOrderDate")
            meta["installer_date"] = _dsx_value(supplement, "InstallerDate")

        # Supplement.dsx de la raíz tiene prioridad. Si falta ProductName,
        # se intenta recuperar el nombre comercial de Runtime/Support/*.dsx.
        if not meta["nombre"]:
            support_files = []
            for info in z.infolist():
                if info.is_dir() or not info.filename.casefold().endswith(".dsx"):
                    continue
                if info.file_size > MAX_DSX_BYTES:
                    continue
                parts = info.filename.replace("\\", "/").split("/")
                content_index = next(
                    (
                        index for index, part in enumerate(parts[:2])
                        if part.casefold() == "content"
                    ),
                    None,
                )
                if content_index is not None:
                    parts = parts[content_index + 1:]
                if (
                    len(parts) >= 3
                    and parts[0].casefold() == "runtime"
                    and parts[1].casefold() == "support"
                ):
                    support_files.append((info, "/".join(parts)))

            for info, relative_name in sorted(
                support_files, key=lambda item: item[1].casefold()
            ):
                candidate = dsx_product_name(z.read(info), relative_name)
                if candidate:
                    meta["nombre"] = candidate
                    break
    return meta

DAZ_ITEMS = {".duf", ".dsa", ".dse", ".dsb"}          # lo que lista el Content Library
SUPPORT_TOP = {"data", "runtime", "documentation"}     # soporte: no salen como ítems


def daz_view(rels, per_dir=8):
    """Qué verás en el Content Library de Daz Studio:
    [{"ruta": [carpetas], "items": [nombres], "mas": n, "subs": [subcarpetas]}]"""
    dirs = {}
    for r in rels:
        parts = r.split("/")
        if len(parts) < 2 or parts[0].lower() in SUPPORT_TOP:
            continue
        stem, ext = os.path.splitext(parts[-1])
        if ext.lower() in DAZ_ITEMS:
            dirs.setdefault(tuple(parts[:-1]), set()).add(stem)
    shown = []
    for d in sorted(dirs, key=lambda x: (len(x), x)):
        if not any(d[:len(s)] == s for s in shown):
            shown.append(d)
    out = []
    for d in shown:
        items = sorted(dirs[d], key=str.lower)
        subs = sorted({o[len(d)] for o in dirs if len(o) > len(d) and o[:len(d)] == d})
        out.append({"ruta": list(d), "items": items[:per_dir],
                    "mas": max(0, len(items) - per_dir), "subs": subs})
    return out


def daz_path(lib_name, parts):
    return " > ".join(["Daz Studio Formats", lib_name, *parts])


# ------------------------------------------------------- estado «en prueba»
def update_product(name, **fields):
    d = load_products().get(name)
    if not d:
        return False
    path = d.pop("_path")
    d.update(fields)
    _atomic_write_json(path, d)
    return True


def days_since(text):
    try:
        return (datetime.now() - datetime.strptime(text, "%Y-%m-%d %H:%M")).days
    except (ValueError, TypeError):
        return 0


def products_in_trial(days):
    return sorted(n for n, d in load_products().items()
                  if d.get("estado") == "prueba" and days_since(d.get("fecha")) >= days)


# ----------------------------------------------------------------- cuarentena
def quarantine_age(p):
    try:
        return (datetime.now() - datetime.strptime(p.name[:15], "%Y%m%d_%H%M%S")).days
    except ValueError:
        return int((time.time() - p.stat().st_mtime) // 86400)


def quarantine_info():
    out = []
    if QUARANTINE.exists():
        for p in sorted(QUARANTINE.iterdir()):
            if p.is_dir():
                count, size = dir_stats(p)
                out.append({"nombre": p.name, "ruta": p, "archivos": count,
                            "tam": size, "dias": quarantine_age(p)})
    return out


def purge_quarantine(days):
    n = freed = 0
    for q in quarantine_info():
        if q["dias"] >= days:
            shutil.rmtree(lp(q["ruta"]), ignore_errors=True)
            n, freed = n + 1, freed + q["tam"]
    return n, freed


# ------------------------------------------------------------------- texturas
TEX_EXT = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}


def have_pillow():
    try:
        import PIL.Image  # noqa: F401
        return True
    except ImportError:
        return False


def is_texture(rel):
    low = rel.lower()
    return low.startswith("runtime/textures/") and os.path.splitext(low)[1] in TEX_EXT


def image_size(data):
    """(ancho, alto) leyendo solo la cabecera; None si no se puede."""
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) > 24 and data[24] == 16:
        return None                                  # 16 bits: nunca se reducen
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            if im.mode in ("I", "I;16", "I;16B", "I;16L", "F"):
                return None
            return im.size
    except Exception:  # noqa: BLE001
        return None


def reduce_image(data, ext, max_side, quality=90):
    """Reduce una imagen (bytes) para que su lado mayor sea max_side.
    -> (bytes, (w, h), (nw, nh)) o None si no hay que tocarla (o no se puede)."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = 400_000_000
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) > 24 and data[24] == 16:
        return None                                  # PNG de 16 bits: no se toca
    with Image.open(io.BytesIO(data)) as im:
        w, h = im.size
        if max(w, h) <= max_side or im.mode in ("I", "I;16", "I;16B", "I;16L", "F"):
            return None
        k = max_side / max(w, h)
        nw, nh = max(1, round(w * k)), max(1, round(h * k))
        icc = im.info.get("icc_profile")
        if im.format == "JPEG":
            im.draft(im.mode, (nw, nh))              # decodificación más rápida
        if im.mode == "P":
            im = im.convert("RGBA" if "transparency" in im.info else "RGB")
        small = im.resize((nw, nh), Image.LANCZOS)
    buf, e = io.BytesIO(), ext.lower()
    if e in (".jpg", ".jpeg"):
        if small.mode not in ("RGB", "L"):
            small = small.convert("RGB")
        small.save(buf, "JPEG", quality=quality, optimize=True, icc_profile=icc)
    elif e == ".png":
        small.save(buf, "PNG", optimize=True, icc_profile=icc)
    else:
        small.save(buf, "TIFF", compression="tiff_lzw", icc_profile=icc)
    return buf.getvalue(), (w, h), (nw, nh)


def extract_entry(z, entry, dst, rel, max_side=None):
    """Extrae una entrada del ZIP; si es una textura mayor que max_side, la reduce.
    -> {"tam": bytes escritos, "orig": bytes originales, "red": (w, h, nw, nh) o None}"""
    info = z.getinfo(entry)
    data, red = None, None
    if max_side and is_texture(rel) and have_pillow():
        data = z.read(entry)
        try:
            r = reduce_image(data, os.path.splitext(rel)[1], max_side)
        except Exception:  # noqa: BLE001
            r = None
        if r and len(r[0]) < len(data):
            data, red = r[0], (*r[1], *r[2])        # si no mejora, se queda el original
    os.makedirs(lp(dst.parent), exist_ok=True)
    tmp = str(dst) + ".dazmgr.tmp"
    try:
        with open(lp(tmp), "wb") as o:
            if data is not None:
                o.write(data)
            else:
                with z.open(entry) as s:
                    shutil.copyfileobj(s, o, 1024 * 1024)
        os.replace(lp(tmp), lp(dst))
    except OSError:
        try:
            os.remove(lp(tmp))
        except OSError:
            pass
        raise
    return {"tam": os.path.getsize(lp(dst)), "orig": info.file_size, "red": red}


def install_entries(lib, zpath, items, max_side=None, workers=3):
    """Instala [(rel, entry)] del ZIP en la librería, reduciendo texturas si se pide.
    -> {"escritos", "errores", "reducidas", "ahorro", "tam"}"""
    res = {"escritos": [], "errores": [], "reducidas": 0, "ahorro": 0, "tam": 0}
    local, opened, lock = threading.local(), [], threading.Lock()

    def job(it):
        rel, entry = it
        dst = target(lib, rel)
        if dst is None:
            return rel, None, "ruta fuera de la librería"
        z = getattr(local, "z", None)
        if z is None:
            z = local.z = zipfile.ZipFile(zpath)
            with lock:
                opened.append(z)
        try:
            return rel, extract_entry(z, entry, dst, rel, max_side), None
        except Exception as e:  # noqa: BLE001
            return rel, None, f"{type(e).__name__}: {e}"

    try:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for n, (rel, r, err) in enumerate(ex.map(job, items), 1):
                if n % 25 == 0:
                    print(f"Instalando: {n}/{len(items)}")
                if err:
                    res["errores"].append((rel, err))
                    continue
                res["escritos"].append(rel)
                res["tam"] += r["tam"]
                if r["red"]:
                    res["reducidas"] += 1
                    res["ahorro"] += r["orig"] - r["tam"]
    finally:
        for z in opened:
            z.close()
    return res



class InstallationTransactionError(RuntimeError):
    """La instalación falló; indica si la reversión pudo completarse."""


def _installation_manifest_path(installation_id):
    try:
        normalized = uuid.UUID(str(installation_id)).hex
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("Identificador de instalación no válido.") from exc
    return INSTALLATIONS / normalized / "manifest.json"


def _load_installation_manifest(installation_id):
    path = _installation_manifest_path(installation_id)
    if not path.is_file():
        raise FileNotFoundError(f"No se encontró el manifiesto de instalación: {installation_id}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != 1 or data.get("id") != path.parent.name:
        raise ValueError("El manifiesto de instalación tiene una versión o identidad no válida.")
    return path, data


def _save_installation_manifest(path, data):
    data["updated_at"] = datetime.now().isoformat(timespec="seconds")
    _atomic_write_json(path, data)


def _validated_install_target(lib, rel):
    parts = _zip_safe_parts(rel)
    if not parts or len(parts) < 2:
        raise InstallationTransactionError(
            f"La ruta de destino debe contener al menos una carpeta y un archivo: {rel!r}."
        )
    normalized = "/".join(parts)
    dst = target(lib, normalized)
    if dst is None:
        raise InstallationTransactionError(f"La ruta sale de la biblioteca: {rel!r}.")

    root = Path(lib).resolve()
    current = root
    for part in parts:
        current = current / part
        junction_check = getattr(current, "is_junction", None)
        if current.is_symlink() or (junction_check and junction_check()):
            raise InstallationTransactionError(
                f"La ruta contiene un enlace o punto de reanálisis y no se modificará: {rel!r}."
            )
    return normalized, dst


def _zip_member_sha256(archive, info):
    digest = hashlib.sha256()
    size = 0
    with archive.open(info, "r") as stream:
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            digest.update(chunk)
    if size != info.file_size:
        raise InstallationTransactionError(
            f"El tamaño leído de {info.filename!r} no coincide con el índice ZIP."
        )
    return size, digest.hexdigest()


def _commit_install_temp(tmp, dst):
    """Publica un archivo temporal en su destino mediante sustitución atómica."""
    os.replace(lp(tmp), lp(dst))

def _write_zip_member_temp(archive, info, dst, rel, max_side, installation_id, source_size, source_hash):
    """Escribe y verifica un temporal junto al destino; todavía no lo publica."""
    tmp = dst.with_name(dst.name + ".dazmgr-" + installation_id + ".tmp")
    data, reduction = None, None
    if max_side and is_texture(rel) and have_pillow():
        try:
            original = archive.read(info)
            if len(original) != source_size or hashlib.sha256(original).hexdigest() != source_hash:
                raise InstallationTransactionError(
                    f"El contenido de origen cambió durante la instalación: {rel!r}."
                )
            reduced = reduce_image(original, os.path.splitext(rel)[1], max_side)
            if reduced and len(reduced[0]) < len(original):
                data, reduction = reduced[0], (*reduced[1], *reduced[2])
        except InstallationTransactionError:
            raise
        except Exception:  # noqa: BLE001
            data, reduction = None, None

    try:
        with open(lp(tmp), "xb") as output:
            if data is not None:
                output.write(data)
            else:
                with archive.open(info, "r") as source:
                    shutil.copyfileobj(source, output, 1024 * 1024)
            output.flush()
            os.fsync(output.fileno())
        installed_size, installed_hash = _sha256_file(tmp)
        if reduction is None and (installed_size, installed_hash) != (source_size, source_hash):
            raise InstallationTransactionError(
                f"La copia temporal no coincide con el archivo ZIP: {rel!r}."
            )
        return tmp, installed_size, installed_hash, info.file_size, reduction
    except Exception:
        try:
            os.remove(lp(tmp))
        except OSError:
            pass
        raise


def _remove_product_record_for_installation(installation_id):
    for name, data in load_products().items():
        if data.get("instalacion_id") != installation_id:
            continue
        path = data.get("_path")
        if path and path.is_file():
            current = json.loads(path.read_text(encoding="utf-8"))
            if current.get("instalacion_id") == installation_id:
                path.unlink()
        return name
    return None


def _rollback_installation_data(lib, manifest_path, manifest, remove_product_record=False):
    """Revierte solo escrituras que todavía coinciden con el hash registrado."""
    products = load_products()
    current_install_id = manifest["id"]
    current_product = next(
        (name for name, data in products.items()
         if data.get("instalacion_id") == current_install_id),
        None,
    )
    current_product_data = products.get(current_product) if current_product else None
    accepted_product = bool(
        current_product_data and current_product_data.get("estado") == "conservado"
    )
    shared_owners = {}
    for name, data in products.items():
        if name == current_product:
            continue
        for rel in data.get("archivos", []):
            shared_owners.setdefault(rel.casefold(), []).append(name)

    result = {"restaurados": [], "eliminados": [], "compartidos": [], "conflictos": []}
    entries = manifest.get("files", [])
    for item in reversed(entries):
        state = item.get("status")
        if state not in ("committing", "installed", "replaced"):
            continue

        rel = item.get("rel")
        if not rel:
            result["conflictos"].append("(entrada sin ruta)")
            continue
        owners = shared_owners.get(rel.casefold(), [])
        if owners:
            item["status"] = "shared_preserved"
            item["shared_with"] = sorted(owners)
            result["compartidos"].append((rel, sorted(owners)))
            _save_installation_manifest(manifest_path, manifest)
            continue

        try:
            _normal_rel, dst = _validated_install_target(lib, rel)
            installed_hash = item.get("installed_sha256")
            original = item.get("original") or {}
            backup_rel = original.get("backup")
            backup = None
            if backup_rel:
                safe_backup_parts = _zip_safe_parts(backup_rel)
                if not safe_backup_parts:
                    raise InstallationTransactionError(
                        f"Ruta de respaldo inválida para {rel!r}."
                    )
                backup = manifest_path.parent.joinpath("backups", *safe_backup_parts)
                if not backup.is_file():
                    raise InstallationTransactionError(
                        f"No se encuentra el respaldo original de {rel!r}."
                    )
                backup_size, backup_hash = _sha256_file(backup)
                if (
                    backup_size != original.get("size")
                    or backup_hash != original.get("sha256")
                ):
                    raise InstallationTransactionError(
                        f"El respaldo de {rel!r} no supera la verificación de integridad."
                    )

            exists = dst.exists()
            current_hash = None
            if exists:
                if not dst.is_file():
                    raise InstallationTransactionError(
                        f"El destino dejó de ser un archivo regular: {rel!r}."
                    )
                current_size, current_hash = _sha256_file(dst)

            if state == "committing" and backup and current_hash == original.get("sha256"):
                item["status"] = "rolled_back"
                _save_installation_manifest(manifest_path, manifest)
                continue

            if exists and current_hash != installed_hash:
                raise InstallationTransactionError(
                    f"{rel}: el archivo fue modificado externamente; se conservó sin cambios."
                )

            if backup:
                dst.parent.mkdir(parents=True, exist_ok=True)
                restore_tmp = dst.with_name(
                    dst.name + ".dazmgr-restore-" + current_install_id + ".tmp"
                )
                try:
                    shutil.copy2(lp(backup), lp(restore_tmp))
                    restore_size, restore_hash = _sha256_file(restore_tmp)
                    if (
                        restore_size != original.get("size")
                        or restore_hash != original.get("sha256")
                    ):
                        raise InstallationTransactionError(
                            f"No se pudo verificar la copia temporal de {rel!r}."
                        )
                    os.replace(lp(restore_tmp), lp(dst))
                finally:
                    try:
                        os.remove(lp(restore_tmp))
                    except OSError:
                        pass
                final_size, final_hash = _sha256_file(dst)
                if (
                    final_size != original.get("size")
                    or final_hash != original.get("sha256")
                ):
                    raise InstallationTransactionError(
                        f"La restauración de {rel!r} no superó la verificación final."
                    )
                result["restaurados"].append(rel)
            elif exists:
                os.remove(lp(dst))
                result["eliminados"].append(rel)
            else:
                # El archivo nuevo ya no existe; o el destino fue retirado antes de commit.
                if state == "installed":
                    result["eliminados"].append(rel)

            item["status"] = "rolled_back"
            _save_installation_manifest(manifest_path, manifest)
        except Exception as exc:  # noqa: BLE001
            result["conflictos"].append(f"{rel}: {type(exc).__name__}: {exc}")
            _save_installation_manifest(manifest_path, manifest)

    # Solo se limpian directorios creados por esta operación y que sigan vacíos.
    for rel_dir in sorted(
        manifest.get("created_dirs", []),
        key=lambda value: value.count("/"),
        reverse=True,
    ):
        parts = _zip_safe_parts(rel_dir)
        if not parts:
            continue
        folder = Path(lib).resolve().joinpath(*parts)
        try:
            folder.rmdir()
        except OSError:
            pass

    if result["conflictos"]:
        manifest["status"] = "rollback_incomplete"
    else:
        # Si el usuario ya había conservado el producto, BASE debe reflejar
        # los originales restaurados y dejar de registrar los archivos nuevos.
        if remove_product_record and accepted_product:
            baseline = load_baseline()
            if baseline is not None:
                updated_baseline = dict(baseline)
                for item in entries:
                    if item.get("status") != "rolled_back":
                        continue
                    rel = item["rel"]
                    original = item.get("original") or {}
                    if original.get("backup"):
                        dst = target(lib, rel)
                        if dst and dst.is_file():
                            stat_result = os.stat(lp(dst))
                            updated_baseline[rel.casefold()] = (
                                rel, stat_result.st_size, stat_result.st_mtime_ns
                            )
                    else:
                        updated_baseline.pop(rel.casefold(), None)
                save_baseline(updated_baseline)
        manifest["status"] = "rolled_back"
        if remove_product_record:
            _remove_product_record_for_installation(current_install_id)
    manifest["rollback"] = result
    _save_installation_manifest(manifest_path, manifest)
    return result


def rollback_installation(lib, installation_id, remove_product_record=False):
    """Restaura los originales y retira los archivos propios aún intactos."""
    manifest_path, manifest = _load_installation_manifest(installation_id)
    if manifest.get("status") == "rolled_back":
        if remove_product_record:
            _remove_product_record_for_installation(manifest["id"])
        return manifest.get("rollback") or {
            "restaurados": [], "eliminados": [], "compartidos": [], "conflictos": []
        }
    return _rollback_installation_data(
        lib, manifest_path, manifest, remove_product_record=remove_product_record
    )


def install_package_transaction(
    lib, zpath, items, product_name, origin, extra=None, overwrite=False, max_side=None
):
    """Instala un ZIP como operación reversible con respaldo selectivo y diario.

    items: iterable de (ruta_relativa, entrada_zip, estado_vista_previa).
    La BASE no se modifica aquí: solo se actualiza al aceptar el producto.
    """
    ensure_dirs()
    installation_id = uuid.uuid4().hex
    transaction_dir = INSTALLATIONS / installation_id
    manifest_path = transaction_dir / "manifest.json"
    transaction_dir.mkdir(parents=True, exist_ok=False)

    manifest = {
        "schema": 1,
        "id": installation_id,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "status": "preparing",
        "zip": str(Path(zpath).resolve()),
        "zip_nombre": Path(zpath).name,
        "zip_sha256": None,
        "product_name": product_name,
        "origin": origin,
        "metadata": extra or {},
        "files": [],
        "created_dirs": [],
    }

    saved_product_name = None
    try:
        manifest["zip_sha256"] = _sha256_file(zpath)[1]
        records, seen_rel, seen_entry = [], set(), set()
        with zipfile.ZipFile(zpath, "r") as archive:
            infos = archive.infolist()
            by_name = {}
            for info in infos:
                by_name.setdefault(info.filename, []).append(info)

            for raw_item in items:
                if isinstance(raw_item, dict):
                    rel, entry, planned = (
                        raw_item.get("rel"), raw_item.get("entry"), raw_item.get("state")
                    )
                else:
                    rel, entry, planned = raw_item
                normalized, dst = _validated_install_target(lib, rel)
                key = normalized.casefold()
                if key in seen_rel:
                    raise InstallationTransactionError(
                        f"El plan contiene destinos duplicados: {normalized!r}."
                    )
                seen_rel.add(key)
                if entry in seen_entry:
                    raise InstallationTransactionError(
                        f"El plan referencia dos veces la entrada ZIP {entry!r}."
                    )
                seen_entry.add(entry)
                if planned not in ("new", "diff", "same"):
                    raise InstallationTransactionError(
                        f"Estado de vista previa no válido para {normalized!r}: {planned!r}."
                    )
                matches = by_name.get(entry, [])
                if len(matches) != 1 or matches[0].is_dir():
                    raise InstallationTransactionError(
                        f"La entrada {entry!r} no existe de forma única en el ZIP."
                    )
                info = matches[0]
                _zip_parts = _zip_safe_parts(_zip_fix_name(info))
                if not _zip_parts:
                    raise InstallationTransactionError(
                        f"La ruta de origen dentro del ZIP no es segura: {entry!r}."
                    )
                source_size, source_hash = _zip_member_sha256(archive, info)
                record = {
                    "rel": normalized,
                    "entry": entry,
                    "planned": planned,
                    "status": "planned",
                    "source_size": source_size,
                    "source_sha256": source_hash,
                    "original": None,
                    "installed_size": None,
                    "installed_sha256": None,
                    "reduction": None,
                }

                exists = dst.exists()
                if exists and not dst.is_file():
                    raise InstallationTransactionError(
                        f"El destino existe pero no es un archivo regular: {normalized!r}."
                    )
                current = _sha256_file(dst) if exists else None

                if planned == "same" and exists:
                    record["status"] = "identical"
                    record["current_size"], record["current_sha256"] = current
                elif exists and current == (source_size, source_hash):
                    record["status"] = "identical"
                    record["current_size"], record["current_sha256"] = current
                elif planned == "diff" and not overwrite and exists:
                    record["status"] = "omitted"
                    record["current_size"], record["current_sha256"] = current
                elif exists and planned == "new":
                    raise InstallationTransactionError(
                        f"{normalized}: apareció un archivo diferente después del análisis. "
                        "Vuelve a analizar el ZIP antes de instalar."
                    )
                elif exists and planned == "diff" and not overwrite:
                    record["status"] = "omitted"
                    record["current_size"], record["current_sha256"] = current
                elif exists:
                    if planned not in ("diff", "same"):
                        raise InstallationTransactionError(
                            f"{normalized}: el destino cambió desde el análisis y no fue autorizado "
                            "para sobrescritura."
                        )
                    record["status"] = "replacement_pending"
                    record["original"] = {
                        "size": current[0],
                        "sha256": current[1],
                        "backup": normalized,
                    }
                else:
                    record["status"] = "installed"
                records.append(record)

            manifest["files"] = records
            manifest["status"] = "backing_up"
            _save_installation_manifest(manifest_path, manifest)

            # Fase 1: todos los respaldos selectivos deben quedar verificados.
            for record in records:
                if record["status"] != "replacement_pending":
                    continue
                normalized, dst = _validated_install_target(lib, record["rel"])
                original = record["original"]
                backup = transaction_dir / "backups" / Path(*normalized.split("/"))
                backup.parent.mkdir(parents=True, exist_ok=True)
                before = _sha256_file(dst)
                if before != (original["size"], original["sha256"]):
                    raise InstallationTransactionError(
                        f"{normalized}: cambió antes de crear el respaldo."
                    )
                shutil.copy2(lp(dst), lp(backup))
                backup_size, backup_hash = _sha256_file(backup)
                after = _sha256_file(dst)
                if (
                    (backup_size, backup_hash) != before
                    or after != before
                ):
                    raise InstallationTransactionError(
                        f"No se pudo crear y verificar el respaldo de {normalized!r}."
                    )
                record["original"]["backup"] = normalized
                record["status"] = "backed_up"
                _save_installation_manifest(manifest_path, manifest)

            # No se escribe en la biblioteca hasta que todos los respaldos estén listos.
            manifest["status"] = "installing"
            _save_installation_manifest(manifest_path, manifest)
            for record in records:
                if record["status"] not in ("installed", "backed_up", "replaced"):
                    continue
                normalized, dst = _validated_install_target(lib, record["rel"])
                original = record.get("original") or {}
                if original:
                    if not dst.is_file() or _sha256_file(dst) != (
                        original.get("size"), original.get("sha256")
                    ):
                        raise InstallationTransactionError(
                            f"{normalized}: el original cambió después del respaldo; se aborta."
                        )
                elif dst.exists():
                    raise InstallationTransactionError(
                        f"{normalized}: apareció un destino nuevo durante la instalación."
                    )

                # Registrar las carpetas que esta operación tendría que crear.
                root = Path(lib).resolve()
                missing_dirs = []
                parent = dst.parent
                while parent != root and not parent.exists():
                    missing_dirs.append(parent)
                    parent = parent.parent
                for folder in reversed(missing_dirs):
                    relative_dir = folder.relative_to(root).as_posix()
                    if relative_dir not in manifest["created_dirs"]:
                        manifest["created_dirs"].append(relative_dir)
                if missing_dirs:
                    _save_installation_manifest(manifest_path, manifest)
                dst.parent.mkdir(parents=True, exist_ok=True)

                info = by_name[record["entry"]][0]
                tmp, installed_size, installed_hash, original_size, reduction = (
                    _write_zip_member_temp(
                        archive,
                        info,
                        dst,
                        normalized,
                        max_side,
                        installation_id,
                        record["source_size"],
                        record["source_sha256"],
                    )
                )
                was_replaced = bool(original)
                record["installed_size"] = installed_size
                record["installed_sha256"] = installed_hash
                record["reduction"] = list(reduction) if reduction else None
                record["status"] = "committing"
                _save_installation_manifest(manifest_path, manifest)
                try:
                    _commit_install_temp(tmp, dst)
                finally:
                    try:
                        os.remove(lp(tmp))
                    except OSError:
                        pass
                if _sha256_file(dst) != (installed_size, installed_hash):
                    raise InstallationTransactionError(
                        f"La verificación del archivo instalado falló: {normalized!r}."
                    )
                record["status"] = "replaced" if was_replaced else "installed"
                _save_installation_manifest(manifest_path, manifest)

        owned = [
            record["rel"] for record in records
            if record["status"] in ("installed", "replaced")
        ]
        identical = [
            record["rel"] for record in records if record["status"] == "identical"
        ]
        omitted = [
            record["rel"] for record in records if record["status"] == "omitted"
        ]
        written_records = [
            record for record in records if record["status"] in ("installed", "replaced")
        ]
        if not owned:
            manifest["status"] = "no_changes"
            _save_installation_manifest(manifest_path, manifest)
            return {
                "instalacion_id": installation_id,
                "nombre": None,
                "escritos": [],
                "identicos": identical,
                "omitidos": omitted,
                "reemplazados": [],
                "errores": [],
                "reducidas": 0,
                "ahorro": 0,
                "tam": 0,
                "manifest": str(manifest_path),
            }

        reduced_records = [record for record in written_records if record.get("reduction")]
        original_bytes = sum(record["source_size"] for record in reduced_records)
        installed_bytes = sum(record["installed_size"] for record in reduced_records)
        saved_bytes = max(0, original_bytes - installed_bytes)
        result_extra = dict(extra or {})
        result_extra.update({
            "instalacion_id": installation_id,
            "identicos": identical,
            "omitidos": omitted,
            "estado": "prueba",
            "tamano": sum(record["installed_size"] for record in written_records),
            "archivo_hashes": {
                record["rel"]: {
                    "sha256": record["installed_sha256"],
                    "tamano": record["installed_size"],
                }
                for record in written_records
            },
        })
        if reduced_records:
            result_extra["texturas"] = {
                "max": max_side,
                "reducidas": len(reduced_records),
                "ahorro": saved_bytes,
            }
        saved_product_name = save_product(product_name, owned, origin, result_extra)
        manifest["product_name"] = saved_product_name
        manifest["status"] = "prueba"
        _save_installation_manifest(manifest_path, manifest)

        return {
            "instalacion_id": installation_id,
            "nombre": saved_product_name,
            "escritos": owned,
            "identicos": identical,
            "omitidos": omitted,
            "reemplazados": [
                record["rel"] for record in written_records if record["status"] == "replaced"
            ],
            "errores": [],
            "reducidas": len(reduced_records),
            "ahorro": saved_bytes,
            "tam": sum(record["installed_size"] for record in written_records),
            "manifest": str(manifest_path),
        }
    except Exception as exc:  # noqa: BLE001
        rollback_note = ""
        try:
            if manifest_path.is_file():
                path, saved_manifest = _load_installation_manifest(installation_id)
                rollback = _rollback_installation_data(
                    lib, path, saved_manifest, remove_product_record=True
                )
                if rollback["conflictos"]:
                    rollback_note = (
                        " La reversión no pudo completarse en todos los archivos; "
                        "se conservaron los que tenían cambios externos: "
                        + "; ".join(rollback["conflictos"][:3])
                    )
                else:
                    rollback_note = " Los cambios de esta operación fueron revertidos."
            else:
                shutil.rmtree(lp(transaction_dir), ignore_errors=True)
        except Exception as rollback_exc:  # noqa: BLE001
            rollback_note = (
                " No se pudo completar la reversión automática: "
                f"{type(rollback_exc).__name__}: {rollback_exc}"
            )
        raise InstallationTransactionError(
            f"{type(exc).__name__}: {exc}.{rollback_note} "
            f"Identificador de operación: {installation_id}."
        ) from exc


def accept_product(lib, product_name):
    """Confirma un producto en prueba y solo entonces actualiza BASE."""
    products = load_products()
    data = products.get(product_name)
    if data is None:
        raise KeyError(f"No existe el producto registrado: {product_name}")
    if data.get("estado") == "conservado":
        return False

    installation_id = data.get("instalacion_id")
    manifest_path, manifest = (None, None)
    if installation_id:
        manifest_path, manifest = _load_installation_manifest(installation_id)
        if manifest.get("status") not in ("prueba", "accepting", "conservado"):
            raise InstallationTransactionError(
                f"El estado de la instalación no permite conservar el producto: "
                f"{manifest.get('status')}."
            )
        manifest["status"] = "accepting"
        _save_installation_manifest(manifest_path, manifest)

    baseline = load_baseline()
    if baseline is not None:
        updated = dict(baseline)
        for rel in data.get("archivos", []):
            dst = target(lib, rel)
            if not dst or not dst.is_file():
                continue
            stat_result = os.stat(lp(dst))
            updated[rel.casefold()] = (rel, stat_result.st_size, stat_result.st_mtime_ns)
        save_baseline(updated)

    accepted_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    update_product(product_name, estado="conservado", conservado=accepted_at)
    if manifest_path is not None:
        manifest["status"] = "conservado"
        manifest["conservado"] = accepted_at
        _save_installation_manifest(manifest_path, manifest)
    return True


def zip_texture_dims(zpath, entries):
    """[(rel, ancho, alto, tamaño)] de las texturas de un ZIP (solo lee cabeceras)."""
    out = []
    if not have_pillow():
        return out
    with zipfile.ZipFile(zpath) as z:
        for e in entries:
            if not is_texture(e["rel"]):
                continue
            try:
                with z.open(e["entry"]) as s:
                    # La mayoría de los formatos revela sus dimensiones al inicio.
                    # Leemos primero 64 KiB y solo ampliamos hasta 256 KiB si hace falta.
                    head = s.read(65536)
                    sz = image_size(head)
                    if sz is None:
                        head += s.read(196608)
                        sz = image_size(head)
            except Exception:  # noqa: BLE001
                continue
            if sz:
                out.append((e["rel"], sz[0], sz[1], e["size"]))
    return out


def estimate_reduction(dims, max_side):
    """-> (n_texturas_a_reducir, bytes_actuales_de_esas, bytes_estimados_después)"""
    n = old = new = 0
    for _r, w, h, tam in dims:
        if max(w, h) > max_side:
            k = max_side / max(w, h)
            n, old = n + 1, old + tam
            new += int(tam * (round(w * k) * round(h * k)) / (w * h))
    return n, old, new


def scan_textures(lib, max_side, only=None):
    """Texturas de Runtime/Textures (o de la lista `only`) que superan max_side.
    -> {"total": n, "grandes": [{rel, w, h, tam, nuevo}] de mayor a menor}"""
    top = str(lib)
    if only is None:
        rels = []
        for root, _d, files in os.walk(os.path.join(top, "Runtime", "Textures")):
            for f in files:
                rels.append(os.path.relpath(os.path.join(root, f), top).replace("\\", "/"))
    else:
        rels = list(only)
    rels = [r for r in rels if is_texture(r)]
    big = []
    for n, rel in enumerate(rels, 1):
        if n % 500 == 0:
            print(f"Escaneando texturas: {n}/{len(rels)}")
        p = target(lib, rel)
        try:
            with open(lp(p), "rb") as f:
                sz = image_size(f.read(262144))
            tam = os.path.getsize(lp(p))
        except OSError:
            continue
        if sz and max(sz) > max_side:
            _n, _o, nuevo = estimate_reduction([(rel, sz[0], sz[1], tam)], max_side)
            big.append({"rel": rel, "w": sz[0], "h": sz[1], "tam": tam, "nuevo": nuevo})
    big.sort(key=lambda b: -b["tam"])
    return {"total": len(rels), "grandes": big}


def sync_installation_hashes(lib, rels):
    """Registra transformaciones hechas por la propia aplicación en el diario."""
    wanted = {str(rel).casefold() for rel in rels}
    if not wanted:
        return

    for name, product in load_products().items():
        installation_id = product.get("instalacion_id")
        if not installation_id:
            continue
        try:
            manifest_path, manifest = _load_installation_manifest(installation_id)
        except (OSError, ValueError, json.JSONDecodeError):
            continue

        changed = False
        hashes = dict(product.get("archivo_hashes") or {})
        for item in manifest.get("files", []):
            rel = item.get("rel")
            if not rel or rel.casefold() not in wanted:
                continue
            if item.get("status") not in ("installed", "replaced"):
                continue
            dst = target(lib, rel)
            if not dst or not dst.is_file():
                continue
            size, digest = _sha256_file(dst)
            item["installed_size"] = size
            item["installed_sha256"] = digest
            hashes[rel] = {"sha256": digest, "tamano": size}
            changed = True

        if changed:
            _save_installation_manifest(manifest_path, manifest)
            update_product(name, archivo_hashes=hashes)


def refresh_baseline(lib, rels):
    """Actualiza BASE solo para productos que ya fueron aceptados."""
    base = load_baseline()
    if base is None:
        return
    accepted = set()
    for product in load_products().values():
        if product.get("estado") == "prueba":
            continue
        accepted.update(rel.casefold() for rel in product.get("archivos", []))

    changed = False
    for rel in rels:
        if str(rel).casefold() not in accepted:
            continue
        try:
            st = os.stat(lp(target(lib, rel)))
        except (OSError, TypeError):
            continue
        base[rel.casefold()] = (rel, st.st_size, st.st_mtime_ns)
        changed = True
    if changed:
        save_baseline(base)

def compress_textures(lib, rels, max_side, cancel=None, workers=3):
    """Reduce esas texturas en su sitio (sin respaldo).
    -> {"hechas", "ahorro", "cambios": {rel: bytes_ahorrados}, "errores", "cancelado"}"""
    out = {"hechas": 0, "ahorro": 0, "cambios": {}, "errores": [], "cancelado": False}

    def job(rel):
        if cancel is not None and cancel.is_set():
            return rel, None, "cancelado"
        p = target(lib, rel)
        tmp = str(p) + ".dazmgr.tmp"
        try:
            with open(lp(p), "rb") as f:
                data = f.read()
            r = reduce_image(data, os.path.splitext(rel)[1], max_side)
            if not r or len(r[0]) >= len(data):
                return rel, 0, None
            with open(lp(tmp), "wb") as o:
                o.write(r[0])
            os.replace(lp(tmp), lp(p))
            return rel, len(data) - len(r[0]), None
        except Exception as e:  # noqa: BLE001
            try:
                os.remove(lp(tmp))
            except OSError:
                pass
            return rel, None, f"{type(e).__name__}: {e}"

    with ThreadPoolExecutor(max_workers=workers) as ex:
        for n, (rel, saved, err) in enumerate(ex.map(job, rels), 1):
            if n % 10 == 0:
                print(f"Reduciendo texturas: {n}/{len(rels)}")
            if err == "cancelado":
                out["cancelado"] = True
            elif err:
                out["errores"].append((rel, err))
            elif saved:
                out["hechas"] += 1
                out["ahorro"] += saved
                out["cambios"][rel] = saved
    sync_installation_hashes(lib, list(out["cambios"]))
    refresh_baseline(lib, list(out["cambios"]))
    mark_textures(out["cambios"], max_side)
    return out


def mark_textures(cambios, max_side):
    """Anota en cada producto cuántas texturas suyas se redujeron y cuánto se ahorró."""
    for name, d in load_products().items():
        own = {f.lower() for f in d["archivos"]}
        mine = [s for r, s in cambios.items() if r.lower() in own]
        if mine:
            old = d.get("texturas") or {}
            update_product(name, texturas={"max": max_side,
                                           "reducidas": old.get("reducidas", 0) + len(mine),
                                           "ahorro": old.get("ahorro", 0) + sum(mine)})


def restore_textures(lib, product):
    """Vuelve a extraer del ZIP original las texturas de un producto.
    -> None si el ZIP ya no está; si no, (restauradas, errores)"""
    zp = product.get("zip")
    if not zp or not os.path.isfile(zp):
        return None
    own = {f.lower() for f in product["archivos"]}
    done, errs = [], []
    with zipfile.ZipFile(zp) as z:
        for e in zip_entries(zp):
            rel = e["rel"]
            if rel.lower() in own and is_texture(rel):
                try:
                    extract_entry(z, e["entry"], target(lib, rel), rel, None)
                    done.append(rel)
                except Exception as ex:  # noqa: BLE001
                    errs.append((rel, str(ex)))
    sync_installation_hashes(lib, done)
    refresh_baseline(lib, done)
    update_product(product["nombre"], texturas=None)
    return len(done), errs


# ----------------------------------------------------------------------- main
MENU = """
==================== Daz Asset Manager ====================
 1. Crear / actualizar BASE (foto de lo que quiero conservar)
 2. Detectar instalación nueva (comparar con la base)
 3. Desinstalar desde el ZIP original
 4. Ver productos registrados
 5. Desinstalar un producto registrado
 6. Cuarentena (restaurar o eliminar definitivamente)
 0. Salir
"""


def main():
    ensure_dirs()
    lib = get_library()
    if lib.resolve() in [APP_DIR, *APP_DIR.parents]:
        print("ERROR: este script está dentro de tu librería. Muévelo a otra carpeta.")
        return
    print(f"Librería: {lib}")
    while True:
        print(MENU)
        op = input("Opción: ").strip()
        print()
        if op == "1":
            action_base(lib)
        elif op == "2":
            action_detect(lib)
        elif op == "3":
            action_zip(lib)
        elif op == "4":
            action_list()
        elif op == "5":
            action_uninstall_registered(lib)
        elif op == "6":
            action_quarantine(lib)
        elif op == "0":
            break
        else:
            print("Opción no válida.")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nSaliendo.")
        sys.exit(0)
