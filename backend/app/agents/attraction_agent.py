"""景点智能体筛选附近可定位的候选，并说明查询是否完整。"""

import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from ..models.itinerary import AnalyzeRequest
from ..services import amap_rest
from ..services.poi_identity import is_destination, is_substop, same_visit
from ..services.sight_priority import (
    EXHIBIT_SEARCH, PUBLIC_SIGHT_SEARCH, diverse_landmarks, experience_group, is_automatic_sight, landmark_keywords, prominence, sight_score,
)


INDOOR_KEYS = [
    "博物馆",
    "美术馆",
    "艺术中心",
    "艺术馆",
    "展览",
    "展馆",
    "科技馆",
    "纪念馆",
    "图书馆",
    "大剧院",
    "音乐厅",
    "水族馆",
    "海洋馆",
    "商场",
    "百货",
    "酒店",
    "宾馆",
    "餐厅",
    "剧院",
    "文化中心",
    "规划馆",
]
OUTDOOR_KEYS = [
    "公园",
    "园林",
    "广场",
    "步行街",
    "外滩",
    "风景区",
    "古镇",
    "植物园",
    "乐园",
    "湿地",
    "园",
    "山",
    "湖",
    "寺",
    "庙",
    "塔",
    "街",
]


def classify_indoor(name: str, category: str = "", provided: Optional[bool] = None) -> Tuple[Optional[bool], str]:
    if provided is not None:
        return provided, "confirmed"
    text = f"{name} {category}"
    for key in INDOOR_KEYS:
        if key in text:
            return True, "inferred"
    for key in OUTDOOR_KEYS:
        if key in text:
            return False, "inferred"
    return None, "pending"


def _norm_poi_name(name: Any) -> str:
    return re.sub(r"[\s()（）·•\-—]", "", str(name or "")).lower()


def _canonical_poi_name(name: Any) -> str:
    """备选去重用的核心名称：去掉括号说明、方位展馆/楼座后缀与服务设施后缀。"""
    text = re.sub(r"[（(][^）)]*[）)]", "", str(name or ""))
    text = re.sub(r"(?:[-－—\s]?[东西南北](?:区(?:展馆|展区|展厅)?|(?:楼|馆|区|厅|座)))$", "", text)
    text = re.sub(r"(?:游客服务中心|游客中心|服务中心|服务点)$", "", text)
    return _norm_poi_name(text)


def _same_poi_name(a: Any, b: Any) -> bool:
    na, nb = _canonical_poi_name(a), _canonical_poi_name(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    if len(na) >= 3 and len(nb) >= 3:
        return na in nb or nb in na
    return False


EXCLUDE_POI_KEYS = [
    "公交站", "停车场", "停车点", "停车", "地铁站", "出入口", "入口", "出口", "售票", "检票",
    "码头", "机场", "火车站", "游客服务中心", "游客中心", "游客服务", "服务中心", "服务点",
    "信息咨询", "咨询中心", "服务台", "讲解", "导览", "寄存", "母婴", "医务", "警务",
    "文创", "纪念品", "礼品", "书店", "商店", "便利店", "餐厅", "咖啡", "茶饮", "餐饮",
    "培训", "学校", "医院", "银行", "ATM", "卫生间", "充电站", "加油", "小区", "公寓",
    "酒店", "宾馆", "旅行社", "管理处", "办公区", "暂停开放", "暂停营业", "装修中",
]
EXCLUDE_POI_TYPES = [
    "体育休闲服务", "休闲娱乐", "生活服务", "住宿服务", "汽车服务", "医疗保健服务",
    "金融保险服务", "公司企业", "交通设施服务", "道路附属设施",
]
VENUE_TYPE_KEYS = ["博物馆", "展览馆", "美术馆", "科技馆", "文化馆", "图书馆", "纪念馆", "艺术馆", "规划馆", "购物中心", "商场"]


def _is_excluded_poi(poi: Dict[str, Any]) -> bool:
    """排除服务设施、附属门店与休闲娱乐类 POI，避免出现在替换备选中。"""
    name = str(poi.get("name") or "")
    poi_type = str(poi.get("type") or "")
    text = f"{name} {poi_type}"
    if any(k in text for k in EXCLUDE_POI_KEYS):
        return True
    if any(k in poi_type for k in EXCLUDE_POI_TYPES):
        return True
    if re.search(r"[（(][^）)]*店[）)]", name):
        return True
    return False


def _is_indoor_candidate(poi: Dict[str, Any], existing_norm: List[str]) -> bool:
    name = str(poi.get("name") or "")
    poi_type = str(poi.get("type") or "")
    if not name or _is_excluded_poi(poi):
        return False
    if "交通设施服务" in poi_type or "风景名胜" in poi_type:
        return False
    n = _canonical_poi_name(name)
    for ex in existing_norm:
        if not ex:
            continue
        if n == ex:
            return False
        if len(ex) >= 3 and len(n) >= 3 and (ex in n or n in ex):
            return False
    if not any(k in poi_type for k in VENUE_TYPE_KEYS) and not any(k in name for k in VENUE_TYPE_KEYS):
        return False
    return True


class AttractionAgent:
    def alternatives(
        self, request: AnalyzeRequest, affected_stop: dict, stops: list[dict], require_indoor: bool, stats: dict,
    ) -> tuple[list[dict], str, str]:
        existing_ids = {s.get("poi_id") for s in stops}
        existing_norm = [_canonical_poi_name(s["name"]) for s in stops]
        want = request.max_candidates
        center = affected_stop["longitude"], affected_stop["latitude"]
        shortlist: List[Dict[str, Any]] = []

        def eligible(poi: dict) -> bool:
            name = poi.get("name") or ""
            poi_id = poi.get("id")
            if not poi_id or poi_id in existing_ids or poi.get("longitude") is None or poi.get("latitude") is None:
                return False
            if not is_destination(poi) or _is_excluded_poi(poi):
                return False
            if not request.alternative_keywords and not is_automatic_sight(poi, request.city):
                return False
            if require_indoor and not _is_indoor_candidate(poi, existing_norm):
                return False
            return not any(
                _same_poi_name(name, stop["name"]) or same_visit(name, stop["name"], request.city)
                or is_substop(name, poi.get("parent_id") or "", stop["name"], stop.get("poi_id") or "", request.city)
                or is_substop(stop["name"], stop.get("parent_poi_id") or "", name, poi_id, request.city)
                for stop in stops
            )

        def append(poi: dict) -> None:
            if not any(
                poi["id"] == other["id"]
                or _same_poi_name(poi["name"], other["name"])
                or same_visit(poi["name"], other["name"], request.city)
                for other in shortlist
            ):
                shortlist.append(poi)

        queries = [(request.radius, request.alternative_keywords)]
        if not request.alternative_keywords:
            exhibit_radius = max(request.radius, 2000)
            if require_indoor:
                queries = [
                    (exhibit_radius, EXHIBIT_SEARCH),
                    (exhibit_radius, "艺术馆|文化馆|图书馆|购物中心"),
                ]
            else:
                public_radius = max(request.radius, 2800)
                queries = [
                    (public_radius, landmark_keywords(request.city)),
                    (public_radius, PUBLIC_SIGHT_SEARCH),
                    (exhibit_radius, EXHIBIT_SEARCH),
                ]

        pool = {}
        error = ""
        nearby_time = datetime.now().strftime("%H:%M:%S")
        for radius, keywords in queries:
            if not keywords:
                continue
            stats["nearby_requests"] += 1
            try:
                pois = amap_rest.around_search(center, radius=radius, keywords=keywords,
                                              types=request.alternative_types, limit=20, strict=True)
            except amap_rest.PlaceSearchError as exc:
                error = str(exc)
                continue
            pool.update({poi["id"]: poi for poi in pois if eligible(poi)})

        if not request.alternative_keywords:
            for poi in diverse_landmarks(request.city):
                if eligible(poi) and amap_rest.haversine_meters(*center, poi["longitude"], poi["latitude"]) <= 3000:
                    pool.setdefault(poi["id"], poi)

            for poi_id in dict.fromkeys(request.alternative_poi_ids):
                if len(shortlist) >= min(2, want - 1):
                    break
                if poi_id in existing_ids or not re.fullmatch(r"[A-Za-z0-9]{1,32}", poi_id):
                    continue
                poi = pool.get(poi_id)
                if poi is None:
                    stats["detail_requests"] += 1
                    detail = amap_rest.place_detail(poi_id)
                    if detail.get("id") != poi_id or detail.get("city", "").removesuffix("市") != request.city.removesuffix("市"):
                        continue
                    poi = {**detail, "open_today": detail.get("opentime_today"), "detail": detail}
                if eligible(poi) and amap_rest.haversine_meters(*center, poi["longitude"], poi["latitude"]) <= 3000:
                    append(poi)

        while pool and len(shortlist) < want:
            def score(poi: dict) -> tuple[int, float]:
                category = poi.get("type") or ""
                group = experience_group(poi["name"], category)
                repeated = sum(experience_group(item["name"], item.get("type") or "") == group for item in shortlist)
                distance = poi.get("distance_meters") or amap_rest.haversine_meters(*center, poi["longitude"], poi["latitude"])
                tags = poi.get("keytag") or ""
                return (prominence(request.city, poi["name"], category, tags),
                        sight_score(request.city, poi["name"], category, distance=distance,
                                    tags=tags, similar_count=repeated))

            best = max(pool.values(), key=score)
            pool.pop(best["id"])
            append(best)

        return shortlist, nearby_time, "" if shortlist else error
