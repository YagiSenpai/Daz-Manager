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
    for d in (DATA_DIR, PRODUCTS, QUARANTINE):
        d.mkdir(parents=True, exist_ok=True)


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
    BASELINE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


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
    (PRODUCTS / (safe_name(name) + ".json")).write_text(
        json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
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


def zip_scan(zpath):
    """-> (entradas, ignorados). Entrada: {rel, entry, size, crc}.
    Si el ZIP trae una carpeta Content, solo cuenta lo que hay dentro de ella
    (así no se cuelan carpetas de documentación en tu librería)."""
    with zipfile.ZipFile(zpath) as z:
        infos = [i for i in z.infolist() if not i.filename.endswith("/")]
    items = []
    for i in infos:
        parts = [p for p in _zip_fix_name(i).split("/") if p not in ("", ".")]
        idx = next((k for k, p in enumerate(parts[:2]) if p.lower() == "content"), None)
        items.append((i, parts, idx))
    has_content = any(idx is not None for _i, _p, idx in items)
    out, skipped = [], []
    for i, parts, idx in items:
        if has_content:
            parts = parts[idx + 1:] if idx is not None else []
        ok = (len(parts) >= 2 and ".." not in parts and ":" not in parts[0]
              and parts[-1].lower() not in ZIP_IGNORE)
        if ok:
            out.append({"rel": "/".join(parts), "entry": i.filename,
                        "size": i.file_size, "crc": i.CRC})
        else:
            skipped.append(i.filename)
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
    except zipfile.BadZipFile:
        print("El ZIP está dañado o no es un ZIP válido.")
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
    """Nombre comercial (Supplement.dsx), número de producto (IM00046669-01) y GlobalID."""
    name = Path(zpath).name
    meta = {"zip": str(zpath), "zip_nombre": name, "nombre": None,
            "global_id": None, "producto_id": None, "parte": None}
    m = re.search(r"IM0*(\d+)-(\d+)", name, re.I)
    if m:
        meta["producto_id"], meta["parte"] = m.group(1), int(m.group(2))
    try:
        with zipfile.ZipFile(zpath) as z:
            for i in z.infolist():
                base = i.filename.replace("\\", "/").rsplit("/", 1)[-1].lower()
                if base not in ("supplement.dsx", "manifest.dsx") or i.file_size > 5_000_000:
                    continue
                txt = z.read(i.filename).decode("utf-8", "replace")
                if base == "supplement.dsx" and not meta["nombre"]:
                    mm = re.search(r'<ProductName\s+VALUE="([^"]*)"', txt)
                    if mm:
                        meta["nombre"] = html.unescape(mm.group(1)).strip() or None
                elif base == "manifest.dsx" and not meta["global_id"]:
                    mm = re.search(r'<GlobalID\s+VALUE="([^"]*)"', txt)
                    if mm:
                        meta["global_id"] = mm.group(1)
    except (zipfile.BadZipFile, OSError, KeyError):
        pass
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
    path.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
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


def refresh_baseline(lib, rels):
    base = load_baseline()
    if base is None:
        return
    for rel in rels:
        try:
            st = os.stat(lp(target(lib, rel)))
        except (OSError, TypeError):
            continue
        base[rel.lower()] = (rel, st.st_size, st.st_mtime_ns)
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
