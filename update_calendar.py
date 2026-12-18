"""Actualizador inteligente del Feed Central Único de SHOOTER-TRADE.

Descarga los eventos de alto impacto de EE. UU. (Investing.com vía Apify)
una vez por día hábil y solo vuelve a consultar cuando una noticia programada
de hoy ya pasó y aún no tiene valor Actual publicado.
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import requests

NY_TZ = ZoneInfo("America/New_York")
APIFY_ACTOR_URL = (
    "https://api.apify.com/v2/actors/"
    "pintostudio~economic-calendar-data-investing-com/run-sync-get-dataset-items"
)
OUTPUT_FILE = Path(__file__).resolve().parent / "calendario_semanal.json"
BLANK_VALUES = {"", "-", "--", "n/a", "none", "null"}


def _is_blank_actual(val: Any) -> bool:
    if val is None:
        return True
    return str(val).strip().lower() in BLANK_VALUES


def _parse_event_ny_timestamp(item: Dict[str, Any]) -> Optional[Tuple[date, Optional[int]]]:
    date_str = str(item.get("date") or "").strip()
    time_str = str(item.get("time") or "").strip()
    if not date_str:
        return None
    try:
        if re.match(r"^\d{2}:\d{2}$", time_str):
            dt_utc = datetime.strptime(f"{date_str} {time_str}", "%d/%m/%Y %H:%M").replace(
                tzinfo=timezone.utc
            )
            dt_ny = dt_utc.astimezone(NY_TZ)
            return dt_ny.date(), int(dt_ny.timestamp())
        d_only = datetime.strptime(date_str, "%d/%m/%Y").date()
        return d_only, None
    except ValueError:
        return None


def _is_us_high_impact(item: Dict[str, Any]) -> bool:
    importance = str(item.get("importance") or "").strip().lower()
    currency = str(item.get("currency") or "").strip().upper()
    zone = str(item.get("zone") or "").strip().lower()
    if importance != "high":
        return False
    if currency and currency != "USD" and "united states" not in zone:
        return False
    if zone and "united states" not in zone and currency != "USD":
        return False
    return True


def should_fetch_apify(
    existing: Optional[Dict[str, Any]],
    monday: date,
    today_ny: date,
    now_ts: float,
    force_refresh: bool = False,
) -> Tuple[bool, str]:
    """Evalúa si conviene consultar Apify o ahorrar créditos."""
    if force_refresh:
        return True, "Actualización forzada manualmente (FORCE_REFRESH=true)"

    if not isinstance(existing, dict):
        return True, "No existe calendario_semanal.json válido"

    raw_data = existing.get("raw_data")
    if not isinstance(raw_data, list) or len(raw_data) == 0:
        return True, "El archivo actual no contiene eventos"

    if str(existing.get("week_start") or "").strip() != monday.isoformat():
        return True, "Inicio de nueva semana laboral"

    if str(existing.get("download_date") or "").strip() != today_ny.isoformat():
        return True, "Primera actualización del día hábil"

    # Ya tenemos los datos de hoy: solo refrescar si pasó una noticia de hoy sin Actual
    for item in raw_data:
        if not isinstance(item, dict) or not _is_us_high_impact(item):
            continue
        parsed = _parse_event_ny_timestamp(item)
        if parsed is None:
            continue
        ev_date, rel_ts = parsed
        if ev_date != today_ny or rel_ts is None:
            continue
        if not _is_blank_actual(item.get("actual")):
            continue
        if (rel_ts + 60) <= now_ts <= (rel_ts + 5400):
            event_name = str(item.get("event") or "Noticia de alto impacto").strip()
            return True, f"Noticia publicada pendiente de dato Actual: {event_name}"

    return False, "Caché del día vigente y sin noticias recién publicadas pendientes de dato Actual"


def load_existing_feed(path: Path = OUTPUT_FILE) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else None
    except Exception as exc:
        print(f"[WARN] No se pudo leer {path.name}: {exc}")
        return None


def fetch_investing_events(token: str, monday: date, friday: date) -> List[Dict[str, Any]]:
    payload = {
        "country": "united states",
        "fromDate": monday.strftime("%Y-%m-%d"),
        "toDate": friday.strftime("%Y-%m-%d"),
        "importances": "high",
        "timeFilter": "time_only",
    }
    resp = requests.post(
        APIFY_ACTOR_URL,
        params={"token": token},
        json=payload,
        timeout=90,
    )
    resp.raise_for_status()
    data = resp.json()
    if not isinstance(data, list):
        raise RuntimeError("Respuesta inesperada de Apify: se esperaba una lista JSON.")
    return [item for item in data if isinstance(item, dict) and _is_us_high_impact(item)]


def save_feed(
    raw_data: List[Dict[str, Any]],
    monday: date,
    friday: date,
    now_ny: datetime,
    path: Path = OUTPUT_FILE,
) -> Dict[str, Any]:
    feed = {
        "provider": "central",
        "source": "Investing.com",
        "week_start": monday.isoformat(),
        "week_end": friday.isoformat(),
        "download_date": now_ny.date().isoformat(),
        "fetched_at": now_ny.isoformat(),
        "raw_data": raw_data,
    }
    with path.open("w", encoding="utf-8") as fh:
        json.dump(feed, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return feed


def main() -> int:
    force_refresh = os.environ.get("FORCE_REFRESH", "false").strip().lower() in ("true", "1", "yes")
    now_ny = datetime.now(NY_TZ)
    today_ny = now_ny.date()
    monday = today_ny - timedelta(days=today_ny.weekday())
    friday = monday + timedelta(days=4)

    existing = load_existing_feed(OUTPUT_FILE)
    do_fetch, reason = should_fetch_apify(
        existing=existing,
        monday=monday,
        today_ny=today_ny,
        now_ts=now_ny.timestamp(),
        force_refresh=force_refresh,
    )

    if not do_fetch:
        print(f"[SKIP] {reason}. Créditos de Apify ahorrados ($0).")
        return 0

    token = os.environ.get("APIFY_TOKEN", "").strip()
    if not token:
        print("[ERROR] APIFY_TOKEN no está definido en las variables de entorno / Secrets.")
        return 1

    print(f"[FETCH] {reason}. Consultando Investing.com (semana {monday}..{friday})...")
    raw_data = fetch_investing_events(token, monday, friday)
    save_feed(raw_data, monday, friday, now_ny, OUTPUT_FILE)
    print(f"[OK] {OUTPUT_FILE.name} actualizado con {len(raw_data)} eventos de alto impacto (EE. UU.).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
