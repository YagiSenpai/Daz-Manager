#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daz - Reiniciar librería
========================
Para empezar de cero sin perder la pista de lo que tenías.

  1) LISTADO: lee Runtime/Support/*.dsx (el "recibo" que Daz deja por cada producto
     instalado con DIM/Store) y escribe un listado con el nombre de cada producto,
     su número y un enlace de búsqueda en daz3d.com. También da "pistas" de carpetas
     de texturas que no coinciden con ningún producto identificado.
  2) REINICIO (solo con --reiniciar y confirmación escrita): MUEVE todo el contenido
     de la librería a una carpeta de respaldo junto a ella (no borra nada) y vuelve
     a crear las carpetas base vacías.

Uso (en una ventana de CMD, en la carpeta del script):
  python daz_reiniciar_libreria.py                  -> solo genera el listado
  python daz_reiniciar_libreria.py --reiniciar      -> listado + reinicio
  python daz_reiniciar_libreria.py --lib "C:\\ruta"  -> otra librería

Si no pasas --lib, usa la de daz_manager_datos/config.json (la del Daz Asset Manager).
Solo usa la librería estándar de Python. No lo pongas dentro de la librería.
"""
import argparse
import csv
import html
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

try:
    sys.stdout.reconfigure(errors="replace")
except Exception:  # noqa: BLE001
    pass

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "daz_manager_datos"
DEFAULT_LIB = r"C:\Users\Public\Documents\My DAZ 3D Library"
IS_WIN = os.name == "nt"
SEARCH_URL = "https://www.daz3d.com/catalogsearch/result/?q="
DAZ_FOLDERS = {"data", "runtime", "people", "props", "scenes", "environments",
               "wardrobe", "animals", "architecture", "vehicles", "documentation"}


def lp(p):
    """Ruta extendida de Windows (permite más de 260 caracteres)."""
    p = os.path.abspath(str(p))
    if IS_WIN and not p.startswith("\\\\?\\"):
        return "\\\\?\\UNC\\" + p[2:] if p.startswith("\\\\") else "\\\\?\\" + p
    return p


def stamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


# ------------------------------------------------------------------ librería
def get_library(arg):
    cand = arg
    if not cand:
        try:
            cand = json.loads((DATA_DIR / "config.json").read_text(encoding="utf-8")).get("library")
        except (OSError, ValueError):
            cand = None
    cand = cand or DEFAULT_LIB
    p = Path(cand.strip().strip('"'))
    if not p.is_dir():
        sys.exit(f"ERROR: la librería no existe: {p}\nUsa --lib \"RUTA\".")
    return p


def check_library(lib):
    r = lib.resolve()
    if r in [APP_DIR, *APP_DIR.parents]:
        sys.exit("ERROR: este script está dentro de tu librería. Muévelo a otra carpeta.")
    if len(r.parts) <= 2:
        sys.exit(f"ERROR: «{r}» parece la raíz de un disco, no una librería. Me niego a seguir.")
    names = {n.lower() for n in os.listdir(lp(r))}
    if not names & DAZ_FOLDERS:
        sys.exit("ERROR: esa carpeta no parece una librería de Daz (no veo data, Runtime, People...).")
    return r


def daz_running():
    if not IS_WIN:
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq DAZStudio.exe", "/NH"],
                             capture_output=True, text=True, timeout=6,
                             creationflags=0x08000000).stdout
        return "dazstudio.exe" in out.lower()
    except Exception:  # noqa: BLE001
        return False


# ------------------------------------------------------------------ listado
def read_text(path):
    with open(lp(path), "rb") as f:
        raw = f.read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    return raw.decode("utf-8-sig", "replace")


def attr(tag, txt):
    m = re.search(r'<%s\s+VALUE="([^"]*)"' % tag, txt)
    return html.unescape(m.group(1)).strip() if m else ""


def read_dsx(path):
    txt = read_text(path)
    stem = Path(path).stem
    name, pid, store = attr("Product", txt), attr("ProductToken", txt), attr("StoreID", txt)
    m = re.match(r"^(.*?)_(\d+)_(.+)$", stem)        # DAZ_3D_46669_Nombre_del_producto
    if m:
        store = store or m.group(1).replace("_", " ")
        pid = pid or m.group(2)
        name = name or m.group(3).replace("_", " ")
    artists = sorted({html.unescape(a).strip() for a in re.findall(r'<Artist\s+VALUE="([^"]*)"', txt)})
    return {"nombre": name or stem, "id": pid, "store": store,
            "global_id": attr("GlobalID", txt), "artistas": artists,
            "assets": len(re.findall(r"<Asset\s+VALUE=", txt))}


def inventory(lib):
    sup = lib / "Runtime" / "Support"
    found = {}
    if sup.is_dir():
        for fn in sorted(os.listdir(lp(sup))):
            if not fn.lower().endswith(".dsx"):
                continue
            try:
                d = read_dsx(sup / fn)
            except OSError:
                continue
            key = (d["id"], d["nombre"].lower())
            if key in found:                          # varias partes del mismo producto
                found[key]["assets"] += d["assets"]
            else:
                found[key] = d
    return sorted(found.values(), key=lambda d: d["nombre"].lower())


def texture_hints(lib, names):
    """Carpetas Runtime/Textures/<Artista>/<Producto> que no encajan con ningún producto
    identificado: suelen ser productos sin recibo (instalados a mano o de terceros)."""
    norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    known = [k for k in (norm(n) for n in names) if len(k) >= 4]
    base, out = lib / "Runtime" / "Textures", []
    if not base.is_dir():
        return out
    for a in sorted(os.listdir(lp(base))):
        pa = base / a
        if not os.path.isdir(lp(pa)):
            continue
        for p in sorted(os.listdir(lp(pa))):
            if not os.path.isdir(lp(pa / p)):
                continue
            n = norm(p)
            if len(n) >= 4 and any(n in k or k in n for k in known):
                continue
            out.append(f"{a}/{p}")
    return out


def write_listing(lib, prods, hints):
    tag = stamp()
    txt_path, csv_path = APP_DIR / f"inventario_productos_{tag}.txt", APP_DIR / f"inventario_productos_{tag}.csv"
    lines = [f"Productos instalados en: {lib}",
             f"Generado: {datetime.now():%Y-%m-%d %H:%M}",
             f"Productos identificados: {len(prods)}", ""]
    for i, d in enumerate(prods, 1):
        lines.append(f"{i}. {d['nombre']}")
        bits = [f"ID producto: {d['id']}" if d["id"] else "", f"Tienda: {d['store']}" if d["store"] else "",
                f"Artistas: {', '.join(d['artistas'])}" if d["artistas"] else ""]
        bits = [b for b in bits if b]
        if bits:
            lines.append("   " + " · ".join(bits))
        lines.append("   Buscar: " + SEARCH_URL + quote_plus(d["nombre"]))
    if hints:
        lines += ["", "-" * 60,
                  "PISTAS: carpetas de texturas que no coinciden con ningún producto de arriba",
                  "(formato Artista/Producto; pueden ser productos sin recibo o instalados a mano):", ""]
        lines += ["  " + h for h in hints]
    txt_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["nombre", "id_producto", "tienda", "artistas", "archivos_en_recibo",
                    "buscar_en_daz3d", "global_id"])
        for d in prods:
            w.writerow([d["nombre"], d["id"], d["store"], ", ".join(d["artistas"]), d["assets"],
                        SEARCH_URL + quote_plus(d["nombre"]), d["global_id"]])
    return txt_path, csv_path


# ------------------------------------------------------------------ reinicio
def reset_library(lib, have_list):
    if daz_running():
        print("\nDaz Studio está abierto. Ciérralo y vuelve a ejecutar el script.")
        return
    entries = sorted(os.listdir(lp(lib)))
    dirs = [e for e in entries if os.path.isdir(lp(lib / e))]
    tag = stamp()
    backup = lib.parent / f"{lib.name}_respaldo_{tag}"
    print("\n" + "=" * 60)
    print(f"  Librería: {lib}")
    print(f"  Se MOVERÁN sus {len(entries)} elementos a:\n    {backup}")
    print("  y se volverán a crear vacías estas carpetas base:")
    print("    " + ", ".join(dirs) if dirs else "    (ninguna)")
    print("  NO se borra nada: el respaldo queda en el mismo disco y se puede devolver.")
    print("=" * 60)
    if not have_list:
        print("\n  AVISO: no pude identificar ningún producto (no hay recibos .dsx).")
        print("  Después del reinicio no tendrás ningún listado de lo que había.")
    if input("\nEscribe REINICIAR para continuar (otra cosa = cancelar): ").strip() != "REINICIAR":
        print("Cancelado. No se tocó nada.")
        return
    os.makedirs(lp(backup))
    moved = []
    try:
        for e in entries:
            os.replace(lp(lib / e), lp(backup / e))
            moved.append(e)
    except OSError as ex:
        print(f"\nNo se pudo mover «{e}»: {ex}\nDeshaciendo lo ya movido...")
        for m in reversed(moved):
            try:
                os.replace(lp(backup / m), lp(lib / m))
            except OSError:
                print(f"  No pude devolver «{m}»; búscalo en {backup}")
        try:
            os.rmdir(lp(backup))
        except OSError:
            pass
        return
    for d in set(dirs) | {"data", "Runtime"}:
        os.makedirs(lp(lib / d), exist_ok=True)
    for sub in ("Runtime/Support", "Runtime/Textures"):
        os.makedirs(lp(lib / sub), exist_ok=True)

    # los registros del Daz Asset Manager ya no corresponden a esta librería
    old = [DATA_DIR / n for n in ("base.json", "base.anterior.json",
                                  "carpetas_pendientes.json", "productos")]
    old = [p for p in old if p.exists()]
    if old:
        bk = DATA_DIR / f"respaldo_{tag}"
        bk.mkdir(parents=True, exist_ok=True)
        for p in old:
            shutil.move(str(p), str(bk / p.name))
        (DATA_DIR / "productos").mkdir(exist_ok=True)
        print(f"Registros del Daz Asset Manager guardados en: {bk}")

    print("\nListo. La librería está vacía (carpetas base recreadas).")
    print(f"Tu contenido anterior está en:\n  {backup}")
    print("Cuando estés seguro de no necesitarlo, bórralo tú mismo para liberar espacio.")
    print("\nDespués:")
    print("  - Abre Daz Studio y, si ves iconos fantasma, limpia/reindexa la base Smart Content")
    print("    (Content DB Editor).")
    print("  - DIM puede seguir marcando los productos como instalados; si pasa, reinstálalos")
    print("    desde su pestaña de instalados o usa «Instalar ZIP» del Daz Asset Manager.")


# ---------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Listado de productos Daz y reinicio seguro de la librería.")
    ap.add_argument("--lib", help="ruta de la librería (por defecto, la del Daz Asset Manager)")
    ap.add_argument("--reiniciar", action="store_true",
                    help="después del listado, mover la librería a un respaldo y recrear carpetas vacías")
    args = ap.parse_args()

    lib = check_library(get_library(args.lib))
    print(f"Librería: {lib}")
    prods = inventory(lib)
    hints = texture_hints(lib, [d["nombre"] for d in prods])
    if prods:
        txt, csv_path = write_listing(lib, prods, hints)
        print(f"\nProductos identificados: {len(prods)}")
        print(f"Pistas de texturas sin producto claro: {len(hints)}")
        print(f"Listado:\n  {txt}\n  {csv_path}  (ábrelo con Excel)")
    else:
        print("\nNo encontré recibos .dsx en Runtime/Support: no puedo identificar productos por nombre.")
        if hints:
            txt, csv_path = write_listing(lib, prods, hints)
            print(f"Solo hay pistas por carpetas de texturas:\n  {txt}")
    if args.reiniciar:
        reset_library(lib, bool(prods))
    else:
        print("\n(Solo se generó el listado; no se tocó la librería. "
              "Usa --reiniciar para empezar de cero.)")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nCancelado.")
