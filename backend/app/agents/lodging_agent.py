"""住宿智能体筛选酒店并为各晚分配已定位的地点。"""

import copy
import re
from typing import Any, Dict, List, Optional, Tuple

from ..models.schemas import Hotel, Location, TripPlan, TripRequest
from ..services import amap_rest
from ..services.planning_geography import _center, _coord_of, _dist_m, estimate_travel_minutes


_NEARBY_HOTEL_CACHE: Dict[tuple, List[Hotel]] = {}


HOTEL_PLACEHOLDER_WORDS = ("建议", "预订", "片区", "一带", "性价比", "住宿首选", "连锁经济型", "待定", "可选")
HOTEL_ENTITY_WORDS = (
    "酒店", "宾馆", "旅馆", "旅社", "民宿", "客栈", "公寓", "饭店", "招待所",
    "度假", "旅居", "hotel", "inn", "hostel",
)
# 住宿类 POI 里的附属设施与餐饮门店不是可入住的酒店本体
HOTEL_NON_LODGING_WORDS = (
    "大堂", "前台", "餐厅", "餐饮", "咖啡", "商店", "超市", "便利店", "停车场",
    "售票", "地铁站", "公交站", "服务中心", "游客中心", "检票口", "入口", "出口",
    "会议室", "宴会厅", "健身房", "游泳池", "会所", "管理处", "办事处", "办公室",
    "商务中心", "酒楼", "大堂吧", "休息厅", "接待处",
)
# 高德 POI 大类编码：100000 住宿服务（含 100100 宾馆酒店、100200 旅馆招待所）
LODGING_POI_TYPES = "100000"

NEXT_STOP_HOTEL_RADIUS_M = 4500
_HOTEL_PROXIMITY_REQUIREMENT = re.compile(
    r"(?:(?:第)?(?P<night>(?:[0-9]{1,2}|[一二三四五六七八九]?十[一二三四五六七八九]?|[一二两三四五六七八九]))晚|首晚|首夜|每晚|当晚)?"
    r"(?:的)?(?:酒店|住宿|住处)?(?:安排在|住在|选择在|选在|尽量|要|需|应)*"
    r"(?:靠近|临近|邻近|离|在)(?:次日|第二天|隔天|下一天)"
    r"(?:的)?(?:首个景点|第一个景点|首站|第一站)(?:附近|近一点|近)?"
)


def _is_placeholder_hotel_name(name: Any) -> bool:
    """识别模型未查到具体酒店时写出的攻略式占位名称，如“迪士尼周边经济型酒店（建议预订…）”。

    真实酒店允许长名称和品牌名，先按明显攻略词与附属设施判断，名称含实体词时不因
    “附近/周边”这类描述被误删；无法用高德核实的名称仍由 _finalize_plan 兜底处理。
    """
    text = str(name or "").strip()
    if not text:
        return True
    if any(word in text for word in HOTEL_NON_LODGING_WORDS):
        return True
    if any(word in text for word in HOTEL_PLACEHOLDER_WORDS):
        return True
    if len(text) > 48:
        return True
    lowered = text.lower()
    if any(word in lowered for word in HOTEL_ENTITY_WORDS):
        return False
    return any(word in text for word in ("附近", "周边")) or len(text) < 3


def _is_lodging_poi(poi: Dict[str, Any]) -> bool:
    """高德周边/关键词结果是否为可入住的住宿实体，排除餐饮、大堂等住宿服务相关点。"""
    name = str(poi.get("name") or "").strip()
    if not name or _is_placeholder_hotel_name(name):
        return False
    code = str(poi.get("typecode") or "").split("|")[0].strip()
    ptype = str(poi.get("type") or "").split("|")[0].strip()
    if not (code.startswith("10") or ptype.startswith("住宿服务")):
        return False
    # 100000「住宿服务相关」既包含民宿，也包含酒店餐厅、大堂等附属点
    if code == "100000" or "住宿服务相关" in ptype:
        return any(word in name.lower() for word in HOTEL_ENTITY_WORDS)
    return True


# 高德 business.keytag 给出住宿档位，但住宿类 POI 通常没有 cost（房价）；
# 因此按档位给出可比较的参考价区间，供前端展示和预算区分，不冒充实时房价。
HOTEL_TIER_PRICE = {
    "经济型": ("约 ¥150-300/晚", 220),
    "舒适型": ("约 ¥300-500/晚", 400),
    "高档型": ("约 ¥500-900/晚", 700),
    "豪华型": ("约 ¥900 以上/晚", 1200),
    "民宿": ("约 ¥200-600/晚", 400),
}
HOTEL_TIER_KEYS = (
    ("经济型", ("经济型", "快捷酒店", "青年旅舍", "旅馆", "招待所", "经济型连锁")),
    ("舒适型", ("舒适型", "商务酒店", "连锁", "三星级", "三钻", "轻奢")),
    ("高档型", ("高档型", "四星级", "四钻")),
    ("豪华型", ("豪华型", "五星级", "五钻", "度假酒店", "别墅酒店")),
    ("民宿", ("民宿", "农家院", "农家乐", "特色住宿", "客栈")),
)
HOTEL_BRAND_TIERS = (
    ("经济型", ("汉庭", "如家", "锦江之星", "7天", "七天", "格林豪泰", "速8", "布丁", "海友")),
    ("舒适型", ("全季", "亚朵", "桔子", "维也纳", "智选假日", "希岸", "丽枫")),
    ("豪华型", ("万豪", "希尔顿", "凯悦", "香格里拉", "半岛", "丽思", "洲际", "威斯汀", "悦榕庄")),
)
# 住宿偏好 → 允许的档位（按优先级）
HOTEL_ACCOMMODATION_TIERS = {
    "经济型酒店": ("经济型", "舒适型"),
    "舒适型酒店": ("舒适型", "经济型", "高档型"),
    "豪华酒店": ("豪华型", "高档型"),
    "民宿": ("民宿", "舒适型"),
}


def _hotel_tier(poi: Dict[str, Any]) -> str:
    """从高德 keytag / typecode / 品牌名推断住宿档位。"""
    text = f"{poi.get('keytag') or ''} {poi.get('type') or ''}"
    name = str(poi.get("name") or "")
    for tier, keys in HOTEL_TIER_KEYS:
        if any(k in text for k in keys):
            return tier
    code = str(poi.get("typecode") or "").split("|")[0].strip()
    if code in ("100101", "100102"):
        return "豪华型"
    if code == "100103":
        return "高档型"
    if code in ("100100", "100104", "100105", "100200"):
        return "舒适型"
    for tier, brands in HOTEL_BRAND_TIERS:
        if any(b in name for b in brands):
            return tier
    return ""


def _preferred_hotel_tiers(acco: str) -> Tuple[str, ...]:
    return HOTEL_ACCOMMODATION_TIERS.get((acco or "").strip(), ())


def _hotel_from_poi(poi: Dict[str, Any], acco: str) -> Hotel:
    """把高德 POI 转为行程里的酒店对象，带上档位、评分与参考价格。"""
    tier = _hotel_tier(poi)
    price, estimated = HOTEL_TIER_PRICE.get(tier, ("约 ¥200-500/晚", 350))
    raw_cost = str(poi.get("cost") or "").strip()
    if raw_cost:
        try:
            value = float(raw_cost)
            if value > 0:
                price, estimated = f"约 ¥{int(value)}/晚（高德参考）", int(value)
        except ValueError:
            pass
    return Hotel(
        name=str(poi.get("name") or "").strip(),
        poi_id=str(poi.get("id") or ""),
        address=str(poi.get("address") or ""),
        location=Location(longitude=float(poi["longitude"]), latitude=float(poi["latitude"])),
        price_range=price,
        rating=str(poi.get("rating") or ""),
        distance="",
        type=tier or acco or "酒店",
        estimated_cost=estimated,
    )


def _collect_hotel_candidates(
    pois: List[Dict[str, Any]], acco: str, limit: int = 8, *, allow_fallback: bool = True
) -> List[Hotel]:
    """过滤非住宿 POI，并按住宿偏好档位优先返回带价格的候选。

    allow_fallback=False 时只返回符合偏好档位的酒店，供逐档扩大半径时使用。
    """
    preferred = _preferred_hotel_tiers(acco)
    primary: List[Hotel] = []
    secondary: List[Hotel] = []
    seen = set()
    for poi in pois:
        if not _is_lodging_poi(poi):
            continue
        name = str(poi.get("name") or "").strip()
        if name in seen or poi.get("longitude") is None or poi.get("latitude") is None:
            continue
        seen.add(name)
        hotel = _hotel_from_poi(poi, acco)
        if not preferred or hotel.type in preferred:
            primary.append(hotel)
        else:
            secondary.append(hotel)
    # 有符合偏好档位的酒店时不再混入其它档位；确无合适档位才回退其它档位
    if primary:
        if preferred:
            order = {tier: idx for idx, tier in enumerate(preferred)}
            primary.sort(key=lambda h: order.get(h.type, 99))
        return primary[:limit]
    return secondary[:limit] if allow_fallback else []


class LodgingAgent:
    def assign(self, plan: TripPlan, request: TripRequest) -> None:
        self._assign_night_hotels(plan, request)

    def verify_proximity_requirements(self, plan: TripPlan) -> None:
        """用最终的酒店和次日首站核对单独列出的住宿位置要求。"""
        digits = "零一二三四五六七八九"
        for item in plan.requirement_notes:
            title = re.sub(r"\s+", "", item.requirement).rstrip("。！")
            match = _HOTEL_PROXIMITY_REQUIREMENT.fullmatch(title)
            if not match:
                continue

            night = match["night"]
            if night is None and title.startswith(("首晚", "首夜")):
                night = "一"
            if night is None:
                nights = range(1, len(plan.days))
            elif night.isascii():
                nights = [int(night)]
            else:
                night = night.replace("两", "二")
                tens, separator, units = night.partition("十")
                if separator:
                    number = 10 * digits.index(tens or "一") + digits.index(units or "零")
                else:
                    number = digits.index(night)
                nights = [number]

            results = []
            for number in nights:
                if not 1 <= number < len(plan.days):
                    results.append(("partial", f"第{number}晚没有可核对的次日行程"))
                    continue
                day, next_day = plan.days[number - 1:number + 1]
                first = next_day.attractions[0] if next_day.attractions else None
                target = _coord_of(first)
                if target is None:
                    results.append(("partial", f"第{number}晚的次日首站未安排"))
                    continue
                hotel = _coord_of(day.hotel)
                if hotel is None:
                    results.append(("unmet", f"第{number}晚尚无已定位的酒店，次日首站为{first.name}"))
                    continue
                distance = _dist_m(hotel, target)
                status = "met" if distance <= NEXT_STOP_HOTEL_RADIUS_M else "unmet"
                detail = f"第{number}晚入住{day.hotel.name}，距次日首站{first.name}直线约 {round(distance)} 米"
                results.append((status, detail))

            statuses = {status for status, _ in results}
            item.status = statuses.pop() if len(statuses) == 1 else "partial"
            item.note = "。".join(detail for _, detail in results) + "。" if results else "本次行程没有跨日住宿。"

    def _nearby_hotel_candidates(
        self, center: Optional[Tuple[float, float]], request: TripRequest
    ) -> List[Hotel]:
        """按高德住宿服务类别在次日首站/当日终点周边搜真实酒店，逐档放宽关键词与半径。

        只按名称里的“酒店”二字搜索会漏掉汉庭、全季、和平饭店、各类民宿，也会把餐厅和
        酒店大堂当成酒店；改用 POI 大类 100000 加类型/名称过滤，并在无结果时扩到 8 公里。
        """
        if not center:
            return []
        acco = (getattr(request, "accommodation", "") or "").strip()
        if acco and not any(k in acco for k in ("酒店", "宾馆", "民宿", "旅馆", "客栈")):
            keyword = f"{acco}酒店"
        else:
            keyword = acco or "酒店"
        key = (round(center[0], 3), round(center[1], 3), keyword, "tier-v3")
        cached = _NEARBY_HOTEL_CACHE.get(key)
        if cached:
            return copy.deepcopy(cached)
        queries = (
            (2500, keyword, LODGING_POI_TYPES),
            (2500, "", LODGING_POI_TYPES),
            (4500, "", LODGING_POI_TYPES),
            (8000, "", LODGING_POI_TYPES),
        )
        result: List[Hotel] = []
        seen = set()
        for radius, kw, types in queries:
            pois = amap_rest.around_search(center, radius=radius, keywords=kw, types=types, limit=25)
            for hotel in _collect_hotel_candidates(pois, acco, allow_fallback=False):
                if hotel.name in seen:
                    continue
                seen.add(hotel.name)
                result.append(hotel)
            if len(result) >= 3:
                break
        if not result:
            # 该片区确实没有符合偏好档位的酒店，才放宽到其它档位保证有住宿
            pois = amap_rest.around_search(
                center, radius=8000, keywords="", types=LODGING_POI_TYPES, limit=25
            )
            result = _collect_hotel_candidates(pois, acco)
        result = result[:8]
        if result:
            # 空结果不缓存，避免某次高德抖动后同一片区一直查不到酒店
            _NEARBY_HOTEL_CACHE[key] = copy.deepcopy(result)
        return result

    def _city_hotel_candidates(self, request: TripRequest) -> List[Hotel]:
        """周边类别搜索仍无结果时，退回城市级关键词搜索，保证每晚都有可入住酒店。"""
        city = request.city
        acco = (getattr(request, "accommodation", "") or "").strip() or "酒店"
        keyword = acco if any(k in acco for k in ("酒店", "宾馆", "民宿", "旅馆", "客栈")) else f"{acco}酒店"
        result: List[Hotel] = []
        seen = set()
        preferred = _preferred_hotel_tiers(acco)
        for kw in (keyword, "酒店", "宾馆"):
            for hotel in _collect_hotel_candidates(amap_rest.place_text(kw, city, limit=10), acco):
                if hotel.name in seen:
                    continue
                seen.add(hotel.name)
                result.append(hotel)
            matched = [h for h in result if not preferred or h.type in preferred]
            if len(matched) >= 3 or len(result) >= 8:
                break
        if preferred:
            matched = [h for h in result if h.type in preferred]
            if matched:
                return matched[:8]
        return result[:8]

    def _sync_night_hotels(self, plan: TripPlan) -> None:
        """补齐缺失或无坐标的当晚酒店，使次日出发地始终等于前一晚入住酒店。"""
        previous: Optional[Hotel] = None
        for day in plan.days:
            if day.hotel and _coord_of(day.hotel):
                previous = copy.deepcopy(day.hotel)
                previous.distance = ""
            elif previous is not None:
                day.hotel = copy.deepcopy(previous)
                day.hotel.distance = ""

    def _assign_night_hotels(self, plan: TripPlan, request: TripRequest) -> None:
        """每晚住宿围绕行程动线：优先靠近次日首站与次日片区，兼顾当日终点。

        倒数第二天（以及此前每一天）都必须入住酒店，次日景点暂时为空时也不能按
        最后一天的规则处理；只有真正最后一天才以当日终点为中心。
        """
        days = plan.days
        if not days:
            return
        hotel_pool: List[Hotel] = []
        seen = set()
        for day in days:
            h = day.hotel
            if h and not _is_placeholder_hotel_name(h.name) and _coord_of(h):
                key = (h.name, round(h.location.longitude, 4), round(h.location.latitude, 4))
                if key not in seen:
                    seen.add(key)
                    pooled = copy.deepcopy(h)
                    pooled.distance = ""
                    hotel_pool.append(pooled)
        city_fallback: Optional[List[Hotel]] = None
        preferred_tiers = _preferred_hotel_tiers((getattr(request, "accommodation", "") or "").strip())
        k = len(days)
        for i, day in enumerate(days):
            attrs = day.attractions or []
            day_center = _center([_coord_of(a) for a in attrs if _coord_of(a)])
            day_end = _coord_of(attrs[-1]) if attrs else day_center
            is_last = i == k - 1
            next_day = days[i + 1] if i + 1 < k else None
            next_attrs = (next_day.attractions or []) if next_day else []
            next_first = _coord_of(next_attrs[0]) if next_attrs else None
            next_center = _center([_coord_of(a) for a in next_attrs if _coord_of(a)])
            next_target = next_first or next_center or (_coord_of(next_day.hotel) if next_day else None)
            search_center = (
                next_target if (not is_last and next_target) else (day_end or day_center or _coord_of(day.hotel))
            )

            candidates: List[Hotel] = list(hotel_pool)
            seen_names = {h.name for h in candidates}
            for extra in self._nearby_hotel_candidates(search_center, request):
                if extra.name not in seen_names:
                    seen_names.add(extra.name)
                    candidates.append(extra)
            if next_first:
                # 先保证次日首站附近有可核实的住宿，再在这些候选中兼顾前一晚动线与档位。
                candidates = [hotel for hotel in candidates
                              if _dist_m(_coord_of(hotel), next_first) <= NEXT_STOP_HOTEL_RADIUS_M]
                if not candidates:
                    if city_fallback is None:
                        city_fallback = self._city_hotel_candidates(request)
                    candidates = [hotel for hotel in city_fallback
                                  if _dist_m(_coord_of(hotel), next_first) <= NEXT_STOP_HOTEL_RADIUS_M]
                if not candidates:
                    day.hotel = None
                    day.description = f"次日首站为{next_attrs[0].name}，附近住宿未安排。"
                    continue
                close = [hotel for hotel in candidates if _dist_m(_coord_of(hotel), next_first) <= 2500]
                candidates = close or candidates
            if not candidates:
                if city_fallback is None:
                    city_fallback = self._city_hotel_candidates(request)
                candidates = [copy.deepcopy(h) for h in city_fallback]
            if not candidates:
                # 最后一层兜底：复用相邻天已核实的酒店，不能让需要住宿的夜晚留空
                for j in (i - 1, i + 1):
                    if 0 <= j < k and days[j].hotel and _coord_of(days[j].hotel):
                        candidates = [copy.deepcopy(days[j].hotel)]
                        break
            if not candidates:
                if not is_last:
                    print(f"[行程生成] 第{i + 1}天未找到可用酒店候选", flush=True)
                continue

            def cost(h: Hotel) -> float:
                hc = _coord_of(h)
                if hc is None:
                    return 1e9
                total = 0.0
                if day_end:
                    total += 0.7 * estimate_travel_minutes(request, day_end, hc)
                if next_target and not is_last:
                    total += 2.2 * estimate_travel_minutes(request, hc, next_target)
                    if next_center and next_center != next_first:
                        total += 0.5 * estimate_travel_minutes(request, hc, next_center)
                # 档位不符合住宿偏好时轻微降权，片区确实没有合适档位时仍可选其它档位
                if preferred_tiers and h.type in HOTEL_TIER_PRICE and h.type not in preferred_tiers:
                    total += 10.0
                return total

            best = min(candidates, key=cost)
            day.hotel = copy.deepcopy(best)
            day.hotel.distance = ""  # 不继承候选池里其它日期的距离说明
            hc = _coord_of(day.hotel)
            names = "、".join(a.name for a in attrs)
            if not is_last:
                next_name = next_attrs[0].name if next_attrs else "次日行程"
                if names:
                    next_hint = f"方便次日前往{next_name}。" if next_attrs else "方便次日继续行程。"
                    day.description = f"按片区游览{names}，晚上入住{day.hotel.name}，{next_hint}"
                if hc and next_target:
                    day.hotel.distance = f"距次日首站（{next_name}）约 {int(_dist_m(hc, next_target))} 米"
                elif hc and day_end:
                    day.hotel.distance = f"距当日终点约 {int(_dist_m(hc, day_end))} 米"
            elif attrs:
                day.description = f"按片区游览{names}，晚上入住{day.hotel.name}。"
                if hc and day_end:
                    day.hotel.distance = f"距当日终点约 {int(_dist_m(hc, day_end))} 米"
            # 新查到的酒店加入候选池，后续各天可复用真实酒店
            key = (day.hotel.name, round(day.hotel.location.longitude, 4), round(day.hotel.location.latitude, 4))
            if key not in seen:
                seen.add(key)
                pooled = copy.deepcopy(day.hotel)
                pooled.distance = ""
                hotel_pool.append(pooled)
