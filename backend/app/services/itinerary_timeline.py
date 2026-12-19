"""统一计算基线与预览方案的当日时间轴。"""

import math
from typing import Any, Dict, List, Optional

from ..agents.attraction_agent import classify_indoor
from ..agents.weather_agent import assess_rain
from . import amap_rest
from .day_allocation import NEARBY_METERS, is_full_day, visit_minutes


def parse_hhmm(value: str) -> int:
    parts = str(value).strip().split(":")
    return int(parts[0]) * 60 + int(parts[1])


def fmt_minutes(minutes: Optional[int]) -> Optional[str]:
    if minutes is None:
        return None
    minutes = int(minutes)
    day_offset, remainder = divmod(minutes, 24 * 60)
    clock = f"{remainder // 60:02d}:{remainder % 60:02d}"
    if day_offset == 1:
        return f"次日 {clock}"
    if day_offset == -1:
        return f"前一日 {clock}"
    return f"{day_offset:+d} 天 {clock}" if day_offset else clock


def fmt_seconds(seconds: Optional[int]) -> Optional[str]:
    if seconds is None:
        return None
    return fmt_minutes(int(seconds) // 60)


MEAL_TIMING = {
    "breakfast": {"label": "早餐", "start_minutes": 7 * 60, "duration_minutes": 30},
    "lunch": {"label": "午餐", "start_minutes": 11 * 60 + 30, "end_minutes": 14 * 60 + 30, "duration_minutes": 45},
    "dinner": {"label": "晚餐", "start_minutes": 17 * 60 + 30, "end_minutes": 21 * 60, "duration_minutes": 60},
    "snack": {"label": "小食", "start_minutes": 15 * 60, "end_minutes": 17 * 60, "duration_minutes": 20},
}


def _meal_config(ctx: Dict[str, Any]) -> List[Dict[str, Any]]:
    """把请求里的餐饮整理成按时间顺序排列的用餐配置。"""
    meals = ctx.get("meals") or []
    seen = set()
    configs: List[Dict[str, Any]] = []
    for meal in meals:
        mtype = (meal.get("type") if isinstance(meal, dict) else getattr(meal, "type", "")) or ""
        if mtype in seen or mtype not in MEAL_TIMING:
            continue
        seen.add(mtype)
        preset = MEAL_TIMING[mtype]
        duration = None
        if isinstance(meal, dict):
            duration = meal.get("duration_minutes")
        else:
            duration = getattr(meal, "duration_minutes", None)
        configs.append(
            {
                "type": mtype,
                "label": preset["label"],
                "start_minutes": preset["start_minutes"],
                "end_minutes": preset.get("end_minutes", 24 * 60),
                "duration_minutes": int(duration) if duration else preset["duration_minutes"],
            }
        )
    configs.sort(key=lambda c: c["start_minutes"])
    return configs


def build_timeline(ctx: Dict[str, Any], stops_in: List[Dict[str, Any]]) -> Dict[str, Any]:
    """按计划起点和出发时间累计路程、停留、用餐与预约等候。"""
    start = ctx["start_node"]
    skip_start = bool(ctx.get("start_from_first_stop")) and bool(stops_in)
    plan_stops: List[Dict[str, Any]] = []
    legs: List[Dict[str, Any]] = []
    meal_breaks: List[Dict[str, Any]] = []
    meals = _meal_config(ctx)
    meal_done: set = set()
    start_sec = ctx["start_minutes"] * 60

    def add_meal(meal: Dict[str, Any], begin_sec: int, after_stop: Dict[str, Any], during_visit: bool = False) -> int:
        end_sec = begin_sec + meal["duration_minutes"] * 60
        meal_breaks.append(
            {
                "type": meal["type"],
                "label": meal["label"],
                "start": fmt_seconds(begin_sec),
                "end": fmt_seconds(end_sec),
                "start_seconds": int(begin_sec),
                "end_seconds": int(end_sec),
                "duration_minutes": meal["duration_minutes"],
                "after_stop_id": after_stop.get("id"),
                "after_stop_name": after_stop.get("name"),
                "during_visit": during_visit,
            }
        )
        meal_done.add(meal["type"])
        return end_sec

    start_stop = {
        "id": start["id"],
        "name": start["name"],
        "address": start.get("address", ""),
        "longitude": start["longitude"],
        "latitude": start["latitude"],
        "category": start.get("category") or "计划出发地",
        "description": start.get("description", ""),
        "visit_duration": 0,
        "indoor": start.get("indoor"),
        "indoor_confidence": start.get("indoor_confidence", "confirmed"),
        "is_start": True,
        "kind": "start",
        "arrive": fmt_seconds(start_sec),
        "depart": fmt_seconds(start_sec),
        "arrive_seconds": start_sec,
        "wait_minutes": 0,
        "stay_minutes": 0,
        "rain_hit": False,
        "rain_probability": None,
        "rain_window": None,
        "rain_missing": False,
        "reservation": None,
        "reservation_status": "none",
        "slack_minutes": None,
        "late_minutes": None,
        "replaced_from": None,
        "photo_url": start.get("photo_url"),
    }
    current_depart_sec: Optional[int] = start_sec
    if not skip_start:
        plan_stops.append(start_stop)
        # 早餐安排在出发之后，用完再前往第一站
        for meal in meals:
            if meal["type"] == "breakfast":
                current_depart_sec = add_meal(meal, start_sec, start_stop)
    for idx, stop in enumerate(stops_in, start=1):
        stop_kind = stop.get("kind", "attraction")
        stay = visit_minutes(stop["name"], stop.get("category") or "", stop.get("visit_duration") or 0) if stop_kind == "attraction" else 0
        free_start = skip_start and idx == 1
        arrive_sec: Optional[int] = None
        if free_start:
            # 首次出发地点留空：直接从第一个景点开始，不产生抵离路程
            arrive_sec = start_sec if current_depart_sec is not None else None
        else:
            prev = start if idx == 1 else stops_in[idx - 2]
            if stop_kind == "hotel" and current_depart_sec is not None:
                for meal in meals:
                    if meal["type"] not in ("lunch", "dinner") or meal["type"] in meal_done:
                        continue
                    begin = max(current_depart_sec, meal["start_minutes"] * 60)
                    if begin + meal["duration_minutes"] * 60 <= meal["end_minutes"] * 60:
                        current_depart_sec = add_meal(meal, begin, prev)
            depart_min_for_query = int(current_depart_sec // 60) if current_depart_sec is not None else ctx["start_minutes"]
            route = ctx["route_agent"].leg(prev, stop, depart_min_for_query)

            status = route.get("status") or "pending"
            duration_sec = route.get("duration_seconds") if status == "verified" else None

            if current_depart_sec is not None and duration_sec is not None:
                arrive_sec = current_depart_sec + int(duration_sec)

            leg = {
                "index": len(legs),
                "from_id": prev["id"],
                "to_id": stop["id"],
                "from_name": prev["name"],
                "to_name": stop["name"],
                "mode": route.get("mode", "walk"),
                "duration_seconds": route.get("duration_seconds"),
                "duration_minutes": (math.ceil(route["duration_seconds"] / 60) if route.get("duration_seconds") is not None else None),
                "distance_meters": route.get("distance_meters"),
                "walking_distance_meters": route.get("walking_distance_meters"),
                "transfers": route.get("transfers"),
                "taxi_cost": route.get("taxi_cost"),
                "line_summary": route.get("line_summary") or ("步行" if route.get("mode") == "walk" else "公交方案"),
                "status": status,
                "status_reason": route.get("status_reason") or "",
                "query_time": route.get("query_time"),
                "polylines": route.get("polylines") or [],
                "steps": route.get("steps") or [],
                "source": route.get("source"),
                "amap_uri": amap_rest.build_route_uri(
                    prev["name"],
                    (prev["longitude"], prev["latitude"]),
                    stop["name"],
                    (stop["longitude"], stop["latitude"]),
                    route.get("mode", "walk"),
                ),
            }
            legs.append(leg)

        if stop_kind in ("start", "hotel"):
            indoor, indoor_conf = True, "confirmed"
        else:
            indoor, indoor_conf = classify_indoor(
                stop["name"],
                stop.get("category", ""),
                stop.get("indoor"),
            )

        reservation = stop.get("reservation")
        res_status = "none"
        latest_sec: Optional[int] = None
        slack_minutes: Optional[int] = None
        late_minutes: Optional[int] = None
        latest_str: Optional[str] = None

        if reservation:
            res_minutes = parse_hhmm(reservation["time"])
            latest_sec = (res_minutes - int(reservation.get("advance_minutes", 10))) * 60
            latest_str = fmt_seconds(latest_sec)
            if arrive_sec is None:
                res_status = "pending"
            elif arrive_sec <= latest_sec:
                res_status = "ok"
                slack_minutes = int((latest_sec - arrive_sec) // 60)
            else:
                res_status = "late"
                late_minutes = int(math.ceil((arrive_sec - latest_sec) / 60))

        wait_minutes = 0
        depart_sec: Optional[int] = None
        if arrive_sec is not None:
            service_start = max(arrive_sec, parse_hhmm(stop["earliest_visit"]) * 60) if stop.get("earliest_visit") else arrive_sec
            if reservation:
                res_sec = parse_hhmm(reservation["time"]) * 60
                if arrive_sec < res_sec:
                    wait_minutes = int(math.ceil((res_sec - arrive_sec) / 60))
                    service_start = res_sec
            wait_minutes = math.ceil((service_start - arrive_sec) / 60)
            depart_sec = service_start + stay * 60
            if stop_kind == "attraction":
                for meal in meals:
                    if meal["type"] == "breakfast" or meal["type"] in meal_done:
                        continue
                    begin = max(arrive_sec, meal["start_minutes"] * 60)
                    duration = meal["duration_minutes"] * 60
                    if reservation and begin < service_start < begin + duration:
                        begin = service_start + min(stay, 60) * 60
                    if begin < depart_sec and begin + duration <= meal["end_minutes"] * 60:
                        end = add_meal(meal, begin, stop, during_visit=True)
                        depart_sec += max(0, end - max(begin, service_start))

        rain = {"hit": False, "probability": None, "window": None, "missing": indoor is not True, "overlap": False}
        if arrive_sec is not None and depart_sec is not None and indoor is False:
            rain = assess_rain(
                ctx["weather_hours"],
                arrive_sec,
                depart_sec,
                ctx["threshold"],
            )
        elif arrive_sec is not None and depart_sec is not None and indoor is True:
            rain = {"hit": False, "probability": None, "window": None, "missing": False, "overlap": False}

        plan_stop = {
            "id": stop["id"],
            "name": stop["name"],
            "poi_id": stop.get("poi_id") or "",
            "parent_poi_id": stop.get("parent_poi_id") or "",
            "address": stop.get("address", ""),
            "longitude": stop["longitude"],
            "latitude": stop["latitude"],
            "category": stop.get("category") or "景点",
            "description": stop.get("description", ""),
            "visit_duration": stay,
            "indoor": indoor,
            "indoor_confidence": indoor_conf,
            "is_start": False,
            "kind": stop_kind,
            "arrive": fmt_seconds(arrive_sec),
            "depart": fmt_seconds(depart_sec),
            "depart_seconds": depart_sec,
            "visit_start_seconds": service_start if arrive_sec is not None else None,
            "earliest_visit": stop.get("earliest_visit"),
            "arrive_seconds": arrive_sec,
            "wait_minutes": wait_minutes,
            "stay_minutes": stay,
            "rain_hit": bool(rain["hit"]) if indoor is not True else False,
            "rain_probability": rain.get("probability"),
            "rain_window": rain.get("window"),
            "rain_missing": bool(rain.get("missing")),
            "reservation": (
                {
                    "time": reservation["time"],
                    "advance_minutes": int(reservation.get("advance_minutes", 10)),
                    "latest_arrival": latest_str,
                }
                if reservation
                else None
            ),
            "reservation_status": res_status,
            "slack_minutes": slack_minutes,
            "late_minutes": late_minutes,
            "replaced_from": stop.get("replaced_from"),
            "photo_url": stop.get("photo_url"),
        }
        plan_stops.append(plan_stop)
        if free_start:
            for meal in meals:
                if meal["type"] == "breakfast":
                    begin = arrive_sec if arrive_sec is not None else start_sec
                    end = add_meal(meal, begin, plan_stop)
                    if depart_sec is None or end > depart_sec:
                        depart_sec = end
                        plan_stop["depart"] = fmt_seconds(depart_sec)
                        plan_stop["depart_seconds"] = depart_sec
        current_depart_sec = depart_sec
        if current_depart_sec is not None and stop_kind != "hotel":
            for meal in meals:
                if meal["type"] == "breakfast" or meal["type"] in meal_done:
                    continue
                if (meal["start_minutes"] * 60 <= current_depart_sec
                        and current_depart_sec + meal["duration_minutes"] * 60 <= meal["end_minutes"] * 60):
                    current_depart_sec = add_meal(meal, current_depart_sec, plan_stop)

    # 收工较早时，可在末站附近用晚餐。错过用餐窗口时保留待调整状态。
    if current_depart_sec is not None and plan_stops and plan_stops[-1]["kind"] != "hotel":
        last_stop = plan_stops[-1]
        for meal in meals:
            if meal["type"] == "breakfast" or meal["type"] in meal_done:
                continue
            begin = max(current_depart_sec, meal["start_minutes"] * 60)
            if begin + meal["duration_minutes"] * 60 <= meal["end_minutes"] * 60:
                current_depart_sec = add_meal(meal, begin, last_stop)

    issues = []
    attractions = [stop for stop in plan_stops if stop["kind"] == "attraction"]
    full_day_index = next((index for index, stop in enumerate(attractions)
                           if is_full_day(stop["name"], stop["category"])), None)
    if full_day_index is not None and len(attractions) > 1:
        # 用户明确增加的晚间项目可以接在全天乐园后，仍接受实际路线与结束时刻核验。
        evening_only = full_day_index == 0 and all(
            stop.get("earliest_visit") and parse_hhmm(stop["earliest_visit"]) >= 18 * 60
            and not is_full_day(stop["name"], stop["category"]) for stop in attractions[1:]
        )
        if not evening_only:
            issues.append({
                "code": "full_day_park",
                "message": f"{attractions[full_day_index]['name']}是全天项目，需要与其他景点分天安排。",
            })
    if any(amap_rest.haversine_meters(a["longitude"], a["latitude"], b["longitude"], b["latitude"]) > NEARBY_METERS
           for index, a in enumerate(attractions) for b in attractions[index + 1:]):
        issues.append({"code": "scattered", "message": "当天部分景点相距较远，建议按片区重新安排。"})
    if current_depart_sec is not None and current_depart_sec >= 24 * 60 * 60:
        issues.append({
            "code": "overnight", "message": f"当日安排预计{fmt_seconds(current_depart_sec)}结束，已超出行程日期。",
        })
    if current_depart_sec is not None:
        missed = [meal["label"] for meal in meals if meal["type"] in ("lunch", "dinner")
                  and meal["type"] not in meal_done and start_sec < meal["end_minutes"] * 60]
        if missed:
            issues.append({"code": "meal_window", "message": f"没有时间安排{'、'.join(missed)}，需要缩减或调整当日行程。"})

    total_travel = sum((leg["duration_seconds"] or 0) for leg in legs)
    total_walk = sum((leg["walking_distance_meters"] or 0) for leg in legs if leg["status"] == "verified")
    reservations = []
    for stop in plan_stops:
        if stop["reservation"]:
            reservations.append({
                "stop_id": stop["id"],
                "stop_name": stop["name"],
                "reserved_time": stop["reservation"]["time"],
                "latest_arrival": stop["reservation"]["latest_arrival"],
                "arrive": stop["arrive"],
                "status": stop["reservation_status"],
                "slack_minutes": stop["slack_minutes"],
                "late_minutes": stop["late_minutes"],
            })

    return {
        "stops": plan_stops,
        "legs": legs,
        "reservation": reservations[0] if reservations else None,
        "reservations": reservations,
        "meal_breaks": sorted(meal_breaks, key=lambda meal: meal["start_seconds"]),
        "end_time": fmt_seconds(current_depart_sec),
        "issues": issues,
        "totals": {
            "travel_seconds": total_travel,
            "travel_minutes": math.ceil(total_travel / 60) if total_travel else 0,
            "walking_distance_meters": total_walk,
            "wait_minutes": sum(s["wait_minutes"] for s in plan_stops),
            "stop_minutes": sum(s["stay_minutes"] for s in plan_stops),
            "pending_legs": sum(1 for leg in legs if leg["status"] != "verified"),
        },
    }
