"""将自然语言约束解析为单日行程变更，复用既有 POI、路线和天气核算。"""

from __future__ import annotations

import re
import unicodedata

from . import amap_rest
from ..agents.revision_agent import interpret_revision
from .day_allocation import visit_minutes
from .poi_identity import is_substop, resolve_sight, same_visit, visit_title
from .trip_analysis import analyze_trip, check_opening, plan_blockers

from ..models.itinerary import AnalyzeRequest, StopInput


TRANSPORT_NAMES = {"transit": "公共交通", "walk": "步行", "taxi": "打车", "drive": "自驾", "bicycle": "骑行"}
TIME_PATTERN = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")


def _name(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return "".join(char for char in normalized if char.isalnum())


def _named_poi(name: str, city: str) -> dict:
    if not _name(name):
        raise ValueError("请提供景点名称。")
    title = visit_title(name, city)
    poi = resolve_sight(title, city, amap_rest.place_text(title, city, limit=10))
    if poi is None:
        raise ValueError(f"高德未能唯一匹配「{name}」，请写出完整景点名和分馆名。")
    return poi


def preview_revision(request: AnalyzeRequest, instruction: str) -> dict:
    if len(instruction) < 2:
        raise ValueError("请输入一条具体的行程修改要求。")
    attraction_indexes = {
        stop.id: index for index, stop in enumerate(request.stops) if stop.kind == "attraction"
    }
    if not attraction_indexes or len(attraction_indexes) > 20 or len(request.stops) > 21:
        raise ValueError("单次只调整包含 1 至 20 个景点的当天行程。")
    edit = interpret_revision(request, instruction)
    if edit.action == "clarify":
        raise ValueError(edit.value or "请指明当天要调整的景点、出发时间或交通方式。")

    revised = request.model_copy(deep=True)
    revised.include_alternatives = False
    revised.target_stop_id = None
    replacement = None
    opening = ""
    if edit.action == "start_time":
        if not TIME_PATTERN.fullmatch(edit.value) or edit.value == request.start_time:
            raise ValueError("请选择一个不同的 24 小时制出发时间，例如 10:30。")
        revised.start_time = edit.value
        change = f"出发时间从 {request.start_time} 调整为 {edit.value}"
    elif edit.action == "transport":
        if edit.value not in TRANSPORT_NAMES or edit.value == request.transport:
            raise ValueError("请选择一种不同的交通方式。")
        revised.transport = edit.value
        change = f"当日交通方式改为{TRANSPORT_NAMES[edit.value]}"
    elif edit.action == "add":
        if len(attraction_indexes) >= 20:
            raise ValueError("当天最多可安排 20 个景点。")
        poi = _named_poi(edit.value, request.city)
        before = attraction_indexes.get(edit.before_id) if edit.before_id else max(attraction_indexes.values()) + 1
        if before is None:
            raise ValueError("请选择当天已有的插入位置。")
        for stop in revised.stops:
            if stop.poi_id == poi["id"] or same_visit(stop.name, poi["name"], request.city):
                raise ValueError("该景点已经在当天行程中，可以调整原有站点的顺序。")
            if (is_substop(poi["name"], poi.get("parent_id") or "", stop.name, stop.poi_id, request.city)
                    or is_substop(stop.name, stop.parent_poi_id, poi["name"], poi["id"], request.city)):
                raise ValueError("新增地点与当天已有景区重叠，请选择独立景点。")
        if edit.earliest_visit and not TIME_PATTERN.fullmatch(edit.earliest_visit):
            raise ValueError("请提供有效的游览时间。")
        details = amap_rest.place_detail(poi["id"])
        opening = details.get("opentime_today") or poi.get("open_today") or ""
        replacement = StopInput(
            id=f"poi-{poi['id']}", poi_id=poi["id"], parent_poi_id=poi.get("parent_id") or "",
            name=poi["name"], address=poi["address"], longitude=poi["longitude"], latitude=poi["latitude"],
            category=poi["type"].split(";")[-1], visit_duration=visit_minutes(poi["name"], poi["type"]),
            description=poi.get("description") or "",
            earliest_visit=edit.earliest_visit or None,
        )
        revised.stops.insert(before, replacement)
        change = f"新增{replacement.name}" + (f"（{edit.earliest_visit} 后游览）" if edit.earliest_visit else "")
    else:
        index = attraction_indexes.get(edit.target_id)
        if index is None:
            raise ValueError("没有在当天行程中找到要调整的景点。")
        original = revised.stops[index]
        if original.reservation:
            raise ValueError(f"「{original.name}」已锁定预约，请保留该站点。")
        if edit.action == "skip":
            if len(attraction_indexes) == 1:
                raise ValueError("当天至少需要保留一个景点。")
            revised.stops.pop(index)
            change = f"跳过{original.name}"
        elif edit.action == "move_before":
            before = attraction_indexes.get(edit.before_id)
            if before is None or before == index or before == index + 1:
                raise ValueError("请指明要移到当天哪个景点之前。")
            destination = revised.stops[before]
            revised.stops.pop(index)
            revised.stops.insert(revised.stops.index(destination), original)
            change = f"将{original.name}移到{destination.name}之前"
        else:
            if edit.action == "replace":
                poi = _named_poi(edit.value, request.city)
                if any(same_visit(stop.name, poi["name"], request.city) for stop in revised.stops):
                    raise ValueError("替换景点已经在当天行程中，可以改用顺序调整。")
                if any(stop is not original and (
                    is_substop(poi["name"], poi.get("parent_id") or "", stop.name, stop.poi_id, request.city)
                    or is_substop(stop.name, stop.parent_poi_id, poi["name"], poi["id"], request.city)
                ) for stop in revised.stops):
                    raise ValueError("新景点与当天已有景区重叠，请选择其他地点。")
                details = amap_rest.place_detail(poi["id"])
                opening = details.get("opentime_today") or poi.get("open_today") or ""
                replacement = original.model_copy(update={
                    "id": f"poi-{poi['id']}", "poi_id": poi["id"], "parent_poi_id": poi.get("parent_id") or "", "name": poi["name"], "address": poi["address"],
                    "longitude": poi["longitude"], "latitude": poi["latitude"],
                    "category": poi["type"].split(";")[-1], "description": "", "indoor": None,
                    "visit_duration": visit_minutes(poi["name"], poi["type"]),
                    "replaced_from": original.id,
                })
            else:
                alternatives_request = request.model_copy(update={
                    "include_alternatives": True, "indoor_alternatives": True,
                    "target_stop_id": original.id, "alternative_keywords": "", "max_candidates": 3,
                })
                alternatives = analyze_trip(alternatives_request)
                candidate = next((item for item in alternatives.get("candidates", [])
                                  if item["status"] == "ok" and item["replaced_stop_id"] == original.id), None)
                if not candidate:
                    raise ValueError("附近没有核算可行的室内备选，请尝试指定一个景点。")
                opening = candidate["open_info"]
                replacement = original.model_copy(update={
                    "id": candidate["id"], "poi_id": candidate["poi_id"],
                    "parent_poi_id": next(stop.get("parent_poi_id", "") for stop in candidate["plan"]["stops"]
                                          if stop["id"] == candidate["id"]), "name": candidate["name"], "address": candidate["address"],
                    "longitude": candidate["longitude"], "latitude": candidate["latitude"],
                    "category": candidate["category"], "visit_duration": candidate["stay_minutes"],
                    "description": "", "indoor": True, "replaced_from": original.id,
                })
            revised.stops[index] = replacement
            change = f"将{original.name}换为{replacement.name}"

    if revised.start_from_first_stop:
        start = revised.stops[0]
        revised.start_location = type(revised.start_location)(
            name=start.name, address=start.address, longitude=start.longitude, latitude=start.latitude,
        )
    analysis = analyze_trip(revised)
    if not analysis["success"]:
        raise ValueError(analysis.get("message") or "高德暂时无法核算调整后的行程。")

    plan = analysis["baseline"]
    blockers = [item["reason"] for item in plan_blockers(plan)]
    warnings = []
    if replacement:
        stop = next(item for item in plan["stops"] if item["id"] == replacement.id)
        state = check_opening(request.date, opening, stop)
        if state == "closed":
            blockers.append(f"{replacement.name}的游览时段超出当日开放时间。")
        elif state == "pending":
            pass
    if analysis["weather"]["status"] != "ok" or not analysis["weather"]["hours"]:
        warnings.append("逐小时天气暂不可用，降雨影响未核算。")
    elif any(stop.get("rain_missing") for stop in plan["stops"]):
        warnings.append("部分景点的降雨影响未核算。")
    rain = [stop["name"] for stop in plan["stops"] if stop["rain_hit"]]
    if rain:
        warnings.append(f"降雨可能影响{'、'.join(rain)}。")
    return {
        "change": change, "can_apply": not blockers, "blockers": blockers, "warnings": warnings,
        "analysis": analysis, "payload": revised.model_dump(),
    }
