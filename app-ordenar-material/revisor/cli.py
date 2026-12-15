"""Interfaz de línea de comandos del Revisor Local de Material Docente.

Ejemplos:
  python3 revisar.py revisar                         # autodetecta Google Drive en macOS
  python3 revisar.py revisar "/ruta/a/mch-material/archivos"
  python3 revisar.py integrar ./salida_revisor/revision_semantica/respuestas
"""
from __future__ import annotations

import argparse
import glob
import os

from . import paquete, principal


def detectar_drive_macos() -> str | None:
    """Busca la carpeta 'mch-material/archivos' (o 'Banco Material/Material') en Google Drive para escritorio (macOS)."""
    patrones = [
        "~/Library/CloudStorage/GoogleDrive-*/Mi unidad/mch-material/archivos",
        "~/Library/CloudStorage/GoogleDrive-*/My Drive/mch-material/archivos",
        "~/Library/CloudStorage/GoogleDrive-*/Mi unidad/mch-material",
        "~/Library/CloudStorage/GoogleDrive-*/My Drive/mch-material",
        "~/Library/CloudStorage/GoogleDrive-*/Mi unidad/Banco Material/Material",
        "~/Library/CloudStorage/GoogleDrive-*/My Drive/Banco Material/Material",
        "~/Library/CloudStorage/GoogleDrive-*/Unidades compartidas/*/archivos",
        "~/Library/CloudStorage/GoogleDrive-*/Shared drives/*/archivos",
        "~/Library/CloudStorage/GoogleDrive-*/Unidades compartidas/*/Material",
        "~/Library/CloudStorage/GoogleDrive-*/Shared drives/*/Material",
        "~/Library/CloudStorage/GoogleDrive-*/Mi unidad/Banco Material",
        "~/Library/CloudStorage/GoogleDrive-*/My Drive/Banco Material",
        "/Volumes/GoogleDrive/Mi unidad/mch-material/archivos",
        "/Volumes/GoogleDrive/My Drive/mch-material/archivos",
        "/Volumes/GoogleDrive/Mi unidad/Banco Material/Material",
        "/Volumes/GoogleDrive/My Drive/Banco Material/Material",
    ]
    for p in patrones:
        hits = sorted(glob.glob(os.path.expanduser(p)))
        if hits:
            return hits[0]
    return None


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        prog="revisar.py",
        description="Cataloga y revisa material docente localmente sin usar tokens de IA, y prepara lotes compactos para revisión semántica.",
    )
    sub = ap.add_subparsers(dest="cmd")

    p_rev = sub.add_parser("revisar", help="Catalogar, revisar reglas locales y generar lotes semánticos")
    p_rev.add_argument("carpeta", nargs="?", help="Carpeta con el material (si se omite, intenta detectar Google Drive en macOS)")
    p_rev.add_argument("-o", "--salida", default="salida_revisor", help="Carpeta de salida (default: ./salida_revisor)")
    p_rev.add_argument("-j", "--procesos", type=int, default=0, help="Procesos en paralelo (default: CPUs - 1)")
    p_rev.add_argument("--drive-ids", action="store_true", help="Leer IDs de Google Drive desde xattr en macOS (para links directos)")
    p_rev.add_argument("--lote", type=int, default=12, help="Documentos por lote de revisión semántica (default: 12)")
    p_rev.add_argument("--max-chars", type=int, default=6000, help="Máximo de caracteres por documento en el lote semántico (default: 6000)")
    p_rev.add_argument("--reenviar", action="store_true", help="Incluir también documentos ya revisados semánticamente")
    p_rev.add_argument("--incluir-gestion", action="store_true", help="Incluir documentos de Gestión/Transversal en los lotes semánticos")
    p_rev.add_argument("--no-abrir", action="store_true", help="No abrir reporte.html automáticamente en macOS")

    p_int = sub.add_parser("integrar", help="Integrar respuestas JSONL de la revisión semántica al caché local")
    p_int.add_argument("respuestas", nargs="+", help="Archivo(s) o carpeta con respuestas JSONL/MD de la IA")
    p_int.add_argument("-o", "--salida", default="salida_revisor", help="Carpeta de salida donde está revision_semantica/indice.json")
    p_int.add_argument("--carpeta", help="Si se indica, regenera inmediatamente el reporte HTML/CSV con los resultados integrados")
    p_int.add_argument("--no-abrir", action="store_true", help="No abrir reporte.html automáticamente")

    args = ap.parse_args(argv)
    if args.cmd in (None, "revisar"):
        carpeta = getattr(args, "carpeta", None) or detectar_drive_macos()
        if not carpeta:
            ap.error("No se encontró automáticamente Google Drive. Pasa la ruta de la carpeta:\n  python3 revisar.py revisar \"/ruta/a/tu/carpeta\"")
        if not os.path.isdir(carpeta):
            ap.error(f"La carpeta no existe: {carpeta}")
        principal.ejecutar(
            raiz=carpeta,
            salida=getattr(args, "salida", "salida_revisor"),
            procesos=getattr(args, "procesos", 0),
            drive_ids=getattr(args, "drive_ids", False),
            lote_tamano=getattr(args, "lote", 12),
            max_chars=getattr(args, "max_chars", 6000),
            reenviar=getattr(args, "reenviar", False),
            incluir_gestion=getattr(args, "incluir_gestion", False),
            abrir=not getattr(args, "no_abrir", False),
        )
    elif args.cmd == "integrar":
        cache = principal.Cache(os.path.join(principal.CACHE_DIR, "cache.sqlite"))
        n = paquete.integrar(args.salida, args.respuestas, cache)
        print(f"✅ {n} revisiones semánticas guardadas en caché.")
        if args.carpeta:
            principal.ejecutar(raiz=args.carpeta, salida=args.salida, abrir=not args.no_abrir)
        else:
            print("   Vuelve a ejecutar 'python3 revisar.py revisar <carpeta>' para regenerar el reporte con estos hallazgos.")
