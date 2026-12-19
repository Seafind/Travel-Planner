"""高德 Web 服务 REST 封装。

路径规划 2.0（步行 / 公交公交联程）、周边搜索、POI 详情、地理编码与路线 URI。
原版 backend 的 amap_service 只封装了 STDIO MCP，本模块供新增接口复用同一个 AMAP_API_KEY。
"""

from __future__ import annotations

import math
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

import requests

from ..config import get_settings

AMAP_REST_BASE = "https://restapi.amap.com"
_AMAP_LOCK = threading.Lock()
_LAST_CALL = 0.0
MIN_CALL_INTERVAL = 0.34


def _key() -> str:
    key = get_settings().amap_api_key
    if not key:
        raise ValueError("AMAP_API_KEY 未配置")
    return key


def _now_time() -> str:
    return datetime.now().strftime("%H:%M:%S")


def _to_int(value: Any) -> Optional[int]:
    try:
        if value in (None, "", []):
            return None
        return int(round(float(value)))
    except (TypeError, ValueError):
        return None


def _to_float(value: Any) -> Optional[float]:
    try:
        if value in (None, "", []):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _points_from_polyline(polyline: str) -> List[List[float]]:
    points: List[List[float]] = []
    if not polyline:
        return points
    for pair in polyline.split(";"):
        if "," not in pair:
            continue
        lng_s, lat_s = pair.split(",", 1)
        lng, lat = _to_float(lng_s), _to_float(lat_s)
        if lng is None or lat is None:
            continue
        points.append([round(lng, 6), round(lat, 6)])
    return points


def _request_json(path: str, params: Dict[str, Any], timeout: float = 8.0) -> Dict[str, Any]:
    """带全局 QPS 节流与限流重试的高德 REST 请求。"""
    global _LAST_CALL
    params = {k: v for k, v in params.items() if v not in (None, "")}
    params["key"] = _key()
    last_data: Dict[str, Any] = {}
    for attempt in range(3):
        with _AMAP_LOCK:
            wait = MIN_CALL_INTERVAL - (time.time() - _LAST_CALL)
            if wait > 0:
                time.sleep(wait)
            _LAST_CALL = time.time()
            response = requests.get(f"{AMAP_REST_BASE}{path}", params=params, timeout=timeout)
        response.raise_for_status()
        data = response.json()
        last_data = data if isinstance(data, dict) else {}
        info = str(last_data.get("info") or "").upper()
        limited = "QPS" in info or "LIMIT" in info or "EXCEED" in info or "TOO MANY" in info
        if str(last_data.get("status")) == "1" or not limited:
            return last_data
        time.sleep(0.5 * (attempt + 1))
    return last_data


def _failed(mode: str, reason: str) -> Dict[str, Any]:
    return {
        "mode": mode,
        "status": "pending",
        "status_reason": reason,
        "duration_seconds": None,
        "distance_meters": None,
        "walking_distance_meters": None,
        "transfers": None,
        "line_summary": {
            "walk": "步行",
            "transit": "公交换乘",
            "drive": "驾车",
            "bicycle": "骑行",
        }.get(mode, "步行"),
        "steps": [],
        "polylines": [],
        "query_time": _now_time(),
        "source": {
            "walk": "amap-walking",
            "transit": "amap-transit",
            "drive": "amap-driving",
            "bicycle": "amap-bicycling",
        }.get(mode, "amap-walking"),
        "raw_info": reason,
    }


def haversine_meters(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    radius = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(d_lambda / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def walking_route(
    origin: Tuple[float, float],
    destination: Tuple[float, float],
    query_time: Optional[str] = None,
) -> Dict[str, Any]:
    """高德路径规划 2.0 步行。origin/destination 为 (lng, lat)。"""
    try:
        data = _request_json(
            "/v5/direction/walking",
            {
                "origin": f"{origin[0]:.6f},{origin[1]:.6f}",
                "destination": f"{destination[0]:.6f},{destination[1]:.6f}",
                "show_fields": "cost,polyline",
            },
        )
        paths = (data.get("route") or {}).get("paths") or []
        if str(data.get("status")) != "1" or not paths:
            info = data.get("info") or "路线接口未返回可用方案"
            return _failed("walk", f"未查到步行路线：{info}")

        path = paths[0]
        cost = path.get("cost") or {}
        duration = _to_int(cost.get("duration"))
        distance = _to_int(path.get("distance"))
        steps: List[Dict[str, Any]] = []
        polylines: List[List[List[float]]] = []
        for step in path.get("steps") or []:
            step_cost = step.get("cost") or {}
            points = _points_from_polyline(step.get("polyline") or "")
            if points:
                polylines.append(points)
            steps.append(
                {
                    "instruction": step.get("instruction") or "",
                    "distance_meters": _to_int(step.get("step_distance") or step.get("distance")),
                    "duration_seconds": _to_int(step_cost.get("duration") or step.get("duration")),
                }
            )

        result = _failed("walk", "")
        result.update(
            {
                "status": "verified" if duration is not None else "pending",
                "status_reason": "" if duration is not None else "步行路线响应缺少耗时字段",
                "duration_seconds": duration,
                "distance_meters": distance,
                "walking_distance_meters": distance,
                "transfers": 0,
                "line_summary": "步行",
                "steps": steps,
                "polylines": polylines,
                "query_time": query_time or _now_time(),
                "raw_info": "",
            }
        )
        return result
    except Exception as exc:  # noqa: BLE001
        return _failed("walk", f"步行路线接口失败（{type(exc).__name__}）")


def _short_line_name(name: str) -> str:
    return name.split("(")[0].split("（")[0].strip() or name


def transit_route(
    origin: Tuple[float, float],
    destination: Tuple[float, float],
    city: str,
    date: str,
    depart_time: str,
) -> Dict[str, Any]:
    """高德公交联程规划（transit/integrated），返回耗时、步行距离、换乘与分段几何。"""
    try:
        hhmm = depart_time.replace(":", "")[:4]
        data = _request_json(
            "/v3/direction/transit/integrated",
            {
                "origin": f"{origin[0]:.6f},{origin[1]:.6f}",
                "destination": f"{destination[0]:.6f},{destination[1]:.6f}",
                "city": city,
                "cityd": city,
                "date": date,
                "time": hhmm,
            },
            timeout=10.0,
        )
        transits = (data.get("route") or {}).get("transits") or []
        if str(data.get("status")) != "1" or not transits:
            info = data.get("info") or "路线接口未返回可用公交方案"
            return _failed("transit", f"未查到公交路线：{info}")

        transit = transits[0]
        duration = _to_int(transit.get("duration"))
        distance = _to_int(transit.get("distance"))
        walking_distance = _to_int(transit.get("walking_distance"))
        polylines: List[List[List[float]]] = []
        line_names: List[str] = []
        steps: List[Dict[str, Any]] = []
        transit_segments = 0

        for segment in transit.get("segments") or []:
            walking = segment.get("walking") or {}
            if walking:
                walk_points: List[List[float]] = []
                for step in walking.get("steps") or []:
                    points = _points_from_polyline(step.get("polyline") or "")
                    if points:
                        walk_points.extend(points)
                if len(walk_points) >= 1:
                    polylines.append(walk_points)
                walk_dist = _to_int(walking.get("distance")) or 0
                walk_dur = _to_int(walking.get("duration")) or 0
                if walk_dist or walk_dur:
                    steps.append(
                        {
                            "instruction": f"步行 {walk_dist} 米",
                            "distance_meters": walk_dist,
                            "duration_seconds": walk_dur,
                            "kind": "walking",
                        }
                    )
            bus = segment.get("bus") or {}
            buslines = bus.get("buslines") if isinstance(bus.get("buslines"), list) else []
            if buslines:
                line = buslines[0] or {}
                transit_segments += 1
                name = _short_line_name(str(line.get("name") or "公交"))
                line_names.append(name)
                points = _points_from_polyline(line.get("polyline") or "")
                if points:
                    polylines.append(points)
                steps.append(
                    {
                        "instruction": name,
                        "distance_meters": _to_int(line.get("distance")),
                        "duration_seconds": _to_int(line.get("duration")),
                        "kind": "transit",
                        "departure_stop": (line.get("departure_stop") or {}).get("name"),
                        "arrival_stop": (line.get("arrival_stop") or {}).get("name"),
                    }
                )

        summary_parts = list(line_names)
        if summary_parts:
            line_summary = " → ".join(summary_parts[:4])
        else:
            line_summary = "公交方案"

        result = _failed("transit", "")
        result.update(
            {
                "status": "verified" if duration is not None else "pending",
                "status_reason": "" if duration is not None else "公交路线响应缺少耗时字段",
                "duration_seconds": duration,
                "distance_meters": distance,
                "walking_distance_meters": walking_distance,
                "transfers": max(0, transit_segments - 1) if transit_segments else None,
                "line_summary": line_summary,
                "steps": steps,
                "polylines": polylines,
                "query_time": _now_time(),
                "raw_info": "",
            }
        )
        return result
    except Exception as exc:  # noqa: BLE001
        return _failed("transit", f"公交路线接口失败（{type(exc).__name__}）")


def _parse_v5_path_route(data: Dict[str, Any], mode: str) -> Dict[str, Any]:
    """解析 v5 驾车 / 骑行路线（paths[0]）。"""
    paths = (data.get("route") or {}).get("paths") or []
    if str(data.get("status")) != "1" or not paths:
        info = data.get("info") or "路线接口未返回可用方案"
        return _failed(mode, f"未查到路线：{info}")
    path = paths[0]
    cost = path.get("cost") or {}
    duration = _to_int(cost.get("duration") or path.get("duration"))
    distance = _to_int(path.get("distance"))
    steps: List[Dict[str, Any]] = []
    polylines: List[List[List[float]]] = []
    for step in path.get("steps") or []:
        step_cost = step.get("cost") or {}
        points = _points_from_polyline(step.get("polyline") or "")
        if points:
            polylines.append(points)
        steps.append(
            {
                "instruction": step.get("instruction") or "",
                "distance_meters": _to_int(step.get("step_distance") or step.get("distance")),
                "duration_seconds": _to_int(step_cost.get("duration") or step.get("duration")),
            }
        )
    result = _failed(mode, "")
    result.update(
        {
            "status": "verified" if duration is not None else "pending",
            "status_reason": "" if duration is not None else "路线响应缺少耗时字段",
            "duration_seconds": duration,
            "distance_meters": distance,
            "walking_distance_meters": 0 if mode in ("drive", "bicycle") else distance,
            "transfers": 0,
            "line_summary": "驾车" if mode == "drive" else "骑行",
            "steps": steps,
            "polylines": polylines,
            "query_time": _now_time(),
            "raw_info": "",
            "taxi_cost": _to_float((data.get("route") or {}).get("taxi_cost")),
        }
    )
    return result


def driving_route(origin: Tuple[float, float], destination: Tuple[float, float]) -> Dict[str, Any]:
    """高德路径规划 2.0 驾车（用于打车/自驾偏好）。"""
    try:
        data = _request_json(
            "/v5/direction/driving",
            {
                "origin": f"{origin[0]:.6f},{origin[1]:.6f}",
                "destination": f"{destination[0]:.6f},{destination[1]:.6f}",
                "show_fields": "cost,polyline",
            },
        )
        return _parse_v5_path_route(data, "drive")
    except Exception as exc:  # noqa: BLE001
        return _failed("drive", f"驾车路线接口失败（{type(exc).__name__}）")


def bicycling_route(origin: Tuple[float, float], destination: Tuple[float, float]) -> Dict[str, Any]:
    """高德路径规划 2.0 骑行。"""
    try:
        data = _request_json(
            "/v5/direction/bicycling",
            {
                "origin": f"{origin[0]:.6f},{origin[1]:.6f}",
                "destination": f"{destination[0]:.6f},{destination[1]:.6f}",
                "show_fields": "cost,polyline",
            },
        )
        return _parse_v5_path_route(data, "bicycle")
    except Exception as exc:  # noqa: BLE001
        return _failed("bicycle", f"骑行路线接口失败（{type(exc).__name__}）")


def geocode(address: str, city: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """地址转坐标，返回 {name, longitude, latitude, address}。"""
    try:
        data = _request_json(
            "/v3/geocode/geo",
            {"address": address, "city": city or ""},
        )
        geocodes = data.get("geocodes") or []
        if str(data.get("status")) != "1" or not geocodes:
            return None
        item = geocodes[0]
        lng_s, lat_s = str(item.get("location") or "").split(",", 1)
        lng, lat = _to_float(lng_s), _to_float(lat_s)
        if lng is None or lat is None:
            return None
        return {
            "name": address,
            "longitude": lng,
            "latitude": lat,
            "address": item.get("formatted_address") or address,
        }
    except Exception:  # noqa: BLE001
        return None


class PlaceSearchError(RuntimeError):
    """高德地点查询未能提供可用的响应。"""


def _parse_pois(data: dict) -> list[dict]:
    pois = []
    for item in data.get("pois") or []:
        if not isinstance(item, dict):
            continue
        lng_s, _, lat_s = str(item.get("location") or "").partition(",")
        lng, lat = _to_float(lng_s), _to_float(lat_s)
        if lng is None or lat is None or not (-180 <= lng <= 180 and -90 <= lat <= 90):
            continue
        business = item.get("business") if isinstance(item.get("business"), dict) else {}
        pois.append({
            "id": str(item.get("id") or ""),
            "parent_id": str(item.get("parent") or ""),
            "name": str(item.get("name") or ""),
            "address": str(item.get("address") or ""),
            "type": str(item.get("type") or ""),
            "typecode": str(item.get("typecode") or ""),
            "longitude": lng,
            "latitude": lat,
            "distance_meters": _to_int(item.get("distance")) or 0,
            "open_today": str(business.get("opentime_today") or ""),
            "rating": str(business.get("rating") or ""),
            "keytag": str(business.get("keytag") or ""),
            "cost": str(business.get("cost") or ""),
            "tel": str(item.get("tel") or ""),
        })
    return pois


def around_search(
    location: Tuple[float, float],
    radius: int = 800,
    keywords: str = "",
    types: str = "",
    limit: int = 10,
    *,
    strict: bool = False,
) -> List[Dict[str, Any]]:
    """高德周边搜索，返回带坐标的 POI 列表。"""
    try:
        data = _request_json(
            "/v5/place/around",
            {
                "location": f"{location[0]:.6f},{location[1]:.6f}",
                "radius": max(100, min(int(radius), 50000)),
                "keywords": keywords,
                "types": types,
                "page_size": max(1, min(int(limit), 25)),
                "show_fields": "business",
            },
        )
        if str(data.get("status")) != "1":
            raise PlaceSearchError("高德周边查询暂不可用。")
        return _parse_pois(data)
    except Exception as exc:
        if strict:
            raise PlaceSearchError("高德周边查询暂不可用。") from exc
        return []


def place_detail(poi_id: str, *, include_photos: bool = False) -> Dict[str, Any]:
    """高德 POI 详情 2.0，补充营业时间、电话等开放依据。"""
    try:
        data = _request_json(
            "/v5/place/detail",
            {"id": poi_id, "show_fields": "business,photos" if include_photos else "business"},
        )
        if str(data.get("status")) != "1":
            return {}
        pois = data.get("pois") or []
        if not pois:
            return {}
        item = pois[0]
        business = item.get("business") if isinstance(item.get("business"), dict) else {}
        lng = lat = None
        if item.get("location"):
            lng_s, lat_s = str(item.get("location")).split(",", 1)
            lng, lat = _to_float(lng_s), _to_float(lat_s)
        return {
            "id": str(item.get("id") or poi_id),
            "name": str(item.get("name") or ""),
            "city": item.get("cityname") if isinstance(item.get("cityname"), str) else "",
            "photos": item.get("photos") or [],
            "parent_id": str(item.get("parent") or ""),
            "keytag": str(business.get("keytag") or ""),
            "address": str(item.get("address") or ""),
            "type": str(item.get("type") or ""),
            "longitude": lng,
            "latitude": lat,
            "opentime_today": str(business.get("opentime_today") or ""),
            "tel": str(item.get("tel") or ""),
            "rating": str(business.get("rating") or ""),
        }
    except Exception:  # noqa: BLE001
        return {}


def place_text(keywords: str, city: str, limit: int = 3) -> List[Dict[str, Any]]:
    """高德关键词搜索（v5/place/text），返回带坐标的候选 POI。"""
    try:
        data = _request_json(
            "/v5/place/text",
            {
                "keywords": keywords,
                "region": city,
                "city_limit": "true",
                "page_size": max(1, min(int(limit), 10)),
                "show_fields": "business",
            },
        )
        if str(data.get("status")) != "1":
            return []
        return _parse_pois(data)
    except Exception:  # noqa: BLE001
        return []


def build_route_uri(
    origin_name: str,
    origin: Tuple[float, float],
    destination_name: str,
    destination: Tuple[float, float],
    mode: str = "walk",
) -> str:
    """生成高德官方网页路线 URI，仅包含公开起终点、名称与出行方式。"""
    uri_mode = {
        "walk": "walk",
        "transit": "bus",
        "bus": "bus",
        "drive": "drive",
        "taxi": "drive",
        "bicycle": "ride",
        "bike": "ride",
    }.get(mode, "bus")
    origin_part = f"{origin[0]:.6f},{origin[1]:.6f},{quote(origin_name or '起点')}"
    dest_part = f"{destination[0]:.6f},{destination[1]:.6f},{quote(destination_name or '终点')}"
    return (
        "https://uri.amap.com/navigation"
        f"?from={origin_part}&to={dest_part}&mode={uri_mode}"
        "&policy=1&src=lab5-travel-planner&coordinate=gaode&callnative=0"
    )


def sleep_brief(seconds: float = 0.0) -> None:
    if seconds > 0:
        time.sleep(seconds)
