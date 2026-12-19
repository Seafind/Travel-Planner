"""路线智能体按交通偏好核查路段，保留高德证据与回退原因。"""

from datetime import date, timedelta
from threading import Lock
from time import monotonic

from ..services import amap_rest


_MODES = {
    "walk": "walk", "步行": "walk",
    "drive": "drive", "driving": "drive", "car": "drive", "自驾": "drive",
    "taxi": "drive", "打车": "drive",
    "bicycle": "bicycle", "bike": "bicycle", "cycle": "bicycle", "骑行": "bicycle",
}
_CACHE = {}
_CACHE_LOCK = Lock()
_CACHE_TTL = 240


class RouteAgent:
    """一次核算共享路段结果，各方案仍按自己的时间表查询公交。"""

    def __init__(self, city: str, day: str, preference: str, stats: dict, *, refresh: bool = False):
        self.city = city
        self.day = date.fromisoformat(day)
        self.preference = preference.lower()
        self.mode = _MODES.get(self.preference, "transit")
        self.stats = stats
        self.refresh = refresh
        self.routes = {}

    def lookup(self, origin: tuple, destination: tuple, mode: str, depart_minutes: int) -> dict:
        travel_day = self.day + timedelta(days=depart_minutes // 1440)
        hour, minute = divmod(depart_minutes % 1440, 60)
        travel_time = f"{hour:02d}:{minute:02d}"
        key = (mode, origin, destination)
        if mode == "transit":
            key += (self.city, travel_day, travel_time)
        if key in self.routes:
            self.stats["route_cache_hits"] += 1
            return dict(self.routes[key])

        with _CACHE_LOCK:
            entry = None if self.refresh else _CACHE.get(key)
        if entry and monotonic() - entry[0] < _CACHE_TTL:
            self.stats["route_cache_hits"] += 1
            self.routes[key] = entry[1]
            return dict(entry[1])

        self.stats["route_requests"] += 1
        if mode == "transit":
            route = amap_rest.transit_route(origin, destination, self.city, travel_day.isoformat(), travel_time)
        else:
            lookup = {"walk": amap_rest.walking_route, "drive": amap_rest.driving_route,
                      "bicycle": amap_rest.bicycling_route}[mode]
            route = lookup(origin, destination)

        self.routes[key] = route
        if route.get("status") == "verified":
            with _CACHE_LOCK:
                if len(_CACHE) >= 256 and key not in _CACHE:
                    del _CACHE[min(_CACHE, key=lambda item: _CACHE[item][0])]
                _CACHE[key] = (monotonic(), route)
        return dict(route)

    def leg(self, origin: dict, destination: dict, depart_minutes: int) -> dict:
        start = (origin["longitude"], origin["latitude"])
        end = (destination["longitude"], destination["latitude"])
        if start == end:
            return {
                "mode": self.mode, "status": "verified", "distance_meters": 0,
                "duration_seconds": 0, "walking_distance_meters": 0, "line_summary": "同一地点",
            }
        route = self.lookup(start, end, self.mode, depart_minutes)
        if self.mode == "transit" and route.get("status") != "verified":
            if amap_rest.haversine_meters(*start, *end) <= 1500:
                walking = self.lookup(start, end, "walk", depart_minutes)
                if walking.get("status") == "verified":
                    route = {**walking, "line_summary": "步行"}
        if route.get("status") == "verified" and self.preference in ("taxi", "打车"):
            route["line_summary"] = "打车"
        return route
