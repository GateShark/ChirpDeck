"""Unified frequency search: RepeaterBook when reachable, built-in tables always."""

from __future__ import annotations

import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from chirpdeck.channels import evaluate
from chirpdeck.models import FinderEntry, FinderResponse, RadioProfile
from chirpdeck.paths import cache_dir
from chirpdeck.presets import (
    CURATED_AREA,
    PLACES,
    apply_local_noaa_names,
    local_directory,
    national_presets,
)

Transport = Callable[[str, dict[str, str]], tuple[int, bytes]]

SERVICE_FILTERS = {
    "all": "All services",
    "ham": "2m / 1.25m / 70cm Ham",
    "gmrs": "GMRS",
    "frs": "FRS",
    "murs": "MURS",
    "noaa": "NOAA Weather",
    "airband": "Airband (AM RX)",
    "marine": "Marine VHF",
    "public-safety": "Public safety",
}


def network_allowed() -> bool:
    return os.environ.get("CHIRPDECK_DISABLE_NETWORK") != "1"


def haversine_mi(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return radius * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def resolve_place(query: str) -> dict[str, Any] | None:
    text = re.sub(r"[^a-z0-9.+-]+", " ", (query or "").lower()).strip()
    if not text:
        return None
    coord = re.match(r"^(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)$", text)
    if coord:
        lat = float(coord.group(1))
        lon = float(coord.group(2))
        if -90 <= lat <= 90 and -180 <= lon <= 180 and abs(lat) > 10:
            return {"id": None, "label": f"{lat:.4f}, {lon:.4f}", "lat": lat, "lon": lon, "state": None}
    if text in PLACES and "alias" in PLACES[text]:
        text = PLACES[text]["alias"]
    for key, place in PLACES.items():
        if "alias" in place:
            continue
        if text == key or text.startswith(key + " ") or key in text:
            return dict(place)
        for zip_code in place.get("zips", []):
            if zip_code in text.split():
                return dict(place)
    return None


def geocode_online(query: str, transport: Transport | None = None) -> dict[str, Any] | None:
    if not network_allowed():
        return None
    params = {"format": "jsonv2", "limit": "1", "countrycodes": "us"}
    if re.fullmatch(r"\d{5}", query.strip()):
        params["postalcode"] = query.strip()
        params["country"] = "United States"
    else:
        params["q"] = query
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(params)
    status, body = _http(url, {"User-Agent": "ChirpDeck/1.0 (local radio programmer)"}, transport)
    if status != 200:
        return None
    try:
        payload = json.loads(body.decode())
    except json.JSONDecodeError:
        return None
    if not payload:
        return None
    item = payload[0]
    address = item.get("address") or {}
    state = address.get("state")
    return {
        "id": None,
        "label": item.get("display_name") or query,
        "lat": float(item["lat"]),
        "lon": float(item["lon"]),
        "state": state,
    }


def repeater_from_item(item: dict[str, Any], origin: tuple[float, float] | None) -> FinderEntry | None:
    """Map one RepeaterBook result row into a finder entry."""

    try:
        freq = float(str(item.get("Frequency") or "").strip())
    except ValueError:
        return None
    if freq <= 0:
        return None
    if item.get("Operational Status") and item.get("Operational Status") not in {"On-air", ""}:
        return None
    tx_raw = str(item.get("Input Freq") or "").strip()
    duplex = ""
    offset = 0.0
    try:
        tx = float(tx_raw) if tx_raw else 0.0
    except ValueError:
        tx = 0.0
    if tx == 0:
        duplex = "off"
    elif abs(tx - freq) < 0.0005:
        duplex = ""
        offset = 0.0
    else:
        delta = tx - freq
        duplex = "+" if delta > 0 else "-"
        offset = round(abs(delta), 6)
    tone_mode, tone_value = _parse_pl(str(item.get("PL") or ""))
    mode = "FM"
    if str(item.get("DMR") or "").lower() == "yes":
        mode = "DMR"
    elif str(item.get("D-Star") or "").lower() == "yes":
        mode = "DV"
    elif str(item.get("System Fusion") or "").lower() == "yes":
        mode = "DN"
    elif str(item.get("FM Analog") or "").lower() == "no":
        return None
    name = (item.get("Landmark") or item.get("Callsign") or "Repeater").strip()
    name = name[:16] or "Repeater"
    lat = _float_or_none(item.get("Lat"))
    lon = _float_or_none(item.get("Long"))
    distance = None
    if origin and lat is not None and lon is not None:
        distance = round(haversine_mi(origin[0], origin[1], lat, lon), 1)
    city = item.get("Nearest City") or ""
    state = item.get("State") or ""
    call = item.get("Callsign") or ""
    notes = " ".join(part for part in [call, "near" if city else "", city, state, item.get("Notes") or ""] if part).strip()
    return FinderEntry(
        id=f"rb-{call}-{freq:.5f}",
        name=name.upper(),
        freq_mhz=round(freq, 6),
        duplex=duplex,
        offset_mhz=offset,
        tmode=tone_mode,
        rtone=tone_value,
        ctone=tone_value,
        mode=mode,
        category="ham",
        distance_mi=distance,
        notes=notes,
        source="repeaterbook",
        lat=lat,
        lon=lon,
    )


def _parse_pl(value: str) -> tuple[str, float]:
    raw = value.strip()
    if not raw or raw.upper() in {"CSQ", "NONE", "0", "0.0"}:
        return "", 88.5
    if raw.upper().startswith("D") and raw[1:].isdigit():
        return "DTCS", 88.5
    try:
        return "Tone", float(raw)
    except ValueError:
        return "", 88.5


def _float_or_none(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def fetch_repeaterbook(
    state: str | None,
    lat: float | None,
    lon: float | None,
    transport: Transport | None = None,
) -> tuple[list[dict[str, Any]], str, str]:
    """Return (rows, status, detail). Never raises for network failure."""

    if not network_allowed():
        return [], "offline", "Network lookup is off. Showing built-in NOAA, GMRS, FRS, MURS, calling, marine, and airband tables."
    cache_key = re.sub(r"[^a-z0-9]+", "-", (state or "nearby").lower()).strip("-")
    cache_path = cache_dir() / f"repeaterbook-{cache_key}.json"
    if cache_path.exists() and time.time() - cache_path.stat().st_mtime < 60 * 60 * 24:
        try:
            cached = json.loads(cache_path.read_text())
            return cached.get("results") or [], "cache", f"Using cached RepeaterBook results for {state or 'this search'}."
        except (OSError, json.JSONDecodeError):
            pass

    rows, detail = _download_repeaters(state, lat, lon, transport)
    if rows:
        try:
            cache_path.write_text(json.dumps({"results": rows}))
        except OSError:
            pass
        return rows, "repeaterbook", detail
    if cache_path.exists():
        try:
            cached = json.loads(cache_path.read_text())
            return cached.get("results") or [], "stale-cache", "RepeaterBook did not respond. Showing the last saved cache plus built-in tables."
        except (OSError, json.JSONDecodeError):
            pass
    return [], "offline", detail


def _download_repeaters(state: str | None, lat: float | None, lon: float | None, transport: Transport | None) -> tuple[list[dict], str]:
    headers = {"User-Agent": "CHIRP/next ChirpDeck/1.0"}
    key = os.environ.get("REPEATERBOOK_API_KEY") or os.environ.get("CHIRPDECK_REPEATERBOOK_KEY")
    if key:
        headers["Authorization"] = f"Bearer {key}"
    urls: list[str] = []
    if state:
        slug = state.lower().replace(" ", "_")
        urls.append(f"https://data.chirpmyradio.com/rb/rb-united_states-{slug}.json.xz")
        query = {"country": "United States", "state": state}
        if key:
            query["apikey"] = key
        urls.append("https://www.repeaterbook.com/api/export.php?" + urllib.parse.urlencode(query))
    if lat is not None and lon is not None:
        prox = {"lat": f"{lat:.5f}", "lon": f"{lon:.5f}", "dist": "40"}
        if key:
            prox["apikey"] = key
        urls.append("https://www.repeaterbook.com/api/export.php?" + urllib.parse.urlencode(prox))

    last_detail = "RepeaterBook is unavailable right now. Built-in service tables are still listed."
    for url in urls:
        try:
            status, body = _http(url, headers, transport)
        except Exception as exc:  # noqa: BLE001 - network boundaries stay non-fatal
            last_detail = f"RepeaterBook request failed ({exc}). Built-in tables are shown."
            continue
        if status != 200:
            if status in {401, 403}:
                last_detail = (
                    "RepeaterBook declined the request. Set REPEATERBOOK_API_KEY for a live query. "
                    "Built-in NOAA, GMRS, FRS, MURS, calling, marine, and airband tables are shown."
                )
            else:
                last_detail = f"RepeaterBook returned HTTP {status}. Built-in tables are shown."
            continue
        payload = _decode_directory(body, url)
        if payload is None:
            last_detail = "RepeaterBook returned data ChirpDeck could not read. Built-in tables are shown."
            continue
        results = payload.get("results") if isinstance(payload, dict) else None
        if isinstance(results, list) and results:
            return results, f"RepeaterBook returned {len(results)} row(s) for {state or 'this location'}."
    return [], last_detail


def _decode_directory(body: bytes, url: str) -> dict | None:
    raw = body
    if url.endswith(".xz") or raw.startswith(b"\xfd7zXZ"):
        import lzma
        try:
            raw = lzma.decompress(raw)
        except lzma.LZMAError:
            return None
    try:
        data = json.loads(raw.decode())
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _http(url: str, headers: dict[str, str], transport: Transport | None) -> tuple[int, bytes]:
    if transport is not None:
        return transport(url, headers)
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=6) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read() if exc.fp else b""


def search(
    *,
    query: str,
    service: str,
    only_compatible: bool,
    radio: RadioProfile,
    limit: int = 160,
    transport: Transport | None = None,
    geocoder: Callable[[str], dict[str, Any] | None] | None = None,
) -> FinderResponse:
    place = resolve_place(query)
    if place is None and query.strip() and geocoder is not None:
        place = geocoder(query)
    elif place is None and query.strip() and network_allowed() and geocoder is None:
        place = geocode_online(query, transport)

    origin = (place["lat"], place["lon"]) if place and place.get("lat") is not None else None
    state = place.get("state") if place else None
    rows, status, detail = ([], "offline", "Type a city, ZIP, or coordinates to pull nearby repeaters. National service tables are listed below.")
    if query.strip():
        rows, status, detail = fetch_repeaterbook(state, place.get("lat") if place else None, place.get("lon") if place else None, transport)

    entries: list[FinderEntry] = []
    place_id = place.get("id") if place else None
    if place_id:
        for item in local_directory():
            if CURATED_AREA.get(item.id) == place_id:
                entries.append(item.model_copy(deep=True))
    elif origin:
        for item in local_directory():
            if item.lat is None or item.lon is None:
                continue
            distance = haversine_mi(origin[0], origin[1], item.lat, item.lon)
            if distance <= 80:
                copy = item.model_copy(deep=True)
                copy.distance_mi = round(distance, 1)
                entries.append(copy)

    for row in rows:
        mapped = repeater_from_item(row, origin)
        if mapped is not None:
            if origin and mapped.distance_mi is not None and mapped.distance_mi > 60:
                continue
            entries.append(mapped)

    nationals = apply_local_noaa_names(national_presets(), place_id)
    entries.extend(nationals)

    deduped: list[FinderEntry] = []
    seen: set[tuple] = set()
    for entry in entries:
        # Curated rows are inserted first, so they win over a later generic preset.
        loose = (round(entry.freq_mhz, 4), entry.duplex, entry.mode)
        if loose in seen:
            continue
        seen.add(loose)
        result = evaluate(radio, entry.freq_mhz, entry.mode)
        entry.compatible = result.supported
        entry.rx_only = result.rx_only or entry.rx_only
        entry.compatibility = result.reason
        if service != "all" and entry.category != service:
            continue
        if only_compatible and not entry.compatible:
            continue
        deduped.append(entry)

    deduped.sort(key=lambda item: (item.distance_mi is None, item.distance_mi or 0, item.freq_mhz, item.name))
    place_label = place.get("label") if place else None
    return FinderResponse(
        query=query,
        place_label=place_label,
        lat=place.get("lat") if place else None,
        lon=place.get("lon") if place else None,
        directory_status=status,
        directory_detail=detail,
        entries=deduped[:limit],
        radio_id=radio.id,
    )
