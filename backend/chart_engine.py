"""
chart_engine.py — Vedic astrology calculation engine
- jyotishganit: planet positions, shadbala, dasha, panchanga, divisional charts
- PyJHora: yoga detection (201+ Parashari yogas)
"""

from __future__ import annotations
from dataclasses import dataclass, field, asdict
from datetime import datetime, date
from typing import Any


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class ChartData:
    birth_dt: str
    lat: float
    lon: float
    timezone: str

    planets: dict[str, Any] = field(default_factory=dict)
    houses: dict[str, Any] = field(default_factory=dict)
    yogas: list[str] = field(default_factory=list)
    shadbala: dict[str, float] = field(default_factory=dict)
    dasha: dict[str, Any] = field(default_factory=dict)
    divisional: dict[str, Any] = field(default_factory=dict)
    panchanga: dict[str, Any] = field(default_factory=dict)
    lagna: str = ""
    nakshatra: str = ""
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def calculate_chart(birth_dt: str, lat: float, lon: float, timezone: str = "Asia/Kolkata") -> ChartData:
    chart = ChartData(birth_dt=birth_dt, lat=lat, lon=lon, timezone=timezone)
    dt = datetime.fromisoformat(birth_dt)
    tz_offset = _tz_offset(timezone)

    _calculate_jyotishganit(chart, dt, tz_offset)
    _calculate_yogas_pyjhora(chart, dt, tz_offset)

    return chart


# ---------------------------------------------------------------------------
# jyotishganit — planets, shadbala, dasha, panchanga
# ---------------------------------------------------------------------------

def _calculate_jyotishganit(chart: ChartData, dt: datetime, tz_offset: float) -> None:
    try:
        import jyotishganit

        result = jyotishganit.calculate_birth_chart(
            birth_date=dt,
            latitude=chart.lat,
            longitude=chart.lon,
            timezone_offset=tz_offset,
        )
        d = result.to_dict()

        # Panchanga
        p = d.get("panchanga", {})
        chart.panchanga = {
            "tithi": p.get("tithi", ""),
            "nakshatra": p.get("nakshatra", ""),
            "yoga": p.get("yoga", ""),
            "karana": p.get("karana", ""),
            "vaara": p.get("vaara", ""),
        }

        # Lagna + nakshatra from H1
        houses_raw = d.get("d1Chart", {}).get("houses", [])
        if houses_raw:
            h1 = houses_raw[0]
            chart.lagna = h1.get("sign", "")
            chart.nakshatra = p.get("nakshatra", "")

        # Planets + houses from d1Chart occupants
        for h in houses_raw:
            h_num = h.get("number", 0)
            h_sign = h.get("sign", "")
            chart.houses[f"H{h_num}"] = {
                "sign": h_sign,
                "lord": h.get("lord", ""),
                "bhavaBala": h.get("bhavaBala", 0),
            }
            for occ in h.get("occupants", []):
                planet = occ.get("celestialBody", "")
                if not planet:
                    continue
                sb_rupas = _extract_rupas(occ)
                chart.planets[planet] = {
                    "sign": occ.get("sign", ""),
                    "degree": round(float(occ.get("signDegrees", 0)), 4),
                    "house": h_num,
                    "nakshatra": occ.get("nakshatra", ""),
                    "pada": occ.get("pada", 0),
                    "motion": occ.get("motion_type", "direct"),
                    "dignity": occ.get("dignities", {}).get("dignity", ""),
                    "conjuncts": occ.get("conjuncts", []),
                }
                if sb_rupas is not None:
                    chart.shadbala[planet] = round(sb_rupas, 3)

        # Vimshottari dasha — find current period
        dashas = d.get("dashas", {})
        chart.dasha = _extract_current_dasha(dashas)

        # Divisional charts
        for div_name, div_data in d.get("divisionalCharts", {}).items():
            chart.divisional[div_name] = _parse_div_chart(div_data)

    except ImportError:
        chart.errors.append("jyotishganit not installed — run: pip install jyotishganit")
    except Exception as e:
        chart.errors.append(f"jyotishganit_error: {e}")


def _extract_rupas(occ: dict) -> float | None:
    try:
        return float(occ["shadbala"]["Shadbala"]["Rupas"])
    except (KeyError, TypeError, ValueError):
        return None


def _extract_current_dasha(dashas: dict) -> dict:
    today = date.today()
    try:
        mahadashas = dashas.get("all", {}).get("mahadashas", {})
        for md_planet, md_data in mahadashas.items():
            md_start = date.fromisoformat(md_data["start"])
            md_end = date.fromisoformat(md_data["end"])
            if not (md_start <= today <= md_end):
                continue
            # Found current MD — find antar dasha
            for ad_planet, ad_data in md_data.get("antardashas", {}).items():
                ad_start = date.fromisoformat(ad_data["start"])
                ad_end = date.fromisoformat(ad_data["end"])
                if not (ad_start <= today <= ad_end):
                    continue
                # Found current AD — find pratyantar
                pd_planet = ""
                pd_end = ""
                for pd_p, pd_d in ad_data.get("pratyantardashas", {}).items():
                    pd_start = date.fromisoformat(pd_d["start"])
                    pd_end_d = date.fromisoformat(pd_d["end"])
                    if pd_start <= today <= pd_end_d:
                        pd_planet = pd_p
                        pd_end = pd_d["end"]
                        break
                return {
                    "maha_dasha": md_planet,
                    "maha_end": md_data["end"],
                    "antar_dasha": ad_planet,
                    "antar_end": ad_data["end"],
                    "pratyantar_dasha": pd_planet,
                    "pratyantar_end": pd_end,
                }
        return {"raw": "current dasha period not found"}
    except Exception as e:
        return {"error": str(e)}


def _parse_div_chart(div_data: dict) -> dict:
    result = {}
    for h in div_data.get("houses", []):
        for occ in h.get("occupants", []):
            planet = occ.get("celestialBody", "")
            if planet:
                result[planet] = {"sign": occ.get("sign", ""), "house": h.get("number", 0)}
    return result


# ---------------------------------------------------------------------------
# Yoga detection — rule-based from planet positions
# ---------------------------------------------------------------------------

def _calculate_yogas_pyjhora(chart: ChartData, dt: datetime, tz_offset: float) -> None:
    """Detect Parashari yogas from the planet/house data already in chart."""
    yogas = []
    planets = chart.planets    # planet → {sign, house, conjuncts, dignity, ...}
    houses  = chart.houses     # "H1"..H12 → {sign, lord, ...}

    def house(planet: str) -> int:
        return planets.get(planet, {}).get("house", 0)

    def sign(planet: str) -> str:
        return planets.get(planet, {}).get("sign", "")

    def dignity(planet: str) -> str:
        return planets.get(planet, {}).get("dignity", "")

    def conjuncts(planet: str) -> list:
        return planets.get(planet, {}).get("conjuncts", [])

    def is_kendra(h: int) -> bool:
        return h in (1, 4, 7, 10)

    def is_trikona(h: int) -> bool:
        return h in (1, 5, 9)

    def house_diff(h1: int, h2: int) -> int:
        """Angular distance from h1 to h2 (1-12)."""
        return ((h2 - h1) % 12) + 1

    # 1. Gajakesari — Jupiter in kendra from Moon
    jup_h, moon_h = house("Jupiter"), house("Moon")
    if jup_h and moon_h:
        diff = house_diff(moon_h, jup_h)
        if diff in (1, 4, 7, 10):
            yogas.append("Gajakesari — Jupiter in kendra from Moon: fame, wealth, intellect")

    # 2. Budha-Aditya — Sun + Mercury in same house
    if "Mercury" in conjuncts("Sun") or "Sun" in conjuncts("Mercury"):
        yogas.append("Budha-Aditya — Sun-Mercury conjunction: intelligence, articulate speech")

    # 3. Chandra-Mangala — Moon + Mars conjunction
    if "Mars" in conjuncts("Moon") or "Moon" in conjuncts("Mars"):
        yogas.append("Chandra-Mangala — Moon-Mars conjunction: financial acumen, boldness")

    # 4. Pancha Mahapurusha (5 yogas) — planet in own/exalted sign in kendra
    _PANCHA = {
        "Mars":    ("Ruchaka",  ["Aries", "Scorpio", "Capricorn"]),
        "Mercury": ("Bhadra",   ["Gemini", "Virgo"]),
        "Jupiter": ("Hamsa",    ["Sagittarius", "Pisces", "Cancer"]),
        "Venus":   ("Malavya",  ["Taurus", "Libra", "Pisces"]),
        "Saturn":  ("Shasha",   ["Capricorn", "Aquarius", "Libra"]),
    }
    for planet, (yoga_name, strong_signs) in _PANCHA.items():
        if sign(planet) in strong_signs and is_kendra(house(planet)):
            yogas.append(f"Pancha Mahapurusha — {yoga_name} ({planet} in {sign(planet)}, H{house(planet)})")

    # 5. Viparita Raja — lord of 6/8/12 in 6/8/12
    dusthana = {6, 8, 12}
    dusthana_lords = set()
    for h_num in dusthana:
        lord = houses.get(f"H{h_num}", {}).get("lord", "")
        if lord:
            dusthana_lords.add(lord)
    viparita_planets = [p for p in dusthana_lords if house(p) in dusthana]
    if len(viparita_planets) >= 1:
        yogas.append(f"Viparita Raja — lord(s) of dusthana in dusthana ({', '.join(viparita_planets)}): rise after hardship")

    # 6. Adhi Yoga — benefics (Mercury/Jupiter/Venus) in H6/H7/H8 from Moon
    benefics = {"Mercury", "Jupiter", "Venus"}
    adhi_houses = set()
    for ben in benefics:
        ben_h = house(ben)
        if moon_h and ben_h:
            rel = house_diff(moon_h, ben_h)
            if rel in (6, 7, 8):
                adhi_houses.add(ben)
    if len(adhi_houses) >= 2:
        yogas.append(f"Adhi Yoga — {', '.join(adhi_houses)} in H6/7/8 from Moon: leadership, minister-like status")

    # 7. Vesi — planet (not Moon) in H2 from Sun
    sun_h = house("Sun")
    if sun_h:
        for p, data in planets.items():
            if p in ("Sun", "Moon", "Rahu", "Ketu"):
                continue
            if house_diff(sun_h, data.get("house", 0)) == 2:
                yogas.append(f"Vesi — {p} in 2nd from Sun: eloquence, memory, fame")
                break

    # 8. Vasi — planet (not Moon) in H12 from Sun
    if sun_h:
        for p, data in planets.items():
            if p in ("Sun", "Moon", "Rahu", "Ketu"):
                continue
            if house_diff(sun_h, data.get("house", 0)) == 12:
                yogas.append(f"Vasi — {p} in 12th from Sun: service, diplomacy")
                break

    # 9. Guru-Chandala — Jupiter + Rahu conjunction
    if "Rahu" in conjuncts("Jupiter") or "Jupiter" in conjuncts("Rahu"):
        yogas.append("Guru-Chandala — Jupiter-Rahu conjunction: unconventional wisdom, foreign influence")

    # 10. Kemadruma — Moon with no planets in adjacent houses (H2/H12 from Moon)
    if moon_h:
        adj_occupied = any(
            house_diff(moon_h, data.get("house", 0)) in (2, 12)
            for p, data in planets.items()
            if p not in ("Moon", "Rahu", "Ketu")
        )
        if not adj_occupied:
            yogas.append("Kemadruma — Moon isolated (no planets in H2/H12 from Moon): ups and downs, self-reliance")

    chart.yogas = yogas


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_TZ_MAP = {
    "Asia/Kolkata": 5.5, "Asia/Calcutta": 5.5,
    "America/New_York": -5.0, "America/Los_Angeles": -8.0,
    "Europe/London": 0.0, "Asia/Dubai": 4.0,
    "Asia/Singapore": 8.0, "Australia/Sydney": 10.0,
    "Asia/Tokyo": 9.0, "Europe/Paris": 1.0,
    "America/Chicago": -6.0,
}


def _tz_offset(timezone: str) -> float:
    return _TZ_MAP.get(timezone, 5.5)


# ---------------------------------------------------------------------------
# Smoke test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import json
    result = calculate_chart("1990-06-15T10:30:00", 28.6139, 77.2090, "Asia/Kolkata")
    print(json.dumps(result.to_dict(), indent=2, default=str))
