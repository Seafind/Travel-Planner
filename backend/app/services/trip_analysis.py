"""行程时刻核算、降雨判断与周边室内备选排序。

全部时间核算以秒进行，展示时取整到分钟。路径耗时来自高德路径规划 2.0，
降雨概率来自 Open-Meteo 逐小时数据；同一请求内相同起终点、模式与出发时刻复用路线结果。
"""

from __future__ import annotations

import copy
import json
import math
import re
import time
from datetime import datetime
from threading import Lock
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from . import amap_rest
from .day_allocation import visit_minutes
from .sight_priority import prominence
from .itinerary_timeline import build_timeline, parse_hhmm
from ..agents.attraction_agent import AttractionAgent, classify_indoor
from ..agents.route_agent import RouteAgent
from ..agents.weather_agent import WeatherAgent
from ..models.itinerary import AnalyzeRequest

_CACHE_LOCK = Lock()

def _straight_meters(a: Dict[str, Any], b: Dict[str, Any]) -> float:
    return amap_rest.haversine_meters(a["longitude"], a["latitude"], b["longitude"], b["latitude"])


def plan_blockers(plan: dict) -> list[dict]:
    """自然语言和建议方案共用的应用条件。"""
    blockers = [{"status": "reject", "badge": "日程过满", "reason": issue["message"]}
                for issue in plan.get("issues", [])]
    for stop in plan["stops"]:
        if stop["reservation_status"] == "late":
            blockers.append({
                "status": "reject", "badge": "预约冲突",
                "reason": f"{stop['name']}预计比最迟到达时间晚 {stop['late_minutes']} 分钟。",
                "late_minutes": stop["late_minutes"],
            })
        elif stop["reservation_status"] == "pending":
            blockers.append({
                "status": "pending", "badge": "预约时间—",
                "reason": f"{stop['name']}的预约到达时间—。",
            })
    if plan["totals"]["pending_legs"]:
        blockers.append({
            "status": "pending", "badge": "路线—",
            "reason": f"有 {plan['totals']['pending_legs']} 段路线缺少可核验的耗时。",
        })
    return sorted(blockers, key=lambda blocker: blocker["status"] != "reject")


def _evaluate_option(plan: dict, baseline: dict, following_index: int) -> dict:
    """使用共同约束决定可应用性，另外展示下一站的时刻变化。"""
    following = plan["stops"][following_index:]
    stop = next((item for item in following if item["reservation"]), None)
    stop = stop or (following[0] if following else plan["stops"][-1])
    booking = stop["reservation"]
    old_stop = next((item for item in baseline["stops"] if item["id"] == stop["id"]), None)
    reason = "各项路线和预约已核算。"
    if stop["arrive"]:
        reason = f"预计 {stop['arrive']} 到达{stop['name']}。"
        if booking and stop["slack_minutes"] is not None:
            reason += f"预约余量 {stop['slack_minutes']} 分钟。"
        elif old_stop and old_stop["arrive_seconds"] is not None:
            delta = stop["arrive_seconds"] - old_stop["arrive_seconds"]
            if delta > 0:
                reason += f"比原计划晚 {math.ceil(delta / 60)} 分钟。"
    blockers = plan_blockers(plan)
    return {
        "status": "ok", "badge": "可行", "reason": reason,
        "arrival_at_next": stop["arrive"], "next_name": stop["name"],
        "next_latest": booking["latest_arrival"] if booking else None,
        "slack_minutes": stop["slack_minutes"], "late_minutes": stop["late_minutes"],
        **(blockers[0] if blockers else {}),
    }


def _removal_option(ctx: dict, baseline: dict, inputs: list[dict], index: int, offset: int) -> dict:
    target = baseline["stops"][index]
    remaining = inputs[:index - offset] + inputs[index - offset + 1:]
    plan = build_timeline(ctx, remaining)
    reserved = bool(target["reservation"])
    label = f"从行程移除{target['name']}" if reserved else f"跳过{target['name']}"
    return {
        "id": "drop-reservation" if reserved else "skip", "label": label,
        "replaced_stop_id": target["id"], "replaced_stop_name": target["name"],
        "meta": "仅更新本行程，场馆预约仍由旅客自行处理。" if reserved else "从上一站直接前往下一站。",
        **_evaluate_option(plan, baseline, index),
        "plan": plan,
    }


def check_opening(date: str, opening: str, stop: Dict[str, Any]) -> str:
    """按已知的开放时段核对游览时段。"""
    if opening.strip() in {"休息", "暂停营业", "闭馆", "不营业"}:
        return "closed"
    ranges = re.findall(r"(\d{1,2}:\d{2})\s*[-~–—至]\s*(\d{1,2}:\d{2})", opening)
    if (not ranges and opening.strip() != "全天开放") or not stop.get("arrive") or not stop.get("depart"):
        return "pending"
    if opening.strip() == "全天开放":
        return "open"
    arrive_seconds, depart_seconds = stop.get("arrive_seconds"), stop.get("depart_seconds")
    if arrive_seconds is None or depart_seconds is None:
        return "pending"
    visit_start = stop.get("visit_start_seconds") or arrive_seconds
    arrive, depart = visit_start / 60, depart_seconds / 60
    if any(parse_hhmm(start) <= arrive < depart <= parse_hhmm(end) for start, end in ranges):
        return "open"
    if any(parse_hhmm(start) >= parse_hhmm(end) for start, end in ranges):
        return "pending"
    return "closed"


def _analyze_trip_uncached(request: AnalyzeRequest, *, refresh: bool = False) -> Dict[str, Any]:
    """主入口：核算基线行程、生成降雨/预约提示、周边备选与跳过方案。"""
    started = time.time()
    stats = {"route_requests": 0, "route_cache_hits": 0, "nearby_requests": 0, "detail_requests": 0, "geocode_requests": 0}
    generated_at = datetime.now().strftime("%H:%M:%S")

    # 1. 起点解析
    start_input = request.start_location
    if getattr(request, "start_from_first_stop", False) and request.stops:
        first_stop = request.stops[0]
        start_input = type(start_input)(
            name=first_stop.name,
            address=first_stop.address or "",
            longitude=first_stop.longitude,
            latitude=first_stop.latitude,
        )
    if start_input.longitude is None or start_input.latitude is None:
        stats["geocode_requests"] += 1
        geo = amap_rest.geocode(start_input.name or start_input.address, request.city)
        if not geo:
            return {
                "success": False,
                "message": f"无法定位计划出发地：{start_input.name}",
                "city": request.city,
                "date": request.date,
                "start_time": request.start_time,
                "transport": request.transport,
                "threshold": request.threshold,
                "baseline": None,
                "alerts": [],
                "weather": {"status": "unavailable", "hours": [], "updated_at": generated_at},
                "candidates": [],
                "skip": None,
                "meta": {"generated_at": generated_at, "query_counts": stats},
            }
        start_lng, start_lat, start_addr = geo["longitude"], geo["latitude"], geo["address"]
    else:
        start_lng, start_lat, start_addr = start_input.longitude, start_input.latitude, start_input.address or ""

    start_node = {
        "id": "start",
        "name": start_input.name or "计划出发地",
        "address": start_addr,
        "longitude": start_lng,
        "latitude": start_lat,
        "category": start_input.category or "计划出发地",
        "description": "",
        "indoor": True,
        "indoor_confidence": "confirmed",
        "photo_url": None,
    }

    # 天气和路线智能体为同一个计划提供证据。
    weather_raw = WeatherAgent().hourly(request.city, request.date, start_lng, start_lat, refresh=refresh)
    day_hours = weather_raw.get("hours") or []

    threshold = max(0, min(100, int(request.threshold)))
    stop_inputs = [stop.model_dump() for stop in request.stops]

    ctx = {
        "city": request.city,
        "date": request.date,
        "start_time": request.start_time,
        "start_minutes": parse_hhmm(request.start_time),
        "transport": request.transport,
        "threshold": threshold,
        "weather_hours": day_hours,
        "start_node": start_node,
        "start_from_first_stop": request.start_from_first_stop,
        "meals": [meal.model_dump() for meal in request.meals],
        "route_agent": RouteAgent(request.city, request.date, request.transport, stats, refresh=refresh),
        "stats": stats,
    }

    baseline = build_timeline(ctx, stop_inputs)

    # 3. 提示
    alerts: List[Dict[str, Any]] = [
        {"type": "schedule", "level": "warn", "stop_id": issue["code"], "stop_name": "当日行程",
         "title": issue["message"], "detail": issue["message"]}
        for issue in baseline["issues"]
    ]

    reservation_skip = None
    start_offset = 0 if request.start_from_first_stop and stop_inputs else 1
    affected_index: Optional[int] = None  # baseline.stops 下标（含起点）
    affected_input_index: Optional[int] = None
    for i, stop in enumerate(baseline["stops"][start_offset:], start=start_offset):
        if stop["rain_hit"]:
            if stop.get("reservation"):
                alerts.append(
                    {
                        "type": "rain",
                        "level": "warn",
                        "locked": True,
                        "stop_id": stop["id"],
                        "stop_name": stop["name"],
                        "title": f"{stop['rain_window']} 降雨概率 {stop['rain_probability']}%",
                        "detail": f"{stop['name']}为已预约景点，按预约照常前往；如不去可在调整中放弃预约。",
                        "window": stop["rain_window"],
                        "probability": stop["rain_probability"],
                    }
                )
            else:
                alerts.append(
                    {
                        "type": "rain",
                        "level": "warn",
                        "locked": False,
                        "stop_id": stop["id"],
                        "stop_name": stop["name"],
                        "title": f"{stop['rain_window']} 降雨概率 {stop['rain_probability']}%",
                        "detail": f"{stop['name']}为户外项目，活动时段 {stop['arrive']}–{stop['depart']} 与降雨窗口重叠。",
                        "window": stop["rain_window"],
                        "probability": stop["rain_probability"],
                    }
                )
                if affected_index is None:
                    affected_index = i
                    affected_input_index = i - start_offset
        if stop["reservation_status"] == "late":
            alerts.append(
                {
                    "type": "reservation",
                    "level": "danger",
                    "stop_id": stop["id"],
                    "stop_name": stop["name"],
                    "title": f"预约冲突 · 预计 {stop['arrive']} 到达",
                    "detail": f"预约 {stop['reservation']['time']}，最迟 {stop['reservation']['latest_arrival']} 到达，按当前路线迟到 {stop['late_minutes']} 分钟。",
                    "late_minutes": stop["late_minutes"],
                }
            )
        elif stop["reservation_status"] == "pending" and stop["reservation"]:
            alerts.append(
                {
                    "type": "reservation",
                    "level": "warn",
                    "stop_id": stop["id"],
                    "stop_name": stop["name"],
                    "title": "预约可达性—",
                    "detail": f"前往{stop['name']}的路段缺少耗时，无法核算是否赶得上 {stop['reservation']['time']} 的预约。",
                    "late_minutes": None,
                }
            )
        elif stop["indoor_confidence"] == "pending" and weather_raw.get("status") == "ok":
            alerts.append(
                {
                    "type": "indoor",
                    "level": "neutral",
                    "stop_id": stop["id"],
                    "stop_name": stop["name"],
                    "title": "室内外属性未标注",
                    "detail": f"{stop['name']}未匹配到明确的室内或户外类别，未自动计入降雨提醒。",
                }
            )

    # 4. 周边备选：支持指定任意景点调整；未指定时下雨优先给出受影响的户外站点
    candidates: List[Dict[str, Any]] = []
    skip_plan = None
    nearby_time = None
    nearby_error = ""
    target_index: Optional[int] = None
    target_input_index: Optional[int] = None
    target_reserved = False
    replacement_mode = "optional"
    requested_target_id = str(getattr(request, "target_stop_id", "") or "").strip()
    if requested_target_id:
        for i, st in enumerate(baseline["stops"][start_offset:], start=start_offset):
            if st["id"] == requested_target_id and st.get("kind") not in ("hotel", "start"):
                target_index = i
                target_input_index = i - start_offset
                target_reserved = bool(st.get("reservation"))
                replacement_mode = "rain" if st.get("rain_hit") else "manual"
                break
    if target_index is None and not requested_target_id:
        target_index = affected_index
        target_input_index = affected_input_index
        replacement_mode = "rain" if affected_index is not None else "optional"
        if target_index is None:
            ranked: List[Tuple[int, int, int]] = []
            for i, st in enumerate(baseline["stops"][start_offset:], start=start_offset):
                if st.get("kind") in ("hotel", "start") or st.get("reservation"):
                    continue
                ranked.append((i, i - start_offset, 0 if st.get("indoor") is False else 1))
            if ranked:
                ranked.sort(key=lambda item: item[2])
                target_index, target_input_index, _ = ranked[0]

    attraction_count = sum(stop["kind"] == "attraction" for stop in stop_inputs)
    if request.include_alternatives and target_reserved and target_index is not None and attraction_count > 1:
        reservation_skip = _removal_option(ctx, baseline, stop_inputs, target_index, start_offset)

    if request.include_alternatives and target_index is not None and target_input_index is not None and not target_reserved:
        affected_stop = baseline["stops"][target_index]
        require_indoor = replacement_mode == "rain" or request.indoor_alternatives
        shortlist, nearby_time, nearby_error = AttractionAgent().alternatives(
            request, affected_stop, baseline["stops"], require_indoor, stats,
        )

        for poi in shortlist:
            detail = poi.get("detail")
            if detail is None:
                stats["detail_requests"] += 1
                detail = amap_rest.place_detail(poi["id"])
            open_info = detail.get("opentime_today") or poi.get("open_today") or ""
            stay_minutes = visit_minutes(poi["name"], poi.get("type") or "", poi.get("visit_duration") or 0)
            provided_indoor = True if require_indoor else poi.get("indoor")
            cand_indoor, _ = classify_indoor(poi["name"], poi.get("type") or "", provided_indoor)
            candidate_input = {
                "id": f"poi-{poi['id']}",
                "poi_id": poi["id"],
                "parent_poi_id": poi.get("parent_id") or "",
                "name": poi["name"],
                "address": poi.get("address", ""),
                "longitude": poi["longitude"],
                "latitude": poi["latitude"],
                "visit_duration": stay_minutes,
                "category": (poi.get("type") or "景点备选").split(";")[-1],
                "description": poi.get("description") or "",
                "indoor": cand_indoor,
                "reservation": None,
                "earliest_visit": affected_stop.get("earliest_visit"),
                "replaced_from": affected_stop["id"],
                "photo_url": None,
            }
            new_inputs = list(stop_inputs)
            new_inputs[target_input_index] = candidate_input
            new_plan = build_timeline(ctx, new_inputs)
            evaluation = _evaluate_option(new_plan, baseline, target_index + 1)
            opening_status = check_opening(request.date, open_info, new_plan["stops"][target_index])
            if opening_status == "closed" and evaluation["status"] != "reject":
                evaluation.update(status="reject", badge="开放时间冲突", reason="预计游览时段超出高德提供的当日开放时间。")
            elif opening_status == "pending" and evaluation["status"] == "ok":
                evaluation.update(badge="时间已核对", reason=f"{evaluation['reason'].rstrip('。')}。开放时段按预约时段安排。")
            distance_m = poi.get("distance_meters") or int(_straight_meters(affected_stop, poi))
            candidate = {
                "id": candidate_input["id"],
                "poi_id": poi["id"],
                "name": poi["name"],
                "address": poi.get("address", ""),
                "category": candidate_input["category"],
                "description": candidate_input["description"],
                "prominence": prominence(request.city, poi["name"], poi.get("type") or "", poi.get("keytag") or ""),
                "distance_meters": distance_m,
                "longitude": poi["longitude"],
                "latitude": poi["latitude"],
                "stay_minutes": stay_minutes,
                "open_info": open_info,
                "rating": detail.get("rating") or poi.get("rating") or "",
                "telephone": detail.get("tel") or poi.get("tel") or "",
                "status": evaluation["status"],
                "badge": evaluation["badge"],
                "reason": evaluation["reason"],
                "meta": f"距{affected_stop['name']} {distance_m} 米 · {candidate_input['category']} · 停留 {stay_minutes} 分钟"
                + (f" · 当日开放 {open_info}" if open_info else " · 开放时段已安排"),
                "arrival_at_next": evaluation.get("arrival_at_next"),
                "next_name": evaluation.get("next_name"),
                "next_latest": evaluation.get("next_latest"),
                "slack_minutes": evaluation.get("slack_minutes"),
                "late_minutes": evaluation.get("late_minutes"),
                "replaced_stop_id": affected_stop["id"],
                "replaced_stop_name": affected_stop["name"],
                "plan": new_plan,
            }
            candidates.append(candidate)

        candidates.sort(key=lambda candidate: (
            {"ok": 0, "pending": 1, "reject": 2}[candidate["status"]],
            -candidate["prominence"],
            candidate["plan"]["totals"]["travel_seconds"],
        ))
        if attraction_count > 1:
            skip_plan = _removal_option(ctx, baseline, stop_inputs, target_index, start_offset)

    weather_payload = {
        "status": weather_raw.get("status", "unavailable"),
        "message": weather_raw.get("message", ""),
        "updated_at": weather_raw.get("updated_at"),
        "timezone": weather_raw.get("timezone", "Asia/Shanghai"),
        "reference": weather_raw["reference"],
        "reference_label": weather_raw["reference_label"],
        "source": "Open-Meteo",
        "hours": day_hours,
    }

    return {
        "success": True,
        "message": "",
        "city": request.city,
        "date": request.date,
        "start_time": request.start_time,
        "transport": request.transport,
        "threshold": threshold,
        "baseline": baseline,
        "alerts": alerts,
        "affected_stop_id": baseline["stops"][target_index]["id"] if target_index is not None else None,
        "weather": weather_payload,
        "candidates": candidates,
        "skip": skip_plan,
        "reservation_skip": reservation_skip,
        "meta": {
            "generated_at": generated_at,
            "elapsed_ms": int((time.time() - started) * 1000),
            "query_counts": stats,
            "route_source": "高德路径规划",
            "weather_source": "Open-Meteo 逐小时预报",
            "nearby_source": "高德周边搜索 2.0 + POI 详情",
            "replacement_mode": replacement_mode,
            "nearby_time": nearby_time,
            "nearby_error": nearby_error,
        },
    }


# ===== 分析结果缓存：同一请求短时间内重复访问直接复用 =====
_ANALYSIS_CACHE: Dict[str, Dict[str, Any]] = {}
_ANALYSIS_CACHE_TTL = 240.0
_ANALYSIS_CACHE_MAX = 64


def analyze_trip(request: AnalyzeRequest, *, refresh: bool = False) -> Dict[str, Any]:
    """复用短期核算结果；用户重试时重新获取可能缺失的数据。"""
    key = json.dumps(request.model_dump(mode="json"), ensure_ascii=False, sort_keys=True)
    now = time.monotonic()
    cached = None if refresh else _ANALYSIS_CACHE.get(key)
    if cached and now - cached["stored_at"] <= _ANALYSIS_CACHE_TTL:
        result = copy.deepcopy(cached["value"])
        meta = result.setdefault("meta", {})
        meta["analysis_cache"] = "hit"
        meta["analysis_cache_age_ms"] = int((now - cached["stored_at"]) * 1000)
        return result

    result = _analyze_trip_uncached(request, refresh=refresh)
    if result.get("success"):
        entry = {"stored_at": time.monotonic(), "value": copy.deepcopy(result)}
        with _CACHE_LOCK:
            if len(_ANALYSIS_CACHE) >= _ANALYSIS_CACHE_MAX and key not in _ANALYSIS_CACHE:
                oldest = min(_ANALYSIS_CACHE, key=lambda item: _ANALYSIS_CACHE[item]["stored_at"])
                del _ANALYSIS_CACHE[oldest]
            _ANALYSIS_CACHE[key] = entry
        result.setdefault("meta", {})["analysis_cache"] = "miss"
    return result
