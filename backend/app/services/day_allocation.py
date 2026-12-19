"""按实际游览时长和地理邻近性分配初始行程。"""

import math
import re

from ..models.schemas import Attraction, RequirementNote, TripPlan, TripRequest
from . import amap_rest
from .planning_geography import _coord_of, _dist_m, estimate_travel_minutes
from .poi_identity import is_destination, is_substop, same_visit
from .sight_priority import (
    EXHIBIT_SEARCH, PUBLIC_SIGHT_SEARCH, diverse_landmarks, experience_group, explicitly_requested,
    is_automatic_sight, landmark_keywords, prominence, sight_score,
)


THEME_PARK = re.compile(
    r"迪士尼[樂乐]园$|环球影城$|(?:欢乐谷|方特(?:欢乐世界|梦幻王国|东方神画)|长隆海洋王国|"
    r"野生动物世界|海洋公园|水上乐园|融创乐园)$",
    re.IGNORECASE,
)
STREET = ("小镇", "步行街", "历史街区", "休闲街区", "商业街", "广场", "商场", "夜市", "外滩")
CULTURE = ("博物馆", "纪念馆", "美术馆", "科技馆", "展览馆", "古迹", "文化场馆")
PARK = ("公园", "园林", "寺", "庙", "湿地", "植物园")
HALF_DAY = ("故宫", "颐和园", "长城", "兵马俑", "九寨沟", "黄山", "泰山", "鼓浪屿")
NON_SIGHT = ("入口", "出口", "停车", "售票", "服务中心", "服务点", "大堂", "工作室", "酒店", "宾馆",
             "茶座", "茶馆", "商铺", "餐厅", "地铁站", "公交站", "管理处", "纪念品")
NEARBY_METERS = 3500
MAX_VISIT_MINUTES = 450
DAY_TARGET_END = 22 * 60


def is_full_day(name: str, category: str = "") -> bool:
    title = re.sub(r"[（(][^）)]*[）)]", "", name).strip()
    if any(word in title for word in STREET + NON_SIGHT + ("度假区", "中心")):
        return False
    return bool(THEME_PARK.search(title)) or (
        not any(word in title for word in CULTURE + PARK)
        and any(word in category for word in ("主题乐园", "主题公园"))
    )


def visit_minutes(name: str, category: str, suggested: int = 0) -> int:
    """按地点本身分类。描述中的其他景点名称不参与判断。"""
    if is_full_day(name, category):
        return 420 if suggested < 360 else min(480, suggested)
    label = f"{name} {category}"
    if any(word in label for word in STREET):
        return min(120, max(10, suggested or 60))
    if any(word in name for word in HALF_DAY):
        return min(300, max(10, suggested or 210))
    if any(word in label for word in CULTURE):
        return min(180, max(10, suggested or 120))
    if any(word in label for word in PARK):
        return min(150, max(10, suggested or 90))
    return min(150, max(10, suggested or 90))


def _clock(value: str) -> int:
    hours, minutes = value.split(":")
    return int(hours) * 60 + int(minutes)


def _fits(stops: list[Attraction], attraction: Attraction) -> bool:
    if not stops:
        return True
    if is_full_day(attraction.name, attraction.category or "") or any(
        is_full_day(item.name, item.category or "") for item in stops
    ):
        return False
    return (sum(item.visit_duration for item in stops) + attraction.visit_duration <= MAX_VISIT_MINUTES
            and max(_dist_m(_coord_of(attraction), _coord_of(item)) for item in stops) <= NEARBY_METERS)


def _load(stops: list[Attraction]) -> int:
    return sum(item.visit_duration for item in stops)


def _select_anchor(pending: list[tuple[int, Attraction]], groups: list[list[Attraction]], day_index: int) -> Attraction:
    # 用所处片区的其他候选密度选锚点，避免把相邻的一对先拆给两个空日。
    def score(item):
        original, attraction = item
        point = _coord_of(attraction)
        neighbors = sum(
            other is not attraction and _dist_m(point, _coord_of(other)) <= NEARBY_METERS
            for _, other in pending
        )
        overlaps = any(group and _fits(group, attraction) for group in groups)
        return not neighbors, overlaps, original != day_index, -neighbors

    item = min(pending, key=score)
    pending.remove(item)
    return item[1]


def _attraction_from_poi(poi: dict) -> Attraction:
    name = poi["name"]
    category = poi.get("type") or ""
    return Attraction(
        name=name, address=poi.get("address") or "",
        location={"longitude": poi["longitude"], "latitude": poi["latitude"]},
        category=category.split(";")[-1] or "景点",
        sight_tags=poi.get("keytag") or "",
        visit_duration=visit_minutes(name, category),
        description="同片区推荐景点。",
        poi_id=poi["id"], stop_id=f"poi-{poi['id']}", parent_poi_id=poi.get("parent_id") or "",
    )


def _nearby_sights(anchor: Attraction, used: set[str], city: str, landmarks: list[dict]) -> list[Attraction]:
    center = _coord_of(anchor)
    results = [
        poi for poi in landmarks
        if amap_rest.haversine_meters(*center, poi["longitude"], poi["latitude"]) <= NEARBY_METERS
    ] + [
        poi for keywords in (landmark_keywords(city), PUBLIC_SIGHT_SEARCH, EXHIBIT_SEARCH) if keywords
        for poi in amap_rest.around_search(center, radius=2800, keywords=keywords, limit=22)
    ]
    candidates = []
    for poi in results:
        poi_type = poi.get("type") or ""
        name = poi.get("name") or ""
        poi_id = poi.get("id")
        if (not is_destination(poi) or not is_automatic_sight(poi, city) or poi_id in used
                or any(word in name for word in NON_SIGHT)):
            continue
        if prominence(city, name, poi_type, poi.get("keytag") or "") == 0:
            continue
        if not (prominence(city, name, poi_type, poi.get("keytag") or "") >= 2
                or "风景名胜" in poi_type
                or experience_group(name, poi_type) != "other" and not any(
                    category in poi_type for category in ("购物服务", "商务住宅", "公司企业")
                )):
            continue
        if is_full_day(name, poi_type):
            continue
        candidates.append(_attraction_from_poi(poi))
        used.add(poi_id)
    return candidates


def allocate_days(plan: TripPlan, request: TripRequest | None = None) -> None:
    """锁定预约和全天景点，再把普通景点归到邻近且仍有时间的日期。"""
    preferences = request.preferences if request else ()
    requirement = (request.free_text_input or "") if request else ""

    def protected(item: Attraction) -> bool:
        return bool(item.reservation) or explicitly_requested(item.name, requirement, plan.city)

    def experience(item: Attraction) -> str:
        return experience_group(item.name, item.category or "")

    museum_trip = any(word in requirement for word in ("博物馆之旅", "博物馆主题", "只去博物馆", "只参观博物馆", "多安排博物馆"))

    def recognition(item: Attraction) -> int:
        return prominence(plan.city, item.name, item.category or "", item.sight_tags)

    def rank(item: Attraction, group: list[Attraction]) -> float:
        distance = min((_dist_m(_coord_of(item), _coord_of(other)) for other in group), default=0)
        same = sum(experience(other) == experience(item) for other in group)
        return sight_score(plan.city, item.name, item.category or "", preferences,
                           distance=distance, tags=item.sight_tags, similar_count=same)

    originals = [list(day.attractions) for day in plan.days]
    groups = [[item for item in stops if item.reservation] for stops in originals]
    parks = []
    pending = []
    for index, stops in enumerate(originals):
        for item in stops:
            item.visit_duration = visit_minutes(item.name, item.category or "", item.visit_duration)
            if not item.reservation:
                queue = parks if is_full_day(item.name, item.category or "") else pending
                queue.append((index, item))

    omitted = []
    for index, park in parks:
        empty_days = [day_index for day_index, group in enumerate(groups) if not group]
        if not empty_days:
            if protected(park):
                omitted.append(park.name)
            continue
        target = min(empty_days, key=lambda day_index: abs(day_index - index))
        groups[target].append(park)

    # 先建立各日已有的片区，不能让较早的空日抢走次日已成组的候选。
    for index, group in enumerate(groups):
        local = [item for day_index, item in pending if day_index == index]
        if group or not local:
            continue
        anchor = max(local, key=lambda item: rank(item, []) + min(2, sum(
            other is not item and _dist_m(_coord_of(item), _coord_of(other)) <= NEARBY_METERS
            for other in local
        )))
        group.append(anchor)
        pending.remove((index, anchor))

    pending.sort(key=lambda pair: (protected(pair[1]), rank(pair[1], [])), reverse=True)
    for original, attraction in pending[:]:
        group = groups[original]
        if group and _fits(group, attraction):
            group.append(attraction)
            pending.remove((original, attraction))

    for index, group in enumerate(groups):
        if not group and pending:
            group.append(_select_anchor(pending, groups, index))

    for original, attraction in pending:
        feasible = [index for index, group in enumerate(groups) if _fits(group, attraction)]
        if not feasible:
            if protected(attraction):
                omitted.append(attraction.name)
            continue

        def score(index: int) -> float:
            group = groups[index]
            closest = min((_dist_m(_coord_of(attraction), _coord_of(item)) for item in group), default=0)
            return closest + _load(group) * 8 + abs(index - original) * 180

        groups[min(feasible, key=score)].append(attraction)

    # 候选足够且动线允许时，从富余日期向较空的普通日期挪动同片区景点。
    for target in groups:
        if len(target) != 1 or _load(target) >= 210:
            continue
        movable = [
            (source, item) for source in groups if source is not target and len(source) >= 3
            for item in source if not item.reservation and _fits(target, item)
        ]
        if movable:
            source, item = min(movable, key=lambda pair: _dist_m(_coord_of(target[0]), _coord_of(pair[1])))
            source.remove(item)
            target.append(item)

    landmarks = None
    if request and any(not group for group in groups):
        landmarks = diverse_landmarks(plan.city)
        for group in groups:
            if group:
                continue
            booked = [item for other in groups for item in other]
            candidates = [
                _attraction_from_poi(poi) for poi in landmarks
                if not is_full_day(poi["name"], poi.get("type") or "")
                and not any(same_visit(poi["name"], item.name, plan.city) for item in booked)
            ]
            if candidates:
                group.append(max(candidates, key=lambda item: (
                    all(_dist_m(_coord_of(item), _coord_of(other)) > NEARBY_METERS for other in booked),
                    rank(item, []),
                )))
    ordinary = [group for group in groups if group and not any(
        is_full_day(item.name, item.category or "") for item in group
    )]
    target_minutes = min(320, max(230, round(sum(map(_load, ordinary)) / len(ordinary)))) if ordinary else 230
    used = {item.poi_id for group in groups for item in group if item.poi_id}

    def independent(item: Attraction) -> bool:
        return not any(
            same_visit(item.name, other.name, plan.city)
            or is_substop(item.name, item.parent_poi_id, other.name, other.poi_id or "", plan.city)
            or is_substop(other.name, other.parent_poi_id, item.name, item.poi_id or "", plan.city)
            for group in groups for other in group
        )
    for day_index, (day, group) in enumerate(zip(plan.days, groups)):
        day.attractions = group
        day.alternative_poi_ids = []
        if not group:
            plan.requirement_notes.append(RequirementNote(
                requirement=f"{day.date} 景点安排", status="unmet",
                note="当前核对通过的候选不足，未能为这一天安排独立片区。",
            ))
            continue
        if any(is_full_day(item.name, item.category or "") for item in group):
            continue
        if not museum_trip:
            museums = [item for item in group if experience(item) == "museum"]
            pinned = sum(protected(item) for item in museums)
            optional_museums = sorted((item for item in museums if not protected(item)),
                                      key=lambda item: rank(item, []), reverse=True)
            # 先保留代表性场馆，再腾出时间给同片区的其他体验。
            for item in optional_museums[max(0, 2 - pinned):]:
                group.remove(item)
                if item.poi_id:
                    day.alternative_poi_ids.append(item.poi_id)
        low_priority = sorted(
            (item for item in group if not protected(item)
             and recognition(item) < 2),
            key=lambda item: rank(item, []),
        )
        start = _clock((request.depart_time or "09:00") if request and day_index == 0 else "09:00")
        short_day = any(word in requirement for word in ("半日", "半天", "提早入住", "提前入住", "早点回酒店", "下午休息"))

        def needs_sights() -> bool:
            return (not short_day and (len(group) < (4 if request else 2) or _load(group) < target_minutes
                    or bool(request and _finish_estimate(group, request, start) < 17 * 60)))

        if not needs_sights() and not low_priority:
            continue
        anchor = next((item for item in group if item not in low_priority), group[0])
        if request and landmarks is None:
            landmarks = diverse_landmarks(plan.city)
        candidates = _nearby_sights(anchor, set(used), plan.city, landmarks or [])

        def fits_experiences(item: Attraction, stops: list[Attraction]) -> bool:
            return museum_trip or experience(item) != "museum" or sum(
                experience(existing) == "museum" for existing in stops
            ) < 2

        for old in low_priority:
            others = [item for item in group if item is not old]
            choices = [item for item in candidates if item.poi_id not in used and independent(item) and _fits(others, item)
                       and fits_experiences(item, others)
                       and recognition(item) >= 2
                       and (others or _dist_m(_coord_of(old), _coord_of(item)) <= NEARBY_METERS)
                       and (not request or _finish_estimate(
                           [item if stop is old else stop for stop in group], request, start, include_dinner=True
                       ) <= DAY_TARGET_END)]
            if choices:
                replacement = max(choices, key=lambda item: (
                    recognition(item), rank(item, others or [old]),
                ))
                group[group.index(old)] = replacement
                used.add(replacement.poi_id)
                if old.poi_id and experience(old) == "museum":
                    day.alternative_poi_ids.append(old.poi_id)

        while needs_sights():
            eligible = [
                item for item in candidates if item.poi_id not in used and independent(item) and _fits(group, item)
                and fits_experiences(item, group)
                and (len(group) < 4 or recognition(item) >= 2)
                and (not request or _finish_estimate(
                    [*group, item], request, start, include_dinner=True
                ) <= DAY_TARGET_END)
            ]
            if not eligible:
                break
            candidate = max(eligible, key=lambda item: (
                recognition(item), rank(item, group),
            ))
            group.append(candidate)
            used.add(candidate.poi_id)
    for day, original in zip(plan.days, originals):
        available = [
            item.poi_id for item in original if item.poi_id and not protected(item) and independent(item)
            and experience(item) == "museum"
            and any(_dist_m(_coord_of(item), _coord_of(stop)) <= NEARBY_METERS for stop in day.attractions)
        ]
        day.alternative_poi_ids = list(dict.fromkeys([*day.alternative_poi_ids, *available]))[:4]
    omitted = [name for name in omitted if not any(
        same_visit(name, item.name, plan.city) for group in groups for item in group
    )]
    if omitted:
        plan.requirement_notes.append(RequirementNote(
            requirement=f"指定景点 · {'、'.join(dict.fromkeys(omitted))}", status="unmet",
            note="受片区、全天乐园或日程容量限制，未能安排你指定的这些景点。",
        ))


def _finish_estimate(
    stops: list[Attraction], request: TripRequest, start: int, point=None, hotel=None,
    *, include_dinner: bool = False,
) -> int:
    now = start
    previous = point or (_coord_of(stops[0]) if stops else None)
    for stop in stops:
        target = _coord_of(stop)
        if previous != target:
            now += math.ceil(estimate_travel_minutes(request, previous, target) * 1.15)
        if stop.reservation:
            now = max(now, _clock(stop.reservation.time))
        now += stop.visit_duration
        previous = target
    lunch = 45 if start < 14 * 60 and now > 11 * 60 + 30 else 0
    now += lunch
    if include_dinner:
        now = max(now, 17 * 60 + 30) + 60
    if hotel:
        now += math.ceil(estimate_travel_minutes(request, previous, _coord_of(hotel)) * 1.15)
    return now


def trim_overfull_days(plan: TripPlan, request: TripRequest) -> None:
    """为交通、午晚餐和到酒店留出时间。预约和当天唯一的景点始终保留。"""
    for day in plan.days:
        start = _clock(day.depart_time)
        departure = day.departure
        point = ((departure.location.longitude, departure.location.latitude)
                 if departure and departure.location else None)

        def estimate(stops: list[Attraction]) -> int:
            location = None if departure and departure.from_first_stop else point
            return _finish_estimate(stops, request, start, location, day.hotel, include_dinner=True)

        while len(day.attractions) > 1 and estimate(day.attractions) > DAY_TARGET_END:
            optional = min(
                (item for item in reversed(day.attractions) if not item.reservation and not explicitly_requested(
                    item.name, request.free_text_input or "", plan.city
                )),
                key=lambda item: prominence(plan.city, item.name, item.category or "", item.sight_tags), default=None,
            )
            if optional is None:
                break
            day.attractions.remove(optional)
        if day.attractions and estimate(day.attractions) >= 24 * 60:
            plan.requirement_notes.append(RequirementNote(
                requirement=f"{day.date} 当日结束", status="unmet",
                note="按当前出发时间与保留的景点估算，行程可能跨日，请核对并调整。",
            ))
