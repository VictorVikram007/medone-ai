"""LLM tool layer for MedChat.

Defines the tools the chat model may call and executes them. Each execution
returns two things:

  * a plain-JSON result fed back to the model so it can talk about it, and
  * optionally a UI "action" collected for the frontend (rendered as doctor
    cards, a geolocation prompt, or an outgoing video call).

The LLM function-calling loops (Groq and Gemini) live in ai/services.py;
keyless fallback routing (no GROQ_API_KEY / GEMINI_API_KEY) also calls these
executors directly so the demo works without any external dependency.
Declarations below are plain JSON Schema — Gemini takes them as-is; the Groq
loop wraps each in {"type": "function", "function": <decl>} (OpenAI format).
"""
from __future__ import annotations

from typing import Any

# ---------------------------------------------------------------------------
# Tool declarations (Gemini function-calling schema)
# ---------------------------------------------------------------------------

TOOL_DECLARATIONS: list[dict[str, Any]] = [
    {
        "name": "search_doctors",
        "description": (
            "Search the platform's verified doctor directory. Use when the user "
            "wants to find, see, or book a doctor. Optionally filter by "
            "speciality and/or city. When the user's location is known (see the "
            "[Context] block), pass latitude and longitude so the nearest doctors "
            "come first with their distance."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "speciality": {"type": "string", "description": "e.g. Cardiologist, Dermatologist"},
                "city": {"type": "string", "description": "City or town name"},
                "latitude": {"type": "number", "description": "User's latitude, if known"},
                "longitude": {"type": "number", "description": "User's longitude, if known"},
            },
        },
    },
    {
        "name": "request_location",
        "description": (
            "Ask the user's device for their current location. Use when you need "
            "to find doctors near the user and no city was given."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "start_video_call",
        "description": (
            "Start a video call with a specific doctor from the directory. Only "
            "use after the user clearly asked to connect/call and you know which "
            "doctor (use search_doctors first)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "doctor_id": {"type": "string", "description": "The doctor's id from search_doctors"},
            },
            "required": ["doctor_id"],
        },
    },
]


# ---------------------------------------------------------------------------
# Executors
# ---------------------------------------------------------------------------

def _doctor_payload(d) -> dict[str, Any]:
    # Matches the camelCase shape FindDoctor.tsx renders (types.ts Doctor).
    return {
        "id": str(d.pk),
        "name": d.name,
        "speciality": d.speciality or "",
        "hospitalName": d.hospital_name or "",
        "city": d.city or "",
        "latitude": d.latitude,
        "longitude": d.longitude,
        "status": d.status or "",
    }


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle (haversine) distance in kilometres."""
    from math import asin, cos, radians, sin, sqrt

    dlat, dlng = radians(lat2 - lat1), radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return 2 * 6371.0 * asin(sqrt(a))


def search_doctors(speciality: str | None = None, city: str | None = None,
                   latitude: float | None = None, longitude: float | None = None) -> dict[str, Any]:
    """Query approved doctors (same visibility gate as /api/doctors/).

    With the user's coordinates, results are ordered nearest-first and carry
    `distanceKm`; if no doctor matches the named city, the nearest doctors
    (for the speciality, if given) are returned instead of nothing.
    """
    from clinical.models import Doctor
    from core.models import VerificationStatus

    base = Doctor.objects.filter(verification_status=VerificationStatus.APPROVED)
    if speciality:
        base = base.filter(speciality__icontains=speciality.strip())
    qs = base.filter(city__icontains=city.strip()) if city else base
    near = latitude is not None and longitude is not None
    if near and city and not qs.exists():
        qs = base                                    # nobody in that city: nearest instead
    rows = list(qs)
    if near:
        def dist(d):
            if d.latitude is None or d.longitude is None:
                return float("inf")
            return distance_km(float(latitude), float(longitude), d.latitude, d.longitude)
        rows.sort(key=dist)
    doctors = []
    for d in rows[:5]:
        p = _doctor_payload(d)
        if near and d.latitude is not None and d.longitude is not None:
            p["distanceKm"] = round(distance_km(float(latitude), float(longitude), d.latitude, d.longitude), 1)
        doctors.append(p)
    return {"count": len(doctors), "doctors": doctors}


def execute_tool(name: str, args: dict[str, Any], actions: list[dict[str, Any]]) -> dict[str, Any]:
    """Run one tool call; append any UI action to `actions`; return the model-facing result."""
    if name == "search_doctors":
        def num(v):
            try:
                return float(v) if v is not None else None
            except (TypeError, ValueError):
                return None
        result = search_doctors(args.get("speciality"), args.get("city"),
                                num(args.get("latitude")), num(args.get("longitude")))
        if result["doctors"]:
            actions.append({"type": "doctors", "doctors": result["doctors"]})
        return result

    if name == "request_location":
        actions.append({"type": "requestLocation"})
        return {
            "status": "requested",
            "note": "The app is asking the user for their location. Tell the user to allow the browser prompt; their location will arrive in the next message.",
        }

    if name == "start_video_call":
        from clinical.models import Doctor
        from core.models import VerificationStatus

        doctor = (
            Doctor.objects.filter(pk=args.get("doctor_id"), verification_status=VerificationStatus.APPROVED)
            .first()
        )
        if not doctor:
            return {"status": "error", "note": "Doctor not found or not approved."}
        payload = _doctor_payload(doctor)
        actions.append({"type": "startCall", "doctor": payload})
        return {"status": "calling", "doctor": payload, "note": "The app is opening the video call now."}

    return {"status": "error", "note": f"Unknown tool: {name}"}
