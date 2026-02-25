"""
transit_engine.py — Current transits + upcoming dasha extraction
"""

from __future__ import annotations
from datetime import date, datetime
from typing import Any

# Slow planets that matter for transit analysis
_SLOW_PLANETS = {"Saturn", "Jupiter", "Rahu", "Ketu", "Mars"}

# Vedic special aspects (beyond the universal 7th-house aspect every planet has)
_SPECIAL_ASPECTS: dict[str, list[int]] = {
    "Mars":    [4, 8],
    "Jupiter": [5, 9],
    "Saturn":  [3, 10],
    "Rahu":    [5, 9],
    "Ketu":    [5, 9],
}


# ---------------------------------------------------------------------------
# Transit calculation
# ---------------------------------------------------------------------------

def get_transit_data(natal_chart: dict[str, Any], lat: float, lon: float, timezone: str) -> dict:
    """
    Calculate today's planet positions and find which natal houses they occupy.
    Returns:
      {
        transits: { planet: { natal_house, natal_sign, transit_sign, transit_degree } },
        conjunctions: [ { transit_planet, natal_planet, orb } ]
      }
    """
    try:
        import jyotishganit
        from chart_engine import _tz_offset, _extract_rupas

        tz_offset = _tz_offset(timezone)
        today_dt = datetime.now()

        result = jyotishganit.calculate_birth_chart(
            birth_date=today_dt,
            latitude=lat,
            longitude=lon,
            timezone_offset=tz_offset,
        )
        d = result.to_dict()

        # Build today's planet positions: planet → {sign, degree, house}
        today_planets: dict[str, dict] = {}
        for h in d.get("d1Chart", {}).get("houses", []):
            h_num = h.get("number", 0)
            for occ in h.get("occupants", []):
                planet = occ.get("celestialBody", "")
                if planet:
                    today_planets[planet] = {
                        "sign":   occ.get("sign", ""),
                        "degree": round(float(occ.get("signDegrees", 0)), 2),
                        "house":  h_num,
                        "motion": occ.get("motion", "direct"),
                    }

        natal_planets = natal_chart.get("planets", {})
        natal_houses  = natal_chart.get("houses", {})

        # For each slow planet, find which NATAL house it's transiting
        # (which natal house has the same sign as the transit planet's current sign)
        sign_to_natal_house: dict[str, int] = {}
        for h_key, h_data in natal_houses.items():
            h_num = int(h_key[1:]) if h_key.startswith("H") else 0
            sign_to_natal_house[h_data.get("sign", "")] = h_num

        transits: dict[str, dict] = {}
        for planet in _SLOW_PLANETS:
            if planet not in today_planets:
                continue
            tp = today_planets[planet]
            natal_house = sign_to_natal_house.get(tp["sign"], 0)
            transits[planet] = {
                "transit_sign":   tp["sign"],
                "transit_degree": tp["degree"],
                "natal_house":    natal_house,
                "natal_sign":     tp["sign"],
                "retrograde":     tp.get("motion", "direct").lower() not in ("direct", ""),
            }

        # Conjunctions: transit planet within ±5° of a natal planet (absolute longitude)
        def abs_lon(sign: str, degree: float) -> float:
            signs = ["Aries","Taurus","Gemini","Cancer","Leo","Virgo",
                     "Libra","Scorpio","Sagittarius","Capricorn","Aquarius","Pisces"]
            idx = signs.index(sign) if sign in signs else 0
            return idx * 30.0 + degree

        conjunctions = []
        for t_planet, t_data in today_planets.items():
            if t_planet not in _SLOW_PLANETS:
                continue
            t_lon = abs_lon(t_data["sign"], t_data["degree"])
            for n_planet, n_data in natal_planets.items():
                n_lon = abs_lon(n_data.get("sign", "Aries"), n_data.get("degree", 0))
                diff = abs(t_lon - n_lon) % 360
                orb = min(diff, 360 - diff)
                if orb <= 5.0:
                    conjunctions.append({
                        "transit_planet": t_planet,
                        "natal_planet":   n_planet,
                        "orb":            round(orb, 2),
                    })

        # Vedic aspects: build natal house → planets map, then check aspect targets
        natal_house_planets: dict[int, list[str]] = {}
        for n_planet, n_data in natal_planets.items():
            h = n_data.get("house", 0)
            if h:
                natal_house_planets.setdefault(int(h), []).append(n_planet)

        aspects = []
        for planet, t_data in transits.items():
            transit_h = t_data["natal_house"]
            if not transit_h:
                continue
            # Universal 7th + special aspects for this planet
            offsets = [7] + _SPECIAL_ASPECTS.get(planet, [])
            for offset in offsets:
                aspected_h = (transit_h - 1 + offset - 1) % 12 + 1
                planets_there = natal_house_planets.get(aspected_h, [])
                aspects.append({
                    "transit_planet":       planet,
                    "aspected_natal_house": aspected_h,
                    "aspect_type":          f"{offset}th aspect",
                    "natal_planets_there":  planets_there,
                })

        return {"transits": transits, "conjunctions": conjunctions, "aspects": aspects}

    except ImportError:
        return {"transits": {}, "conjunctions": [], "aspects": [], "error": "jyotishganit not installed"}
    except Exception as e:
        return {"transits": {}, "conjunctions": [], "aspects": [], "error": str(e)}


# ---------------------------------------------------------------------------
# Upcoming dasha periods
# ---------------------------------------------------------------------------

def get_upcoming_dashas(birth_dt: str, lat: float, lon: float, timezone: str, n: int = 6) -> list[dict]:
    """
    Walk the full Vimshottari dasha tree forward from today and return
    the next N antardasha periods with MD/AD labels and start/end dates.
    """
    try:
        import jyotishganit
        from chart_engine import _tz_offset

        dt = datetime.fromisoformat(birth_dt)
        tz_offset = _tz_offset(timezone)

        result = jyotishganit.calculate_birth_chart(
            birth_date=dt,
            latitude=lat,
            longitude=lon,
            timezone_offset=tz_offset,
        )
        d = result.to_dict()
        mahadashas = d.get("dashas", {}).get("all", {}).get("mahadashas", {})

        today = date.today()
        upcoming = []

        for md_planet, md_data in mahadashas.items():
            md_end = date.fromisoformat(md_data["end"])
            if md_end < today:
                continue
            for ad_planet, ad_data in md_data.get("antardashas", {}).items():
                ad_end   = date.fromisoformat(ad_data["end"])
                ad_start = date.fromisoformat(ad_data["start"])
                if ad_end < today:
                    continue
                upcoming.append({
                    "md":    md_planet,
                    "ad":    ad_planet,
                    "start": ad_data["start"],
                    "end":   ad_data["end"],
                })
                if len(upcoming) >= n:
                    break
            if len(upcoming) >= n:
                break

        return upcoming

    except Exception as e:
        return [{"error": str(e)}]
