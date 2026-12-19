"""地理距离与初排估时。实时核算使用路线智能体返回的路段。"""

from typing import Any, List, Optional, Tuple

from ..models.schemas import TripRequest
from . import amap_rest


def _coord_of(obj: Any) -> Optional[Tuple[float, float]]:
    if obj is None:
        return None
    loc = getattr(obj, "location", None)
    if loc is None and isinstance(obj, dict):
        loc = obj.get("location")
    if loc is None:
        return None
    lng = loc.get("longitude") if isinstance(loc, dict) else getattr(loc, "longitude", None)
    lat = loc.get("latitude") if isinstance(loc, dict) else getattr(loc, "latitude", None)
    try:
        lng_f, lat_f = float(lng), float(lat)
    except (TypeError, ValueError):
        return None
    if lng_f == 0 and lat_f == 0:
        return None
    return (lng_f, lat_f)


def _dist_m(a: Optional[Tuple[float, float]], b: Optional[Tuple[float, float]]) -> float:
    if not a or not b:
        return 1e9
    return amap_rest.haversine_meters(a[0], a[1], b[0], b[1])


def _center(points: List[Tuple[float, float]]) -> Optional[Tuple[float, float]]:
    if not points:
        return None
    return (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))


def estimate_travel_minutes(request: TripRequest, a: Optional[Tuple[float, float]], b: Optional[Tuple[float, float]]) -> int:
    if not a or not b:
        return 20
    meters = _dist_m(a, b)
    pref = request.transportation or ""
    if any(k in pref for k in ("打车", "自驾", "出租")):
        speed, wait = 22.0, 4.0
    elif "骑行" in pref or "自行车" in pref:
        speed, wait = 12.0, 2.0
    elif "步行" in pref:
        speed, wait = 4.5, 0.0
    else:
        speed, wait = 14.0, 8.0
    return int(meters / 1000.0 / speed * 60.0 + wait)
