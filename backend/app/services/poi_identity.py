"""高德景点实体核对及上级地点去重。"""

import re
import unicodedata

from .amap_rest import haversine_meters

_NON_DESTINATION = ("地名地址信息", "交通设施服务", "道路附属设施", "住宿服务", "商务住宅")
_AMENITIES = ("售票处", "检票处", "服务中心", "游客中心", "停车场", "入口", "出口", "自动售货", "观光车", "观光巴士", "旅游专线")
_CLOSURE_MARKERS = ("装修中", "施工中", "改造中", "暂停开放", "暂停营业", "暂时关闭",
                    "临时关闭", "暂不开放", "闭馆改造", "闭馆维修", "永久关闭", "已停业")
_SPECIALIST_TOPICS = ("殡葬", "殡仪", "公墓", "火葬", "骨灰堂")
_SHANGHAI_MUSEUM = "上海博物馆"


def venue_key(name: str, city: str = "") -> str:
    def normalize(text: str) -> str:
        return "".join(char for char in unicodedata.normalize("NFKC", text).casefold() if char.isalnum())

    key, prefix = normalize(name), normalize(city).removesuffix("市")
    if prefix and key.startswith(prefix) and len(key) > len(prefix):
        return key[len(prefix):].removeprefix("市")
    return key


_MUSEUM_FACILITY = re.compile(
    r"^(?P<main>.+?(?:博物馆|美术馆|科技馆|纪念馆))[\s（(·－—-]*"
    r"(?:[东西南北](?:楼|区)(?:[\s·－—-]*(?:展馆|展区|展厅|屋顶花园|游客中心))?"
    r"|屋顶花园|游客中心|服务中心|展厅|陈列室|[^（）()]{1,12}(?:展厅|陈列室))[）)]?$"
)


def visit_title(name: str, city: str) -> str:
    """识别馆内设施和简称，保留真正分馆的独立身份。"""
    title = name.strip()
    wing = _MUSEUM_FACILITY.fullmatch(title)
    if wing:
        title = wing.group("main")
    if city.strip().removesuffix("市") == "上海" and venue_key(title, city) == "历史博物馆":
        return "上海市历史博物馆"
    return title


def is_internal_facility(name: str) -> bool:
    return bool(_MUSEUM_FACILITY.fullmatch(name.strip()))


def same_visit(first: str, second: str, city: str) -> bool:
    return venue_key(visit_title(first, city), city) == venue_key(visit_title(second, city), city)


def planning_sight_name(name: str, category: str, description: str, city: str) -> str:
    """明确计划游玩主题乐园时，查找实体入口对应的乐园 POI。"""
    if (city.strip().removesuffix("市") == "上海"
            and venue_key(name, city) == "迪士尼度假区"
            and any(hint in category + description for hint in
                    ("主题乐园", "迪士尼乐园", "全天畅玩", "全天游玩", "园内项目"))):
        return "上海迪士尼乐园"
    return visit_title(name, city)


def has_closure_notice(text: str) -> bool:
    return any(marker in text for marker in _CLOSURE_MARKERS)


def is_general_tourism(name: str) -> bool:
    """面向普通旅行的自动推荐，不限制用户主动指定的可参观场馆。"""
    return not any(word in name for word in _SPECIALIST_TOPICS)


def is_destination(poi: dict) -> bool:
    name, category = poi.get("name") or "", poi.get("type") or ""
    primary_type = category.split("|", 1)[0]
    return bool(poi.get("id") and name
                and not any(word in primary_type for word in _NON_DESTINATION)
                and not is_internal_facility(name)
                and not any(word in name for word in _AMENITIES)
                and "信息咨询中心" not in primary_type
                and not any(has_closure_notice(poi.get(field) or "")
                            for field in ("name", "keytag", "open_today")))


def is_substop(name: str, parent_id: str, parent_name: str, candidate_parent_id: str, city: str) -> bool:
    """地图上级关系也用于地理归属。独立场馆与所在广场可分别游览。"""
    if is_internal_facility(name) and same_visit(name, parent_name, city):
        return True
    for separator in ("-", "－", "—"):
        if separator in name and venue_key(name.split(separator, 1)[0], city) == venue_key(parent_name, city):
            return True
    return bool(parent_id and parent_id == candidate_parent_id and not any(
        label in name for label in ("博物馆", "美术馆", "科技馆", "纪念馆", "水族馆", "剧院", "独立展馆")
    ))


def resolve_sight(name: str, city: str, candidates: list[dict], *, poi_id: str = "",
                  nearby: list[dict] | None = None) -> dict | None:
    """同名地名与公交站先过滤。普通规划可按当天动线选博物馆的具体馆区。"""
    key = venue_key(name, city)
    eligible = {poi["id"]: poi for poi in candidates if is_destination(poi)}
    exact = [poi for poi in eligible.values() if venue_key(poi["name"], city) == key]
    if poi_id in eligible and eligible[poi_id] in exact:
        return eligible[poi_id]
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        first = exact[0]
        if all(haversine_meters(first["longitude"], first["latitude"], poi["longitude"], poi["latitude"]) <= 150
               for poi in exact[1:]):
            return next((poi for poi in exact if not poi.get("parent_id")), first)
        return None

    if city.strip().removesuffix("市") == "上海" and key == venue_key(_SHANGHAI_MUSEUM, city):
        branches = [poi for poi in eligible.values() if re.fullmatch(
            r"上海博物馆(?:人民广场馆|东馆)", venue_key(poi["name"])
        )]
        if branches and poi_id in {poi["id"] for poi in branches}:
            return eligible[poi_id]
        if branches and nearby is not None:
            if nearby:
                return min(branches, key=lambda poi: sum(haversine_meters(
                    poi["longitude"], poi["latitude"], stop["longitude"], stop["latitude"]
                ) for stop in nearby))
            return branches[0]
        if len(branches) == 1:
            return branches[0]
    return None
