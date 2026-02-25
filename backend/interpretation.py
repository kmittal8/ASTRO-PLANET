"""
interpretation.py — Phala + Predictions via Anthropic Claude
"""

from __future__ import annotations
import os
import json
from typing import Any

import anthropic

# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------

_client: anthropic.Anthropic | None = None

def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY environment variable not set")
        _client = anthropic.Anthropic(api_key=api_key)
    return _client


# ---------------------------------------------------------------------------
# Phala prompt
# ---------------------------------------------------------------------------

_PHALA_SYSTEM = """\
You are a Jyotish astrologer. Your ENTIRE response must use ONLY this format:

## Career
- Strong Saturn in H6 brings discipline in service roles (Saturn rules 6th, digbala)
- Sun-Jupiter in H11 favors income through authority (11th house gains)

## Health
- Moon in H7 in Aquarius may cause joint sensitivity (Moon rules watery constitution)

Rules:
1. Each topic is a ## heading
2. Every point is a "- " list item: [finding] ([classical reason])
3. Max 4 bullets per topic, each under 20 words
4. NO paragraphs, NO intro, NO conclusion
5. Only mention planets/yogas that appear in the chart data
"""

_YOGA_RULES = {
    "Gajakesari":                   "Jupiter in kendra from Moon — fame, wealth, intellect",
    "Budha-Aditya":                 "Sun+Mercury conjunction — intelligence, articulate speech",
    "Pancha Mahapurusha — Ruchaka": "Mars in own/exalt kendra — valor",
    "Pancha Mahapurusha — Bhadra":  "Mercury in own/exalt kendra — intelligence",
    "Pancha Mahapurusha — Hamsa":   "Jupiter in own/exalt kendra — wisdom",
    "Pancha Mahapurusha — Malavya": "Venus in own/exalt kendra — beauty, arts",
    "Pancha Mahapurusha — Shasha":  "Saturn in own/exalt kendra — discipline",
    "Viparita Raja":                "Lord of 6/8/12 in dusthana — rise after hardship",
    "Chandra-Mangala":              "Moon+Mars conjunction — financial acumen",
    "Vesi":                         "Planet in 2nd from Sun — eloquence",
    "Vasi":                         "Planet in 12th from Sun — service, diplomacy",
}


def _yoga_context(yogas: list[str]) -> str:
    lines = []
    for yoga in yogas:
        rule = next((v for k, v in _YOGA_RULES.items() if k.lower() in yoga.lower()), None)
        lines.append(f"  • {yoga}" + (f" — {rule}" if rule else ""))
    return "\n".join(lines) if lines else "  (none detected)"


def _shadbala_context(shadbala: dict[str, float]) -> str:
    if not shadbala:
        return "  (not calculated)"
    lines = []
    for planet, val in sorted(shadbala.items(), key=lambda x: -x[1]):
        strength = "strong" if val >= 1.0 else "weak" if val < 0.5 else "moderate"
        lines.append(f"  {planet}: {val:.2f} ({strength})")
    return "\n".join(lines)


_SIGN_LORD: dict[str, str] = {
    "Aries": "Mars", "Taurus": "Venus", "Gemini": "Mercury",
    "Cancer": "Moon", "Leo": "Sun", "Virgo": "Mercury",
    "Libra": "Venus", "Scorpio": "Mars", "Sagittarius": "Jupiter",
    "Capricorn": "Saturn", "Aquarius": "Saturn", "Pisces": "Jupiter",
}


def _house_lords_context(natal: dict) -> str:
    planets  = natal.get("planets", {})
    houses   = natal.get("houses", {})
    shadbala = natal.get("shadbala", {})
    lines = []
    for h_key in sorted(houses.keys(), key=lambda k: int(k[1:]) if k[1:].isdigit() else 99):
        h_data = houses[h_key]
        h_num  = int(h_key[1:]) if h_key[1:].isdigit() else 0
        if not h_num:
            continue
        sign  = h_data.get("sign", "")
        lord  = _SIGN_LORD.get(sign, "?")
        p_data     = planets.get(lord, {})
        lord_house = p_data.get("house", "?")
        sb_val     = shadbala.get(lord, 0)
        strength   = "strong" if sb_val >= 1.0 else "weak" if sb_val < 0.5 else "moderate"
        lines.append(f"  H{h_num} lord: {lord} (in H{lord_house}, {strength})")
    return "\n".join(lines) if lines else "  (not available)"


def _aspects_context(transits: dict) -> str:
    aspects = transits.get("aspects", [])
    if not aspects:
        return "  (none)"
    lines = []
    for a in aspects:
        planet   = a["transit_planet"]
        t_house  = transits.get("transits", {}).get(planet, {}).get("natal_house", "?")
        aspected = a["aspected_natal_house"]
        atype    = a["aspect_type"]
        there    = a.get("natal_planets_there", [])
        line     = f"  {planet} (H{t_house}) {atype} → natal H{aspected}"
        if there:
            line += f" [{', '.join(there)}]"
        lines.append(line)
    return "\n".join(lines) if lines else "  (none)"


def _build_phala_prompt(chart_data: dict, focus_str: str) -> str:
    planets  = chart_data.get("planets", {})
    dasha    = chart_data.get("dasha", {})
    first    = focus_str.split(",")[0].strip().title()
    return f"""
Lagna: {chart_data.get('lagna','?')} | Nakshatra: {chart_data.get('nakshatra','?')}

Planets:
{json.dumps({k: v.get('sign','') + ' H' + str(v.get('house','')) for k,v in planets.items()}, indent=2)}

Yogas:
{_yoga_context(chart_data.get('yogas', []))}

Shadbala:
{_shadbala_context(chart_data.get('shadbala', {}))}

Dasha: {dasha.get('maha_dasha','?')} MD / {dasha.get('antar_dasha','?')} AD (ends {dasha.get('antar_end','?')})

Topics: {focus_str}
Start with: ## {first}
"""


# ---------------------------------------------------------------------------
# Prediction prompt
# ---------------------------------------------------------------------------

_PREDICTION_SYSTEM = """\
You are a Jyotish astrologer giving time-bound predictions to someone with no astrology background.
Use ONLY this format:

## Next 3 Months
- [prediction] ([plain-English reason])

## Key Dates
- [Month Year]: [what this means for the person's life] ([brief reason in plain English])

## Watch Out For
- [practical caution] ([plain-English reason])

Language rules — strictly follow these:
- NEVER use raw abbreviations: write "major period" not "MD", "sub-period" not "AD", "sub-sub-period" not "PD"
- NEVER write bare house numbers: write "7th house (partnerships)" or just "partnerships area of life"
- Planet names are fine (Jupiter, Saturn, Venus etc.) but always follow with what they signify in context
- Good example: "Jupiter's sub-period ends March 28 — a stabilising cycle closes, making room for Venus to bring relationship and creative themes forward"
- Bad example: "Jupiter PD ends; Venus AD begins (Ketu MD activates H11)"
- Keep reasons short — one clause is enough, no need to list every technical factor
- Write as if explaining to a curious friend, not a student of astrology

Other rules:
1. ## headings and "- " bullets ONLY — no paragraphs
2. Max 4 bullets per section
3. Reference ONLY planets/dashas in the data below
4. Be specific with months (e.g. "March 2026", not "soon")
5. When a transit planet aspects a natal house, treat it as significant activation and describe the life theme affected
"""


def _build_prediction_prompt(natal: dict, transits: dict, upcoming_dashas: list) -> str:
    planets = natal.get("planets", {})
    dasha   = natal.get("dasha", {})

    t_lines = [
        f"  {p}: transiting natal H{i.get('natal_house','?')} ({i.get('transit_sign','?')})"
        for p, i in transits.get("transits", {}).items()
    ]
    c_lines = [
        f"  {c['transit_planet']} conjunct natal {c['natal_planet']} (orb {c['orb']:.1f}°)"
        for c in transits.get("conjunctions", [])
    ]
    d_lines = [
        f"  {d['md']} MD / {d['ad']} AD: {d['start']} → {d['end']}"
        for d in upcoming_dashas
    ]

    retrograde_notes = [
        f"  {p} (retrograde)" for p, i in transits.get("transits", {}).items()
        if i.get("retrograde")
    ]
    retro_block = ("Retrograde:\n" + "\n".join(retrograde_notes)) if retrograde_notes else ""

    return f"""
Natal: Lagna {natal.get('lagna','?')} | Nakshatra {natal.get('nakshatra','?')}
Planets: {json.dumps({k: v.get('sign','') + ' H' + str(v.get('house','')) for k,v in planets.items()})}

Running Dasha: {dasha.get('maha_dasha','?')} MD / {dasha.get('antar_dasha','?')} AD (ends {dasha.get('antar_end','?')})
Pratyantar: {dasha.get('pratyantar_dasha','?')} (ends {dasha.get('pratyantar_end','?')})

Shadbala (planetary strength):
{_shadbala_context(natal.get('shadbala', {}))}

Active Yogas:
{_yoga_context(natal.get('yogas', []))}

House Lords:
{_house_lords_context(natal)}

Current Transits (slow planets over natal chart):
{chr(10).join(t_lines) or '  (none)'}
{retro_block}
Transit Conjunctions (within 5°):
{chr(10).join(c_lines) or '  (none)'}

Transit Aspects (Vedic — 7th universal + special):
{_aspects_context(transits)}

Upcoming Antardashas:
{chr(10).join(d_lines) or '  (none)'}

Start with: ## Next 3 Months
"""


# ---------------------------------------------------------------------------
# Phala — sync + streaming
# ---------------------------------------------------------------------------

def generate_interpretation(chart_data: dict[str, Any], focus: list[str] | None = None) -> str:
    focus_str = ", ".join(focus) if focus else "career, relationships, health, finances, spirituality"
    prompt    = _build_phala_prompt(chart_data, focus_str)
    client    = _get_client()
    msg = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=600,
        system=_PHALA_SYSTEM,
        messages=[{"role": "user", "content": prompt}],
    )
    return msg.content[0].text


def stream_interpretation(chart_data: dict[str, Any], focus: list[str] | None = None):
    focus_str = ", ".join(focus) if focus else "career, relationships, health, finances, spirituality"
    prompt    = _build_phala_prompt(chart_data, focus_str)
    client    = _get_client()
    with client.messages.stream(
        model="claude-sonnet-4-6",
        max_tokens=600,
        system=_PHALA_SYSTEM,
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        for text in stream.text_stream:
            yield text


# ---------------------------------------------------------------------------
# Predictions — sync + streaming
# ---------------------------------------------------------------------------

def generate_prediction(natal: dict[str, Any], transits: dict, upcoming_dashas: list) -> str:
    prompt = _build_prediction_prompt(natal, transits, upcoming_dashas)
    client = _get_client()
    msg = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=600,
        system=_PREDICTION_SYSTEM,
        messages=[{"role": "user", "content": prompt}],
    )
    return msg.content[0].text


def stream_prediction(natal: dict[str, Any], transits: dict, upcoming_dashas: list):
    prompt = _build_prediction_prompt(natal, transits, upcoming_dashas)
    client = _get_client()
    with client.messages.stream(
        model="claude-sonnet-4-6",
        max_tokens=600,
        system=_PREDICTION_SYSTEM,
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        for text in stream.text_stream:
            yield text
