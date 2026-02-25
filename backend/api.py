"""
api.py — FastAPI application for the Vedic Astrology backend
Endpoints:
  POST /chart          → calculate chart from birth data
  POST /interpret      → generate phala (LLM interpretation)
  POST /interpret/stream → streaming phala
  GET  /health         → liveness check
"""

from __future__ import annotations
import os
import json
import base64
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

from chart_engine import calculate_chart
from interpretation import generate_interpretation, stream_interpretation, stream_prediction
from transit_engine import get_transit_data, get_upcoming_dashas

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Vedic Astrology API",
    description="Jyotish chart calculation + Claude-powered phala interpretation",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class BirthInput(BaseModel):
    birth_dt: str = Field(..., example="1990-06-15T10:30:00",
                          description="ISO-8601 birth datetime (local time)")
    lat: float = Field(..., ge=-90, le=90, example=28.6139, description="Latitude")
    lon: float = Field(..., ge=-180, le=180, example=77.2090, description="Longitude")
    timezone: str = Field("Asia/Kolkata", example="Asia/Kolkata")

    @field_validator("birth_dt")
    @classmethod
    def validate_dt(cls, v: str) -> str:
        from datetime import datetime
        try:
            datetime.fromisoformat(v)
        except ValueError:
            raise ValueError("birth_dt must be ISO-8601 format, e.g. 1990-06-15T10:30:00")
        return v


class InterpretInput(BaseModel):
    chart_data: dict[str, Any] = Field(..., description="ChartData dict from /chart endpoint")
    focus: list[str] | None = Field(
        None,
        example=["career", "health"],
        description="Topics to focus on (default: all)",
    )


class PredictInput(BaseModel):
    birth_dt: str = Field(..., description="ISO-8601 birth datetime")
    lat: float    = Field(..., ge=-90, le=90)
    lon: float    = Field(..., ge=-180, le=180)
    timezone: str = Field("Asia/Kolkata")
    chart_data: dict[str, Any] = Field(..., description="Natal chart from /chart")


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
async def health():
    return {"status": "ok", "service": "vedic-astrology-api"}


@app.post("/chart")
async def chart_endpoint(body: BirthInput):
    """
    Calculate the Vedic birth chart.
    Returns planet positions, yogas, shadbala, dasha, and divisional charts.
    """
    try:
        result = calculate_chart(
            birth_dt=body.birth_dt,
            lat=body.lat,
            lon=body.lon,
            timezone=body.timezone,
        )
        return result.to_dict()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/interpret")
async def interpret_endpoint(body: InterpretInput):
    """
    Generate natural language Jyotish interpretation (phala) using OCI GenAI.
    Pass the chart_data from the /chart response.
    """
    try:
        phala = generate_interpretation(body.chart_data, focus=body.focus)
        return {"phala": phala}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/interpret/stream")
async def interpret_stream_endpoint(body: InterpretInput):
    """
    Streaming version of /interpret — returns text/event-stream.
    """
    def generator():
        for chunk in stream_interpretation(body.chart_data, focus=body.focus):
            yield f"data: {base64.b64encode(chunk.encode()).decode()}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(generator(), media_type="text/event-stream")


@app.post("/predict/stream")
async def predict_stream_endpoint(body: PredictInput):
    """
    Streaming predictions: current transits + upcoming dashas → OCI GenAI forecast.
    """
    transits       = get_transit_data(body.chart_data, body.lat, body.lon, body.timezone)
    upcoming_dashas = get_upcoming_dashas(body.birth_dt, body.lat, body.lon, body.timezone)

    def generator():
        for chunk in stream_prediction(body.chart_data, transits, upcoming_dashas):
            yield f"data: {base64.b64encode(chunk.encode()).decode()}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(generator(), media_type="text/event-stream")


@app.post("/chart-and-interpret")
async def chart_and_interpret(body: BirthInput, focus: list[str] | None = None):
    """
    Convenience endpoint: calculate chart + generate interpretation in one call.
    """
    try:
        chart = calculate_chart(
            birth_dt=body.birth_dt,
            lat=body.lat,
            lon=body.lon,
            timezone=body.timezone,
        )
        chart_dict = chart.to_dict()

        phala = generate_interpretation(chart_dict, focus=focus)

        return {"chart": chart_dict, "phala": phala}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
