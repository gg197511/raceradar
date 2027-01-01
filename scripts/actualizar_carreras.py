from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
OUTPUT_FILE = DATA_DIR / "carreras.json"
MANUAL_SOURCES_FILE = DATA_DIR / "fuentes_manuales.json"

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SLUG_RE = re.compile(r"[^a-z0-9-]+")


def is_valid_http_url(value: object) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    parsed = urlparse(value.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def slugify(value: str) -> str:
    slug = value.strip().lower().replace(" ", "-")
    slug = SLUG_RE.sub("-", slug)
    return re.sub(r"-{2,}", "-", slug).strip("-")


def normalize_race(raw: dict) -> dict | None:
    if not isinstance(raw, dict):
        return None

    nombre = str(raw.get("nombre") or "").strip()
    if not nombre:
        return None

    tipo = str(raw.get("tipo") or "").strip().lower()
    if tipo not in {"trail", "asfalto"}:
        return None

    try:
        distancia = float(raw.get("distancia"))
    except (TypeError, ValueError):
        return None
    if distancia <= 0:
        return None

    fecha = str(raw.get("fecha") or "").strip()
    if not DATE_RE.match(fecha):
        return None
    try:
        datetime.strptime(fecha, "%Y-%m-%d")
    except ValueError:
        return None

    try:
        lat = float(raw.get("lat"))
        lng = float(raw.get("lng"))
    except (TypeError, ValueError):
        return None
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
        return None

    url_info = raw.get("urlInfo")
    if not is_valid_http_url(url_info):
        return None

    url_inscripcion = raw.get("urlInscripcion")
    if not is_valid_http_url(url_inscripcion):
        url_inscripcion = None

    enlaces_extra: list[dict[str, str]] = []
    raw_extras = raw.get("enlacesExtra")
    if isinstance(raw_extras, list):
        for item in raw_extras:
            if not isinstance(item, dict):
                continue
            titulo = str(item.get("titulo") or "").strip()
            url = item.get("url")
            if titulo and is_valid_http_url(url):
                enlaces_extra.append({"titulo": titulo, "url": url.strip()})

    raw_id = str(raw.get("id") or "").strip()
    race_id = slugify(raw_id) if raw_id else slugify(f"{nombre}-{fecha}")
    if not race_id:
        return None

    ubicacion = str(raw.get("ubicacion") or "").strip()

    return {
        "id": race_id,
        "nombre": nombre,
        "tipo": tipo,
        "distancia": round(distancia, 2),
        "fecha": fecha,
        "ubicacion": ubicacion,
        "lat": round(lat, 6),
        "lng": round(lng, 6),
        "urlInfo": url_info.strip(),
        "urlInscripcion": url_inscripcion.strip() if url_inscripcion else None,
        "enlacesExtra": enlaces_extra,
    }


def load_json_races(path: Path) -> list[dict]:
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, dict) and isinstance(payload.get("carreras"), list):
        return payload["carreras"]
    if isinstance(payload, list):
        return payload
    return []


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    candidatos: list[dict] = []
    candidatos.extend(load_json_races(OUTPUT_FILE))
    candidatos.extend(load_json_races(MANUAL_SOURCES_FILE))

    dedup: dict[str, dict] = {}
    descartadas = 0

    for raw in candidatos:
        normalizada = normalize_race(raw)
        if normalizada is None:
            descartadas += 1
            continue
        dedup[normalizada["id"]] = normalizada

    carreras = sorted(dedup.values(), key=lambda c: (c["fecha"], c["nombre"]))

    salida = {
        "actualizadoEn": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total": len(carreras),
        "carreras": carreras,
    }

    OUTPUT_FILE.write_text(
        json.dumps(salida, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"OK: {len(carreras)} carreras guardadas ({descartadas} descartadas).")


if __name__ == "__main__":
    main()
