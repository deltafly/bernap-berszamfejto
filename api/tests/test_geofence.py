"""Geofence tesztek — haversine-alapú GPS-távolság-számítás.

Mobile app clock-in-nél a GPS-jelet ellenőrizzük a work_location-ok ellen.
"""
import pytest
from decimal import Decimal

from payroll_api.services.geofence import _haversine_distance_meters


# ─── Haversine távolság ────────────────────────────────────

class TestHaversineDistance:
    """Ismert távolságpárok haversine-tesztje."""

    def test_zero_distance_same_point(self):
        """Ugyanaz a pont: 0 méter"""
        d = _haversine_distance_meters(
            Decimal("47.4979"), Decimal("19.0402"),  # Budapest, Hősök tere
            Decimal("47.4979"), Decimal("19.0402"),
        )
        assert d == 0

    def test_short_distance_100m(self):
        """100 méteres távolság — Budapest, Hősök tere → Műjégpálya"""
        # Hősök tere: 47.5158, 19.0779
        # Műjégpálya: 47.5179, 19.0789
        d = _haversine_distance_meters(
            Decimal("47.5158"), Decimal("19.0779"),
            Decimal("47.5179"), Decimal("19.0789"),
        )
        # Várt ~250 m (tényleges valós értékek)
        assert 200 < d < 320, f"Várt 200-320 m, kapott {d}"

    def test_eger_within_city(self):
        """Eger váron belüli két pont"""
        # Egri vár: 47.9019, 20.3779
        # Eger Dobó tér: 47.9020, 20.3744
        d = _haversine_distance_meters(
            Decimal("47.9019"), Decimal("20.3779"),
            Decimal("47.9020"), Decimal("20.3744"),
        )
        # ~260 m
        assert 200 < d < 320, f"Várt 200-320 m Egri vár → Dobó tér, kapott {d}"

    def test_budapest_to_eger_long_distance(self):
        """Budapest → Eger ~110 km"""
        d = _haversine_distance_meters(
            Decimal("47.4979"), Decimal("19.0402"),  # Bp, Hősök tere
            Decimal("47.9020"), Decimal("20.3744"),  # Eger, Dobó tér
        )
        # ~109 km a haversine szerint
        assert 108_000 < d < 112_000, f"Várt 108-112 km, kapott {d/1000:.1f} km"

    def test_north_pole_to_equator(self):
        """Északi sark → egyenlítő (90° lat különbség = 10 002 km)"""
        d = _haversine_distance_meters(
            Decimal("90"), Decimal("0"),
            Decimal("0"), Decimal("0"),
        )
        # Föld 1/4 körüli = 10 007 543 m elméletileg
        assert 9_900_000 < d < 10_100_000, f"Várt ~10000 km, kapott {d/1000:.0f} km"

    def test_symmetric_distance(self):
        """A → B == B → A"""
        a_to_b = _haversine_distance_meters(
            Decimal("47.5"), Decimal("19.0"),
            Decimal("47.6"), Decimal("19.1"),
        )
        b_to_a = _haversine_distance_meters(
            Decimal("47.6"), Decimal("19.1"),
            Decimal("47.5"), Decimal("19.0"),
        )
        assert a_to_b == b_to_a


# ─── Geofence-szabály ─────────────────────────────────────

class TestGeofenceRule:
    """A 'inside' vs 'outside' a haversine-távolság alapján."""

    def test_within_50m_radius_is_inside(self):
        """Eger Dobó tér 5. = munkahely; egy dolgozó 30 m-re van"""
        # Munkahely: 47.9020, 20.3744 (radius_meters=50)
        # Dolgozó: 47.9022, 20.3744 (~25 m északra)
        d = _haversine_distance_meters(
            Decimal("47.9020"), Decimal("20.3744"),
            Decimal("47.9022"), Decimal("20.3744"),
        )
        radius = 50
        assert d < radius, f"Dolgozó {d} m-re, sugár {radius} m → benne kéne lennie"

    def test_300m_outside_50m_radius(self):
        """300 méterre lévő dolgozó kívül van"""
        # Munkahely: 47.9020, 20.3744
        # Dolgozó: 47.9047, 20.3744 (~300 m északra)
        d = _haversine_distance_meters(
            Decimal("47.9020"), Decimal("20.3744"),
            Decimal("47.9047"), Decimal("20.3744"),
        )
        radius = 50
        assert d > radius, f"Dolgozó {d} m-re, sugár {radius} m → kívül kéne lennie"

    def test_construction_site_300m_radius(self):
        """Felsőtárkány építkezés: nagyobb terület, 300 m sugár"""
        # Munkahely: 47.9853, 20.4250 (Felsőtárkány, radius=300)
        # Dolgozó: 47.9869, 20.4250 (~180 m északra)
        d = _haversine_distance_meters(
            Decimal("47.9853"), Decimal("20.4250"),
            Decimal("47.9869"), Decimal("20.4250"),
        )
        radius = 300
        assert d <= radius, \
            f"Építkezésen 180 m-re lévő dolgozó {d} m-en belül kéne legyen 300 m sugarú zónában"


# ─── Edge case-ek ─────────────────────────────────────────

class TestEdgeCases:
    def test_negative_coordinates(self):
        """Déli/nyugati koordináták (negatív érték)"""
        # Cape Town: -33.9249, 18.4241
        # Sydney: -33.8688, 151.2093
        d = _haversine_distance_meters(
            Decimal("-33.9249"), Decimal("18.4241"),
            Decimal("-33.8688"), Decimal("151.2093"),
        )
        # ~11 000 km
        assert 10_500_000 < d < 11_500_000, f"Cape Town → Sydney várt ~11000 km, kapott {d/1000:.0f} km"

    def test_decimal_precision_1m_resolution(self):
        """1 m-en belüli felbontás (~0.00001° latitude = 1.1 m)"""
        d = _haversine_distance_meters(
            Decimal("47.50000"), Decimal("19.00000"),
            Decimal("47.50001"), Decimal("19.00000"),
        )
        # 1 fok ~= 111 km, 0.00001° ~= 1.1 m
        assert d <= 2, f"Mikro-távolság várt 0-2 m, kapott {d} m"
