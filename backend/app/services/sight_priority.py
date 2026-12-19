"""默认景点偏好。地标名称用于检索与排序，地点信息仍由地图服务核对。"""

import re
from time import monotonic

from . import amap_rest
from .poi_identity import is_general_tourism, resolve_sight

LANDMARKS = {
    "上海": (
        ("外滩", "外滩风景区", "外滩万国建筑博览群"),
        ("东方明珠广播电视塔", "东方明珠", "东方明珠塔"),
        ("豫园",), ("南京路步行街", "南京东路步行街"),
        ("上海中心大厦",), ("上海博物馆", "上海博物馆人民广场馆", "上海博物馆东馆"),
        ("上海自然博物馆",), ("上海迪士尼乐园",), ("静安寺",),
        ("上海市历史博物馆", "上海历史博物馆"), ("人民广场",), ("人民公园", "上海人民公园"),
        ("上海新天地", "新天地"), ("上海大剧院",), ("苏州河步道",),
        ("上海城市规划展示馆",), ("上海城隍庙", "城隍庙"), ("四行仓库抗战纪念馆",),
        ("复兴公园",), ("田子坊",), ("武康大楼",), ("上海体育博物馆",),
        ("中共一大会址", "中共一大会址纪念馆"), ("上海天文馆",), ("上海海洋水族馆",),
        ("上海科技馆",), ("中华艺术宫", "中华艺术宫(上海美术馆)"),
        ("世纪公园",), ("上海动物园",), ("上海世博会博物馆",), ("龙华寺",),
    ),
}
_EXPERIENCES = {
    "museum": ("博物馆", "陈列馆", "纪念馆", "展览馆", "展馆", "美术馆", "科技馆", "展示馆"),
    "performance": ("剧院", "音乐厅"),
    "street": ("步行街", "历史街区", "老街", "古镇", "滨江", "外滩", "新天地", "步道", "街区"),
    "park": ("公园", "园林", "植物园", "湿地", "绿地", "豫园"),
    "heritage": ("古迹", "历史建筑", "寺", "庙", "会址"),
    "landmark": ("广场", "观景台", "广播电视塔", "大厦", "大楼", "天文台"),
}
_DIVERSE_LANDMARKS = {
    "上海": (
        "南京路步行街", "外滩", "豫园", "人民公园", "上海新天地", "东方明珠广播电视塔",
        "静安寺", "上海大剧院", "上海博物馆(人民广场馆)", "上海市历史博物馆",
        "上海自然博物馆", "复兴公园", "武康大楼", "四行仓库抗战纪念馆", "上海中心大厦",
        "上海海洋水族馆", "世纪公园", "中华艺术宫", "龙华寺",
    ),
}
EXHIBIT_SEARCH = "博物馆|美术馆|展览馆|科技馆|纪念馆"
PUBLIC_SIGHT_SEARCH = "步行街|历史街区|历史建筑|公园|园林|广场|观景台|寺庙|大剧院"
_SPECIALTY = ("恋爱博物馆", "手表博物馆", "钟表博物馆", "中药博物馆", "品牌博物馆", "企业博物馆", "体验馆")

_INTERESTS = {
    "历史": ("历史", "古", "博物馆", "建筑", "园林", "寺", "文物"),
    "文化": ("历史", "博物馆", "建筑", "展览", "纪念馆", "美术馆"),
    "自然": ("公园", "园林", "植物园", "湿地", "山", "湖"),
    "艺术": ("美术馆", "艺术", "展览", "博物馆"),
    "亲子": ("乐园", "动物", "科技馆", "水族馆", "公园"),
    "购物": ("商场", "步行街", "商业街"),
    "美食": ("老街", "步行街", "夜市"),
}


def _key(value: str) -> str:
    return re.sub(r"[\s（）()·\-]", "", value).casefold()


def experience_group(name: str, category: str = "") -> str:
    for label in (name, category):
        for group, terms in _EXPERIENCES.items():
            if any(term in label for term in terms):
                return group
    return "other"


def landmark_keywords(city: str) -> str:
    groups = LANDMARKS.get(city.strip().removesuffix("市"), ())
    return "|".join(group[0] for group in groups)


_LANDMARK_CACHE: dict[tuple[str, str], tuple[float, dict]] = {}


def diverse_landmarks(city: str) -> list[dict]:
    """按地标全名核对高德实体，缓存已定位的常用景点。"""
    city = city.strip().removesuffix("市")
    landmarks = []
    for name in _DIVERSE_LANDMARKS.get(city, ()):
        key = city, name
        cached = _LANDMARK_CACHE.get(key)
        if cached and monotonic() < cached[0]:
            landmarks.append(cached[1])
            continue
        poi = resolve_sight(name, city, amap_rest.place_text(name, city, limit=10))
        if poi:
            _LANDMARK_CACHE[key] = monotonic() + 3600, poi
            landmarks.append(poi)
    return landmarks


def prominence(city: str, name: str, category: str = "", tags: str = "") -> int:
    city = city.strip().removesuffix("市")
    name_key = _key(name).removeprefix(city)
    if any(name_key == _key(alias).removeprefix(city)
           for group in LANDMARKS.get(city, ()) for alias in group):
        return 3
    evidence = (category + " " + tags).upper()
    if re.search(r"(?<![A-Z0-9])(?:[45]A|A{4,5})(?![A-Z0-9])", evidence):
        return 2
    if (re.search(r"[（(][^）)]*店[）)]\s*$", name)
            or any(word in name for word in _SPECIALTY)):
        return 0
    return 1


def is_automatic_sight(poi: dict, city: str) -> bool:
    """默认推荐过滤被地图标成风景名胜的附属体验项目。"""
    name = poi.get("name") or ""
    category = poi.get("type") or ""
    tags = poi.get("keytag") or ""
    if not is_general_tourism(name):
        return False
    if prominence(city, name, category, tags) >= 2:
        return True
    if (re.search(r"(?:街道|社区|乡镇).*图书馆", name)
            or any(word in name for word in ("社区活动中心", "社区文化", "党群服务中心"))):
        return False
    return not (
        poi.get("parent_id")
        and any(word in category + tags for word in ("主题公园", "主题乐园", "沉浸式", "互动体验", "体验馆"))
    )


def sight_score(city: str, name: str, category: str, preferences=(), *, distance: float = 0,
                tags: str = "", similar_count: int = 0) -> float:
    label = name + category
    interest = sum(1 for key, terms in _INTERESTS.items()
                   if any(key in preference for preference in preferences)
                   and any(term in label for term in terms))
    return prominence(city, name, category, tags) * 3 + min(interest, 2) - distance / 1200 - similar_count * 2


def explicitly_requested(name: str, requirement: str, city: str) -> bool:
    name_key = _key(name).removeprefix(city.strip().removesuffix("市"))
    return bool(name_key and name_key in _key(requirement))
