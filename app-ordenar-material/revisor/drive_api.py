"""Integración directa con la API de Google Drive (nube, OAuth de escritorio).

Permite:
- Explorar carpetas de Google Drive desde la app (sin depender de Drive para escritorio).
- Descargar archivos (.docx, .doc, .pdf, .pptx, .xlsx, .odt) y exportar documentos nativos
  de Google (Docs -> .docx, Sheets -> .xlsx, Slides -> .pptx) para revisarlos localmente.
- Subir archivos locales ya limpios y ordenados a `mch-material/archivos/<Curso>/<Asig>/<Unidad>`.
- Mover y renombrar archivos que ya estaban en Drive (p. ej. desde `archivos x ubicar`)
  sin volver a subirlos ni perder su historial.
"""
from __future__ import annotations

import io
import json
import os
import re

from .extraer import EXTENSIONES

CONFIG_DIR = os.path.expanduser(os.environ.get("REVISOR_CACHE", "~/.revisor-material"))
CREDENTIALS_PATH = os.path.join(CONFIG_DIR, "credentials.json")
TOKEN_PATH = os.path.join(CONFIG_DIR, "token.json")

SCOPES = ["https://www.googleapis.com/auth/drive"]

# IDs conocidos del proyecto mch-material (se usan como accesos rápidos si existen en la cuenta)
IDS_PROYECTO = [
    ("mch-material", "1Glwq7I7BMc8FINIfLqglivgJFJgKlYLl"),
    ("archivos x ubicar", "14nexQIhiE12lqVyi80LZAfl6CbHWxWCv"),
    ("archivos", "1xw20x9I5jbkHiRSrDEIB1PMBI3KTL_tu"),
]

EXPORT_GOOGLE = {
    "application/vnd.google-apps.document": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".docx",
    ),
    "application/vnd.google-apps.spreadsheet": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xlsx",
    ),
    "application/vnd.google-apps.presentation": (
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".pptx",
    ),
}

FOLDER_MIME = "application/vnd.google-apps.folder"


def librerias_disponibles() -> tuple[bool, str]:
    try:
        import google.oauth2.credentials  # noqa: F401
        import google_auth_oauthlib.flow  # noqa: F401
        import googleapiclient.discovery  # noqa: F401
        return True, ""
    except ImportError:
        return False, "Instala las librerías de Google: pip3 install -r requirements.txt"


def extraer_folder_id(url_o_id: str) -> str:
    s = (url_o_id or "").strip()
    m = re.search(r"/folders/([a-zA-Z0-9_-]{10,})", s)
    if m:
        return m.group(1)
    m = re.search(r"[?&]id=([a-zA-Z0-9_-]{10,})", s)
    if m:
        return m.group(1)
    return s


def guardar_credentials(contenido_json: str) -> None:
    data = json.loads(contenido_json)
    if not isinstance(data, dict) or not ("installed" in data or "web" in data):
        raise ValueError("El archivo no parece un credentials.json válido de OAuth (debe contener 'installed').")
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(CREDENTIALS_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _cargar_creds(interactivo: bool = False):
    from google.auth.transport.requests import Request  # type: ignore
    from google.oauth2.credentials import Credentials  # type: ignore
    from google_auth_oauthlib.flow import InstalledAppFlow  # type: ignore

    creds = None
    if os.path.exists(TOKEN_PATH):
        try:
            creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
        except Exception:
            creds = None
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            with open(TOKEN_PATH, "w", encoding="utf-8") as f:
                f.write(creds.to_json())
        except Exception:
            creds = None
    if not creds or not creds.valid:
        if not interactivo:
            return None
        if not os.path.exists(CREDENTIALS_PATH):
            raise FileNotFoundError(
                f"Falta credentials.json en {CREDENTIALS_PATH}. Cárgalo primero desde la app."
            )
        flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_PATH, SCOPES)
        creds = flow.run_local_server(port=0, prompt="consent")
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(TOKEN_PATH, "w", encoding="utf-8") as f:
            f.write(creds.to_json())
    return creds


def _servicio(interactivo: bool = False):
    from googleapiclient.discovery import build  # type: ignore

    creds = _cargar_creds(interactivo=interactivo)
    if not creds:
        return None
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def estado_conexion() -> dict:
    ok, msg = librerias_disponibles()
    tiene_cred = os.path.exists(CREDENTIALS_PATH)
    info = {
        "librerias_ok": ok,
        "librerias_error": msg,
        "tiene_credentials": tiene_cred,
        "credentials_path": CREDENTIALS_PATH,
        "conectado": False,
        "usuario": "",
        "email": "",
    }
    if not ok or not os.path.exists(TOKEN_PATH):
        return info
    try:
        svc = _servicio(interactivo=False)
        if not svc:
            return info
        about = svc.about().get(fields="user(displayName,emailAddress)").execute()
        u = about.get("user", {})
        info["conectado"] = True
        info["usuario"] = u.get("displayName", "")
        info["email"] = u.get("emailAddress", "")
    except Exception as e:
        info["error"] = str(e)
    return info


def conectar() -> dict:
    ok, msg = librerias_disponibles()
    if not ok:
        raise RuntimeError(msg)
    _servicio(interactivo=True)
    return estado_conexion()


def desconectar() -> None:
    if os.path.exists(TOKEN_PATH):
        os.remove(TOKEN_PATH)


def _es_soportado(item: dict) -> bool:
    mime = item.get("mimeType", "")
    if mime in EXPORT_GOOGLE:
        return True
    nombre = item.get("name", "")
    ext = os.path.splitext(nombre)[1].lower()
    return ext in EXTENSIONES and ext not in (".gdoc", ".gsheet", ".gslides")


def accesos_rapidos() -> list[dict]:
    svc = _servicio(interactivo=False)
    if not svc:
        return []
    out = []
    vistos = set()
    for etiqueta, fid in IDS_PROYECTO:
        try:
            meta = svc.files().get(fileId=fid, fields="id,name,mimeType", supportsAllDrives=True).execute()
            if meta.get("mimeType") == FOLDER_MIME:
                out.append({"id": meta["id"], "name": meta["name"], "etiqueta": etiqueta})
                vistos.add(meta["id"])
        except Exception:
            pass
    # Buscar por nombre si no estaban por ID
    if not out:
        q = (
            f"mimeType='{FOLDER_MIME}' and trashed=false and "
            "(name='mch-material' or name='archivos x ubicar' or name='Banco Material' or name='Material por ubicar')"
        )
        res = svc.files().list(q=q, fields="files(id,name)", pageSize=10,
                               includeItemsFromAllDrives=True, supportsAllDrives=True).execute()
        for f in res.get("files", []):
            if f["id"] not in vistos:
                out.append({"id": f["id"], "name": f["name"], "etiqueta": f["name"]})
                vistos.add(f["id"])
    out.append({"id": "root", "name": "Mi unidad", "etiqueta": "Mi unidad"})
    return out


def listar_carpeta(folder_id: str = "root") -> dict:
    svc = _servicio(interactivo=False)
    if not svc:
        raise RuntimeError("Google Drive no está conectado.")
    fid = extraer_folder_id(folder_id) or "root"
    if fid == "root":
        actual = {"id": "root", "name": "Mi unidad", "parents": []}
    else:
        actual = svc.files().get(fileId=fid, fields="id,name,parents", supportsAllDrives=True).execute()

    carpetas, archivos = [], []
    token = None
    while True:
        res = svc.files().list(
            q=f"'{fid}' in parents and trashed=false",
            fields="nextPageToken,files(id,name,mimeType,size,modifiedTime,parents)",
            orderBy="folder,name",
            pageSize=200,
            pageToken=token,
            includeItemsFromAllDrives=True,
            supportsAllDrives=True,
        ).execute()
        for f in res.get("files", []):
            if f["mimeType"] == FOLDER_MIME:
                carpetas.append({"id": f["id"], "name": f["name"]})
            elif _es_soportado(f):
                es_nat = f["mimeType"] in EXPORT_GOOGLE
                archivos.append({
                    "id": f["id"],
                    "name": f["name"],
                    "mimeType": f["mimeType"],
                    "size_kb": round(int(f.get("size", 0)) / 1024, 1) if f.get("size") else 0,
                    "modifiedTime": f.get("modifiedTime", ""),
                    "parents": f.get("parents", []),
                    "google_nativo": es_nat,
                })
        token = res.get("nextPageToken")
        if not token:
            break
    return {"carpeta": actual, "carpetas": carpetas, "archivos": archivos}


def descargar_para_analisis(file_id: str, temp_dir: str) -> tuple[str, dict]:
    """Descarga un archivo de Drive (o exporta Docs/Sheets/Slides) a `temp_dir`."""
    from googleapiclient.http import MediaIoBaseDownload  # type: ignore

    svc = _servicio(interactivo=False)
    if not svc:
        raise RuntimeError("Google Drive no está conectado.")
    meta = svc.files().get(
        fileId=file_id, fields="id,name,mimeType,size,modifiedTime,parents", supportsAllDrives=True
    ).execute()
    mime = meta["mimeType"]
    nombre = meta["name"]
    es_nativo = mime in EXPORT_GOOGLE
    if es_nativo:
        export_mime, ext = EXPORT_GOOGLE[mime]
        if not nombre.lower().endswith(ext):
            nombre_archivo = nombre + ext
        else:
            nombre_archivo = nombre
        req = svc.files().export_media(fileId=file_id, mimeType=export_mime)
    else:
        nombre_archivo = nombre
        req = svc.files().get_media(fileId=file_id, supportsAllDrives=True)

    seguro = re.sub(r"[/\\:*?\"<>|]", "_", nombre_archivo)
    os.makedirs(temp_dir, exist_ok=True)
    destino = os.path.join(temp_dir, f"{file_id}_{seguro}")
    with io.FileIO(destino, "wb") as fh:
        dl = MediaIoBaseDownload(fh, req)
        done = False
        while not done:
            _, done = dl.next_chunk()
    meta["nombre_exportado"] = nombre_archivo
    meta["google_nativo"] = es_nativo
    return destino, meta


def asegurar_carpeta(svc, raiz_id: str, ruta_rel: str, cache_carpetas: dict[tuple[str, str], str]) -> str:
    """Navega o crea la jerarquía de carpetas `ruta_rel` dentro de `raiz_id`."""
    actual = raiz_id
    for parte in [p for p in ruta_rel.replace("\\", "/").split("/") if p and p != "."]:
        clave = (actual, parte)
        if clave in cache_carpetas:
            actual = cache_carpetas[clave]
            continue
        esc = parte.replace("'", "\\'")
        q = f"'{actual}' in parents and name='{esc}' and mimeType='{FOLDER_MIME}' and trashed=false"
        res = svc.files().list(q=q, fields="files(id)", pageSize=1,
                               includeItemsFromAllDrives=True, supportsAllDrives=True).execute()
        files = res.get("files", [])
        if files:
            actual = files[0]["id"]
        else:
            creada = svc.files().create(
                body={"name": parte, "mimeType": FOLDER_MIME, "parents": [actual]},
                fields="id", supportsAllDrives=True,
            ).execute()
            actual = creada["id"]
        cache_carpetas[clave] = actual
    return actual


def enviar_items_a_drive(items: list[dict], raiz_id: str, mover_existentes: bool = True) -> dict:
    """Sube archivos locales a Drive y mueve/renombra los que ya estaban en Drive."""
    from googleapiclient.http import MediaFileUpload  # type: ignore

    svc = _servicio(interactivo=False)
    if not svc:
        raise RuntimeError("Google Drive no está conectado.")
    raiz = extraer_folder_id(raiz_id)
    cache_c: dict[tuple[str, str], str] = {}
    subidos, movidos, errores = 0, 0, []

    for it in items:
        if not it.get("incluir", True):
            continue
        try:
            dest_id = asegurar_carpeta(svc, raiz, it["ruta_drive"], cache_c)
            nombre = it.get("nombre_limpio") or it["nombre_original"]
            if it.get("drive_id") and mover_existentes:
                # Si es Google nativo, no agregar extensión .docx/.xlsx al nombre en Drive
                if it.get("google_nativo"):
                    nombre = os.path.splitext(nombre)[0]
                prev = ",".join(it.get("drive_parents") or [])
                kwargs = {
                    "fileId": it["drive_id"],
                    "addParents": dest_id,
                    "body": {"name": nombre},
                    "fields": "id,parents",
                    "supportsAllDrives": True,
                }
                if prev:
                    kwargs["removeParents"] = prev
                res = svc.files().update(**kwargs).execute()
                it["drive_parents"] = res.get("parents", [dest_id])
                movidos += 1
            else:
                ext_orig = os.path.splitext(it["nombre_original"])[1].lower()
                if ext_orig and not nombre.lower().endswith(ext_orig):
                    nombre += ext_orig
                media = MediaFileUpload(it["origen"], resumable=True)
                res = svc.files().create(
                    body={"name": nombre, "parents": [dest_id]},
                    media_body=media,
                    fields="id,parents",
                    supportsAllDrives=True,
                ).execute()
                it["drive_id"] = res["id"]
                it["drive_parents"] = res.get("parents", [dest_id])
                subidos += 1
        except Exception as e:
            errores.append(f"{it['nombre_original']}: {e}")
    return {"subidos": subidos, "movidos": movidos, "errores": errores}
