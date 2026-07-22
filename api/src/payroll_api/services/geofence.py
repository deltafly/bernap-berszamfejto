"""Geofence — clock-in lokáció-ellenőrzés.

A mobile app a clock-in-nel együtt elküldi a GPS-koordinátákat.
Ez a service ellenőrzi hogy a dolgozó valóban a munkahelyén volt-e
(work_location-on belül).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from math import asin, cos, radians, sin, sqrt
from typing import Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class GeofenceCheck:
    status: str                            # 'inside' / 'outside' / 'no_gps' / 'no_location_set'
    work_location_id: Optional[UUID] = None
    work_location_name: Optional[str] = None
    distance_meters: Optional[int] = None  # távolság a központtól
    radius_meters: Optional[int] = None    # az adott munkahely engedélyezett sugara


def _haversine_distance_meters(
    lat1: Decimal, lng1: Decimal, lat2: Decimal, lng2: Decimal
) -> int:
    """Két GPS-koordináta közötti haversine-távolság méterben."""
    R = 6_371_000  # Föld sugara méterben
    lat1_r = radians(float(lat1))
    lng1_r = radians(float(lng1))
    lat2_r = radians(float(lat2))
    lng2_r = radians(float(lng2))
    dlat = lat2_r - lat1_r
    dlng = lng2_r - lng1_r
    a = sin(dlat / 2) ** 2 + cos(lat1_r) * cos(lat2_r) * sin(dlng / 2) ** 2
    c = 2 * asin(sqrt(a))
    return int(R * c)


async def validate_clock_in_location(
    session: AsyncSession,
    company_id: UUID,
    gps_lat: Optional[Decimal],
    gps_lng: Optional[Decimal],
) -> GeofenceCheck:
    """Egy clock-in lokációját ellenőrzi a cég bejegyzett munkahelyei ellen.

    Visszaadja a legközelebbi munkahelyet és státuszt:
      - inside: a munkavállaló a megengedett körben van
      - outside: kívül a köröktől
      - no_gps: nincs GPS-koordináta (manuális clock-in)
      - no_location_set: a cégnek nincs egyetlen aktív work_location-je sem
    """
    if gps_lat is None or gps_lng is None:
        return GeofenceCheck(status="no_gps")

    # Csak a koordinátákkal rendelkező aktív munkahelyeket vesszük figyelembe —
    # a geofence-opcionális (NULL center_lat/lng) helyek nem ellenőrzendők.
    rows = await session.execute(text("""
        SELECT id, name, center_lat, center_lng, radius_meters
          FROM work_location
         WHERE company_id = :cid
           AND is_active
           AND center_lat IS NOT NULL
           AND center_lng IS NOT NULL
    """), {"cid": str(company_id)})
    locations = list(rows.mappings())
    if not locations:
        return GeofenceCheck(status="no_location_set")

    # A legközelebbi munkahely megkeresése
    best: Optional[GeofenceCheck] = None
    best_dist = None
    for loc in locations:
        dist = _haversine_distance_meters(
            gps_lat, gps_lng,
            Decimal(str(loc["center_lat"])), Decimal(str(loc["center_lng"])),
        )
        if best_dist is None or dist < best_dist:
            best_dist = dist
            inside = dist <= int(loc["radius_meters"])
            best = GeofenceCheck(
                status="inside" if inside else "outside",
                work_location_id=UUID(str(loc["id"])),
                work_location_name=loc["name"],
                distance_meters=dist,
                radius_meters=int(loc["radius_meters"]),
            )

    return best
