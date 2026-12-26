"""Distance and ETA calculation service.

ETA = preparation_minutes + travel_minutes (based on haversine distance).
"""

import math
from typing import Optional

# City center coordinates matching the Twiggy Genie dataset (6 cities)
CITY_CENTERS: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}

# Average urban delivery speed in km/h + base dispatch buffer (minutes)
AVG_SPEED_KMH = 22.0
BASE_HANDOFF_MINUTES = 4


def get_user_coords(city: str, lat: Optional[float] = None, lng: Optional[float] = None) -> tuple[float, float]:
    if lat is not None and lng is not None:
        return (lat, lng)
    for known_city, coords in CITY_CENTERS.items():
        if known_city.lower() == (city or "").strip().lower():
            return coords
    return CITY_CENTERS["Bengaluru"]


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    radius = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return round(radius * c, 2)


def calculate_travel_minutes(distance_km: float) -> int:
    # Multiply by 1.25 for urban road-network factor
    road_km = distance_km * 1.25
    minutes = (road_km / AVG_SPEED_KMH) * 60.0 + BASE_HANDOFF_MINUTES
    return max(5, int(math.ceil(minutes)))


def calculate_eta(
    prep_minutes: int,
    rest_lat: float,
    rest_lng: float,
    user_city: str,
    user_lat: Optional[float] = None,
    user_lng: Optional[float] = None,
) -> tuple[float, int]:
    """Return (distance_km, eta_minutes) where eta_minutes = prep_minutes + travel_time."""
    u_lat, u_lng = get_user_coords(user_city, user_lat, user_lng)
    distance_km = haversine_km(u_lat, u_lng, rest_lat, rest_lng)
    travel_minutes = calculate_travel_minutes(distance_km)
    return distance_km, int(prep_minutes) + travel_minutes
