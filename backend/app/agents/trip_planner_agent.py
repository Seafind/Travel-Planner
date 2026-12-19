"""多智能体旅行规划系统"""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Lock
from time import perf_counter
from urllib.parse import urlparse
from typing import Dict, Any, List, Optional, Tuple
from hello_agents import SimpleAgent
from hello_agents.tools import MCPTool
from ..services.llm_service import get_trip_planning_llm
from ..services.planning_progress import PlanningStep, ProgressReporter, ignore_progress
from ..models.schemas import (
    TripRequest,
    TripPlan,
    DayPlan,
    Attraction,
    Meal,
    WeatherInfo,
    Location,
    PlannedDeparture,
    StopReservation,
    RequirementNote,
)
from ..services import amap_rest
from ..services.poi_identity import has_closure_notice, is_destination, is_substop, planning_sight_name, resolve_sight, venue_key, visit_title
from ..services.sight_priority import explicitly_requested, is_automatic_sight
from .weather_agent import WeatherAgent
from .lodging_agent import LodgingAgent, _hotel_from_poi, _is_lodging_poi, _is_placeholder_hotel_name
from ..services.day_allocation import allocate_days, trim_overfull_days
from ..services.planning_geography import _coord_of, _dist_m, estimate_travel_minutes
from ..config import get_settings

# ============ Agent提示词 ============

ATTRACTION_AGENT_PROMPT = """你是景点搜索专家。你的任务是根据城市和用户偏好搜索合适的景点。

**重要提示:**
你必须使用工具来搜索景点!不要自己编造景点信息!

**工具调用格式:**
使用maps_text_search工具时,必须严格按照以下格式:
`[TOOL_CALL:amap_maps_text_search:keywords=景点关键词,city=城市名]`

**示例:**
用户: "搜索北京的历史文化景点"
你的回复: [TOOL_CALL:amap_maps_text_search:keywords=历史文化,city=北京]

用户: "搜索上海的公园"
你的回复: [TOOL_CALL:amap_maps_text_search:keywords=公园,city=上海]

**注意:**
1. 必须使用工具,不要直接回答
2. 格式必须完全正确,包括方括号和冒号
3. 参数用逗号分隔
"""

HOTEL_AGENT_PROMPT = """你是酒店推荐专家。你的任务是根据城市和景点位置推荐合适的酒店。

**重要提示:**
你必须使用工具来搜索酒店!不要自己编造酒店信息!

**工具调用格式:**
使用maps_text_search工具搜索酒店时,必须严格按照以下格式:
`[TOOL_CALL:amap_maps_text_search:keywords=酒店,city=城市名]`

**示例:**
用户: "搜索北京的酒店"
你的回复: [TOOL_CALL:amap_maps_text_search:keywords=酒店,city=北京]

**注意:**
1. 必须使用工具,不要直接回答
2. 格式必须完全正确,包括方括号和冒号
3. 关键词使用"酒店"或"宾馆"
"""

PLANNER_AGENT_PROMPT = """你是行程规划专家。依据景点、住宿和天气证据，按日期安排真实地点。
只输出 JSON 对象，结构示例：
{
  "days": [{
    "attractions": [{
      "name": "地图上的景点全名", "location": {"longitude": 116.4, "latitude": 39.9},
      "visit_duration": 90, "category": "景点类别", "description": "一句话亮点", "ticket_price": 0
    }],
    "hotel": {"name": "地图上的酒店全名"},
    "meals": [{"type": "lunch", "name": "餐饮推荐", "estimated_cost": 60}]
  }],
  "overall_suggestions": "三条简短建议，分别编号换行",
  "budget": {"total_transportation": 50},
  "requirement_notes": [{"requirement": "用户的具体要求", "status": "met", "note": "简短说明"}]
}
日期、交通方式、住宿档位由程序补齐，地址和坐标由地图核对，票价和餐费仅作估算。
每个景点、餐饮和要求说明至多一句。已预约地点按日期保留，无可靠证据的地点或天气不编造。
"""


def _fallback_requirement_notes(text: str) -> List[RequirementNote]:
    parts = [p.strip() for p in re.split(r"[，,。；;、\n]+", text or "") if p.strip()]
    if not parts:
        parts = [(text or "补充要求").strip()]
    return [
        RequirementNote(
            requirement=p,
            status="partial",
            note="已作为规划约束提交，模型未返回逐项核对说明，请在行程与地图中核对。",
        )
        for p in parts
    ]


def _norm_name(name: Any) -> str:
    text = re.sub(r"[\s()（）·•\-—]", "", str(name or ""))
    return text.lower()


def _base_poi_name(name: Any) -> str:
    """去掉括号补充说明与首尾符号，得到场馆核心名称。"""
    text = re.sub(r"[（(][^）)]*[）)]", "", str(name or ""))
    text = re.sub(r"[·•\-—_\s]+$", "", text)
    return text.strip()


RESERVATION_BLOCKED_WORDS = (
    "对应", "载体", "替代", "平替", "预约景点", "在沪", "快闪", "活动点",
    "巡展", "分展", "特展", "临时展", "分会场", "打卡点",
)

# 门店、停车场、售票处等附属设施不是预约场馆本体
RESERVATION_NON_VENUE_WORDS = (
    "停车场", "售票处", "地铁站", "公交站", "旗舰店", "专卖店", "商店", "门店",
    "分店", "便利店", "超市", "酒店", "宾馆", "民宿", "小镇", "服务中心",
    "游客中心", "检票口", "入口", "出口", "餐厅", "餐饮", "办事处",
)


def _strip_city_prefix(norm: str, city: str) -> str:
    """去掉高德场馆名前的城市前缀（如 上海豫园 → 豫园）。"""
    city_norm = _norm_name(city)
    if not city_norm:
        return norm
    for prefix in (f"{city_norm}市", city_norm):
        if norm.startswith(prefix) and len(norm) > len(prefix):
            return norm[len(prefix):]
    return norm


def _same_venue_name(candidate: Any, target: Any, city: str = "") -> bool:
    """判断高德检索名称与模型给出的名称是否为同一场馆（用于坐标校正）。"""
    nc, nt = _norm_name(candidate), _norm_name(target)
    if not nc or not nt:
        return False
    if city:
        nc = _strip_city_prefix(nc, city)
        nt = _strip_city_prefix(nt, city)
    return nc == nt


def _reservation_name_match(candidate: Any, target: Any, city: str = "") -> bool:
    """预约场馆需与用户填写的名称对应且为场馆本身。

    - 名称一致，或去掉括号说明后一致，视为同一场馆；
    - 允许高德场馆名带城市前缀（如“豫园”→“上海豫园”）；
    - 用户填写简称时，允许真实场馆名称以该简称为前缀（如“上海迪士尼”→“上海迪士尼度假区”）；
    - 展览、快闪活动、替代场馆、门店、停车场、售票处等一律不算。
    """
    raw = str(candidate or "")
    if any(k in raw for k in RESERVATION_BLOCKED_WORDS) or re.search(r"非.{0,12}本体", raw):
        return False
    nc, nt = _norm_name(candidate), _norm_name(target)
    if not nc or not nt:
        return False
    base_norm = _norm_name(_base_poi_name(raw))
    compare_norm = nt
    city_norm = _norm_name(city)
    if city_norm:
        base_norm = _strip_city_prefix(base_norm, city)
        nc = _strip_city_prefix(nc, city)
        compare_norm = _strip_city_prefix(nt, city)
    if base_norm == compare_norm or nc == compare_norm:
        if any(k in raw for k in RESERVATION_NON_VENUE_WORDS):
            return False
        return True
    if len(compare_norm) >= 3 and base_norm.startswith(compare_norm):
        if any(k in raw for k in RESERVATION_NON_VENUE_WORDS):
            return False
        return True
    return False


def _request_reservations(request: TripRequest) -> List[Dict[str, Any]]:
    """兼容新旧预约字段：优先使用 reservations 列表，否则回退单预约字段。"""
    items: List[Dict[str, Any]] = []
    for raw in getattr(request, "reservations", None) or []:
        name = (getattr(raw, "name", "") or "").strip()
        if not name:
            continue
        items.append(
            {
                "name": name,
                "date": (getattr(raw, "date", "") or request.start_date or "").strip(),
                "time": (getattr(raw, "time", "") or "").strip(),
                "advance": raw.advance,
            }
        )
    if not items:
        legacy = (getattr(request, "reservation_name", "") or "").strip()
        if legacy:
            items.append(
                {
                    "name": legacy,
                    "date": (getattr(request, "reservation_date", "") or request.start_date or "").strip(),
                    "time": (getattr(request, "reservation_time", "") or "").strip(),
                    "advance": request.reservation_advance,
                }
            )
    return items


def _parse_min(value: Optional[str], default: Optional[int] = None) -> Optional[int]:
    if not value:
        return default
    m = re.match(r"^(\d{1,2}):(\d{2})", str(value).strip())
    if not m:
        return default
    return int(m.group(1)) * 60 + int(m.group(2))


class PlanningError(ValueError):
    """生成结果无法被确认为可用计划。"""


class PlanningStageTimeout(TimeoutError):
    def __init__(self, stage: str):
        self.stage = stage
        super().__init__(f"{stage}响应超时")


@contextmanager
def planning_stage(stage: str):
    started = perf_counter()
    try:
        yield
    except Exception as exc:
        cause = exc
        seen = set()
        while cause is not None and id(cause) not in seen:
            seen.add(id(cause))
            if isinstance(cause, TimeoutError) or type(cause).__name__ in {"APITimeoutError", "ReadTimeout", "ConnectTimeout", "WriteTimeout", "PoolTimeout"}:
                raise PlanningStageTimeout(stage) from exc
            cause = cause.__cause__ or cause.__context__
        raise
    finally:
        print(f"[行程生成] {stage}结束，耗时 {perf_counter() - started:.1f} 秒", flush=True)


class MultiAgentTripPlanner:
    """多智能体旅行规划系统"""

    def __init__(self):
        """初始化多智能体系统"""
        print("🔄 开始初始化多智能体旅行规划系统...")

        try:
            settings = get_settings()
            self.llm = get_trip_planning_llm()

            # 创建共享的MCP工具(只创建一次)
            print("  - 创建共享MCP工具...")
            self.amap_tool = MCPTool(
                name="amap",
                description="高德地图服务",
                server_command=["uvx", "--python", "3.13", "--with", "pydantic==2.10.6", "amap-mcp-server"],
                env={"AMAP_MAPS_API_KEY": settings.amap_api_key},
                auto_expand=True
            )
            self.amap_tool.expandable=True

            # 创建景点搜索Agent
            print("  - 创建景点搜索Agent...")
            self.attraction_agent = SimpleAgent(
                name="景点搜索专家",
                llm=self.llm,
                system_prompt=ATTRACTION_AGENT_PROMPT
            )
            poi_tools = [tool for tool in self.amap_tool.get_expanded_tools() if tool.name == "amap_maps_text_search"]
            if not poi_tools:
                raise RuntimeError("高德 MCP 未提供景点搜索工具")
            for tool in poi_tools:
                self.attraction_agent.add_tool(tool)

            # 创建酒店推荐Agent
            print("  - 创建酒店推荐Agent...")
            self.hotel_agent = SimpleAgent(
                name="酒店推荐专家",
                llm=self.llm,
                system_prompt=HOTEL_AGENT_PROMPT
            )
            for tool in poi_tools:
                self.hotel_agent.add_tool(tool)

            # 创建行程规划Agent(不需要工具)
            print("  - 创建行程规划Agent...")
            self.planner_agent = SimpleAgent(
                name="行程规划专家",
                llm=self.llm,
                system_prompt=PLANNER_AGENT_PROMPT
            )

            print(f"✅ 多智能体系统初始化成功")
            print(f"   景点搜索Agent: {len(self.attraction_agent.list_tools())} 个工具")
            print(f"   酒店推荐Agent: {len(self.hotel_agent.list_tools())} 个工具")

        except Exception as e:
            print(f"❌ 多智能体系统初始化失败: {str(e)}")
            import traceback
            traceback.print_exc()
            raise

    def _run_stage(self, agent: SimpleAgent, prompt: str, *, search: bool = False) -> str:
        options: Dict[str, Any] = {"timeout": self.llm.timeout}
        if urlparse(self.llm.base_url).hostname == "chat.ecnu.edu.cn":
            # 已有提示词约束工具调用和输出结构，无需在每一轮额外消耗思考时间。
            options["extra_body"] = {"thinking": {"type": "disabled"}}
        if search:
            options["max_tool_iterations"] = 1
            options["max_tokens"] = 650
        agent.clear_history()
        try:
            return agent.run(prompt, **options)
        finally:
            agent.clear_history()

    def _search_for_plan(self, agent: SimpleAgent, prompt: str, keyword: str, city: str) -> str:
        try:
            with planning_stage(agent.name):
                result = self._run_stage(agent, prompt + "。仅列出最相关的地点全名、POI ID 及坐标，最多六项。", search=True)
            if result and result.strip():
                return result
        except Exception as exc:
            print(f"[行程生成] {agent.name}调用失败，改用高德关键词查询：{type(exc).__name__}", flush=True)
        pois = amap_rest.place_text(keyword, city, limit=8)
        return json.dumps(pois, ensure_ascii=False) if pois else "高德暂无可用搜索结果。"

    def _load_weather(self, request: TripRequest) -> List[Dict[str, Any]]:
        with planning_stage("Open-Meteo 天气查询"):
            return WeatherAgent().forecast(request.city, request.start_date, request.end_date)

    def plan_trip(self, request: TripRequest, *, report: ProgressReporter = ignore_progress) -> TripPlan:
        """并行获取景点、酒店与天气资料，再由规划 Agent 生成并核对行程。"""
        attraction_query = self._build_attraction_query(request)
        acco = (request.accommodation or "酒店").strip()
        hotel_keyword = acco if any(k in acco for k in ("酒店", "宾馆", "民宿", "旅馆", "客栈")) else f"{acco}酒店"
        hotel_query = f"请搜索{request.city}的{hotel_keyword}"
        report(PlanningStep.PLACES)
        with ThreadPoolExecutor(max_workers=3) as pool:
            attractions = pool.submit(
                self._search_for_plan, self.attraction_agent, attraction_query, "景点", request.city
            )
            hotels = pool.submit(
                self._search_for_plan, self.hotel_agent, hotel_query, request.accommodation, request.city
            )
            forecast = pool.submit(self._load_weather, request)
            attraction_response = attractions.result()
            hotel_response = hotels.result()
            report(PlanningStep.WEATHER)
            weather = forecast.result()
            weather_response = (
                json.dumps(weather, ensure_ascii=False) if weather else "Open-Meteo 暂无所选日期预报。"
            )
            planner_query = self._build_planner_query(request, attraction_response, weather_response, hotel_response)

        report(PlanningStep.ASSEMBLY)
        with planning_stage("模型编排行程"):
            response = self._run_stage(self.planner_agent, planner_query)
        with planning_stage("解析行程"):
            trip_plan = self._parse_response(response, request)
        trip_plan.weather_info = [WeatherInfo(**item) for item in weather]
        with planning_stage("地点核对与排程"):
            return self._finalize_plan(trip_plan, request)

    # ============ 行程后处理：预约、片区聚类、顺序与餐饮 ============

    def _geocode_poi(self, name: str, city: str) -> Optional[Dict[str, Any]]:
        """用高德关键词搜索/地理编码为景点或酒店补全坐标。"""
        name = (name or "").strip()
        if not name:
            return None
        try:
            pois = amap_rest.place_text(name, city, limit=1)
            if pois:
                poi = pois[0]
                return {
                    "name": poi.get("name") or name,
                    "id": poi.get("id") or "",
                    "address": poi.get("address") or "",
                    "longitude": poi["longitude"],
                    "latitude": poi["latitude"],
                }
        except Exception:  # noqa: BLE001
            pass
        try:
            geo = amap_rest.geocode(name, city)
            if geo:
                return {
                    "name": name,
                    "address": geo.get("address") or name,
                    "longitude": geo["longitude"],
                    "latitude": geo["latitude"],
                }
        except Exception:  # noqa: BLE001
            pass
        return None

    def _align_days_to_request(self, plan: TripPlan, request: TripRequest) -> None:
        """把 days 对齐到请求天数与日期序列，避免模型少给一天导致倒数第二天变成最后一天。"""
        from datetime import datetime, timedelta

        try:
            start = datetime.strptime(request.start_date, "%Y-%m-%d")
        except (TypeError, ValueError):
            return
        target = max(1, int(request.travel_days or 1))
        dates = [(start + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(target)]
        days = list(plan.days or [])
        if len(days) > target:
            extra = [a for d in days[target:] for a in (d.attractions or [])]
            days = days[:target]
            if days:
                days[-1].attractions = list(days[-1].attractions or []) + extra
        while len(days) < target:
            days.append(
                DayPlan(
                    date="",
                    day_index=len(days),
                    description="",
                    transportation=request.transportation,
                    accommodation=request.accommodation,
                    attractions=[],
                    meals=[],
                )
            )
        for i, day in enumerate(days):
            day.date = dates[i]
            day.day_index = i
            day.transportation = day.transportation or request.transportation
            day.accommodation = day.accommodation or request.accommodation
            if not day.description:
                day.description = f"第{i + 1}天行程"
        plan.days = days
        plan.start_date = dates[0]
        plan.end_date = dates[-1]

    def _finalize_plan(self, plan: TripPlan, request: TripRequest) -> TripPlan:
        """应用确定性的约束：对齐天数、补全酒店坐标、纳入预约景点、按片区聚类并安排顺序与餐饮。"""
        city = request.city
        plan.city = city
        self._align_days_to_request(plan, request)
        first_place = (request.current_place or "").strip()
        start_poi = self._geocode_poi(first_place, city) if first_place else None
        start_coord = (start_poi["longitude"], start_poi["latitude"]) if start_poi else None
        self._verify_places(plan, request)
        self._bind_reservations(plan, request)

        allocate_days(plan, request)
        if not any(day.attractions for day in plan.days):
            raise PlanningError("未查到可核对的景点，请检查目的地或稍后重试。")

        self._order_days(plan, request, start_coord)
        lodging = LodgingAgent()
        lodging.assign(plan, request)
        self._ensure_meals(plan, city)
        self._set_departures(plan, request, start_poi)
        trim_overfull_days(plan, request)
        # 景点顺序已经确定。若收尾校验移除了首站，住宿仍以最终首站为准。
        lodging.assign(plan, request)
        self._set_departures(plan, request, start_poi)
        lodging.verify_proximity_requirements(plan)
        if plan.budget:
            budget = plan.budget
            budget.total_attractions = sum(item.ticket_price for day in plan.days for item in day.attractions)
            budget.total_hotels = sum(day.hotel.estimated_cost for day in plan.days if day.hotel)
            budget.total_meals = sum(item.estimated_cost for day in plan.days for item in day.meals)
            budget.total = budget.total_attractions + budget.total_hotels + budget.total_meals + budget.total_transportation
        return plan

    def _verify_places(self, plan: TripPlan, request: TripRequest) -> None:
        """用高德同名地点替换模型给出的地址和坐标。"""
        city = request.city
        requirement = request.free_text_input or ""

        def lookup_name(attraction: Attraction) -> str:
            return planning_sight_name(attraction.name, attraction.category or "", attraction.description, city)

        names = list(dict.fromkeys(
            [lookup_name(attr) for day in plan.days for attr in day.attractions]
            + [day.hotel.name for day in plan.days if day.hotel and not _is_placeholder_hotel_name(day.hotel.name)]
        ))
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = dict(zip(names, pool.map(lambda name: amap_rest.place_text(name, city, limit=10), names)))

        omitted = []
        closed = []
        seen = set()
        for day in plan.days:
            day.transportation = request.transportation
            hotel = day.hotel
            if hotel:
                hotel_poi = next((poi for poi in results.get(hotel.name, [])
                                  if _is_lodging_poi(poi) and _same_venue_name(poi["name"], hotel.name, city)), None)
                day.hotel = _hotel_from_poi(hotel_poi, request.accommodation) if hotel_poi else None
            verified = []
            resolved = [
                (attraction, resolve_sight(lookup_name(attraction), city, results.get(lookup_name(attraction), []),
                                           poi_id=attraction.poi_id or ""))
                for attraction in day.attractions
            ]
            neighbors = [poi for _, poi in resolved if poi]
            for attraction, poi in resolved:
                requested = explicitly_requested(attraction.name, requirement, city) or explicitly_requested(
                    lookup_name(attraction), requirement, city
                )
                if has_closure_notice(attraction.name):
                    if requested:
                        closed.append(attraction.name)
                    continue
                if poi is None:
                    poi = resolve_sight(lookup_name(attraction), city, results.get(lookup_name(attraction), []),
                                        poi_id=attraction.poi_id or "", nearby=neighbors)
                if poi is None:
                    if requested:
                        omitted.append(attraction.name)
                    continue
                if not (requested or explicitly_requested(poi["name"], requirement, city)
                        or is_automatic_sight(poi, city)):
                    continue
                identity = venue_key(visit_title(poi["name"], city), city)
                if identity not in seen:
                    seen.add(identity)
                    verified.append(self._ground_attraction(attraction, poi))
            day.attractions = verified
        attractions = [item for day in plan.days for item in day.attractions]
        for day in plan.days:
            day.attractions = [
                child for child in day.attractions
                if not any(
                    is_substop(child.name, child.parent_poi_id, parent.name, parent.poi_id or "", city)
                    for parent in attractions if parent is not child
                )
            ]
        if closed:
            plan.requirement_notes.append(RequirementNote(
                requirement="开放状态", status="partial",
                note=f"以下场馆标注暂不可参观，已从行程中移除：{'、'.join(dict.fromkeys(closed))}。",
            ))
        if omitted:
            plan.requirement_notes.append(RequirementNote(
                requirement=f"指定景点 · {'、'.join(dict.fromkeys(omitted))}",
                status="unmet",
                note=f"未能在{city}唯一定位这些景点，无法安排行程。",
            ))

    def _ground_attraction(self, attraction: Attraction, poi: Dict[str, Any]) -> Attraction:
        return attraction.model_copy(update={
            "name": poi["name"], "address": poi["address"], "poi_id": poi["id"],
            "stop_id": f"poi-{poi['id']}", "reservation": None,
            "parent_poi_id": poi.get("parent_id") or "", "sight_tags": poi.get("keytag") or "",
            "location": Location(longitude=poi["longitude"], latitude=poi["latitude"]),
            "photos": [], "image_url": None,
        })

    def _bind_reservations(self, plan: TripPlan, request: TripRequest) -> None:
        reservations = _request_reservations(request)
        if not reservations:
            return
        plan.requirement_notes = [item for item in plan.requirement_notes if "预约" not in item.requirement]
        days = {day.date: day for day in plan.days}
        for res in reservations:
            name, day_date = res["name"], res["date"]
            matches = {
                poi["id"]: poi for poi in amap_rest.place_text(name, request.city, limit=8)
                if is_destination(poi) and _reservation_name_match(poi["name"], name, request.city)
            }
            exact = {key: poi for key, poi in matches.items() if _same_venue_name(poi["name"], name, request.city)}
            matches = exact or matches
            requirement = f"预约景点 {name} {day_date} {res['time']}"
            if len(matches) != 1:
                plan.requirement_notes.append(RequirementNote(
                    requirement=requirement, status="unmet",
                    note="高德未能唯一定位预约场馆，请核对城市和分馆全名。",
                ))
                continue

            poi = next(iter(matches.values()))
            existing = next((item for day in plan.days for item in day.attractions if item.poi_id == poi["id"]), None)
            if existing and existing.reservation:
                plan.requirement_notes.append(RequirementNote(
                    requirement=requirement, status="unmet", note="该场馆已有一条已绑定的预约。",
                ))
                continue
            for day in plan.days:
                day.attractions = [item for item in day.attractions if item is not existing]
            attraction = existing or Attraction(
                name=poi["name"], address=poi["address"], location=Location(
                    longitude=poi["longitude"], latitude=poi["latitude"]
                ), visit_duration=60, description="按预约时间前往。", category="预约景点",
            )
            attraction = self._ground_attraction(attraction, poi)
            attraction.reservation = StopReservation(
                date=day_date, time=res["time"], advance_minutes=res["advance"]
            )
            days[day_date].attractions.append(attraction)
            plan.requirement_notes.append(RequirementNote(
                requirement=requirement, status="met",
                note="已绑定到预约当日的站点，预计到达时间见当日路线核算。",
            ))

    def _set_departures(
        self, plan: TripPlan, request: TripRequest, start_poi: Optional[Dict[str, Any]]
    ) -> None:
        for idx, day in enumerate(plan.days):
            day.hotel_night_id = f"night-{day.date}" if day.hotel else None
            day.depart_time = (request.depart_time or "09:00") if idx == 0 else "09:00"
            if idx == 0:
                if request.current_place and request.current_place.strip():
                    day.departure = PlannedDeparture(
                        name=request.current_place.strip(),
                        address=start_poi["address"] if start_poi else "",
                        location=Location(longitude=start_poi["longitude"], latitude=start_poi["latitude"])
                        if start_poi else None,
                        status="ready" if start_poi else "pending",
                    )
                elif day.attractions:
                    first = day.attractions[0]
                    day.departure = PlannedDeparture(
                        name=first.name, address=first.address, location=first.location, from_first_stop=True,
                    )
            else:
                previous = plan.days[idx - 1]
                hotel = previous.hotel
                day.departure = PlannedDeparture(
                    name=hotel.name if hotel else "前一晚住宿未安排",
                    address=hotel.address if hotel else "",
                    location=hotel.location if hotel else None,
                    hotel_night_id=previous.hotel_night_id,
                    status="ready" if hotel and hotel.location else "pending",
                )
            if not day.attractions:
                day.description = "当天没有核对通过的景点。"
            elif not day.hotel:
                names = "、".join(attraction.name for attraction in day.attractions)
                day.description = f"游览{names}。" + ("当晚住宿未安排。" if idx < len(plan.days) - 1 else "")

    def _nearest_order(self, attrs: List[Attraction], start: Optional[Tuple[float, float]]) -> List[Attraction]:
        with_coord = [a for a in attrs if _coord_of(a)]
        without = [a for a in attrs if not _coord_of(a)]
        ordered: List[Attraction] = []
        remaining = list(with_coord)
        current = start
        while remaining:
            if current is None:
                nxt = remaining.pop(0)
            else:
                nxt = min(remaining, key=lambda a: _dist_m(current, _coord_of(a)))
                remaining.remove(nxt)
            ordered.append(nxt)
            current = _coord_of(nxt)
        return ordered + without

    def _order_days(self, plan: TripPlan, request: TripRequest, start_coord: Optional[Tuple[float, float]]) -> None:
        start_min_first = _parse_min(getattr(request, "depart_time", ""), 9 * 60) or 9 * 60

        for di, day in enumerate(plan.days):
            attrs = list(day.attractions)
            if not attrs:
                continue
            if di == 0:
                day_start = start_coord or _coord_of(attrs[0])
                start_min = start_min_first
            else:
                prev_hotel = plan.days[di - 1].hotel
                day_start = _coord_of(prev_hotel) if prev_hotel else None
                if day_start is None:
                    day_start = _coord_of(day.hotel) or _coord_of(attrs[0])
                start_min = 9 * 60

            day_reservations: List[Tuple[Optional[int], int, Dict[str, Any]]] = []
            for res_idx, attr in enumerate(attrs):
                if attr.reservation:
                    res = {"time": attr.reservation.time, "advance": attr.reservation.advance_minutes}
                    day_reservations.append((_parse_min(res["time"]), res_idx, res))

            if not day_reservations:
                ordered = self._nearest_order(attrs, day_start)
            elif len(day_reservations) == 1:
                res_time_min, res_idx, res = day_reservations[0]
                res_attr = attrs[res_idx]
                others = [a for j, a in enumerate(attrs) if j != res_idx]
                ordered = self._order_with_reservation(
                    request, res_attr, others, day_start, start_min, res_time_min, int(res["advance"])
                )
            else:
                day_reservations.sort(key=lambda item: (item[0] if item[0] is not None else 24 * 60, item[1]))
                reserved_indexes = {idx for _, idx, _ in day_reservations}
                ordered = self._order_with_reservations(
                    request,
                    [(_parse_min(res["time"]), attrs[idx], int(res["advance"])) for _, idx, res in day_reservations],
                    [a for j, a in enumerate(attrs) if j not in reserved_indexes],
                    day_start,
                    start_min,
                )
            day.attractions = ordered

    def _order_with_reservations(
        self,
        request: TripRequest,
        reserved_items: List[Tuple[Optional[int], Attraction, int]],
        others: List[Attraction],
        start: Optional[Tuple[float, float]],
        start_min: int,
    ) -> List[Attraction]:
        """同一天多个预约时按预约时间排序，剩余景点尽量插在不会错过最迟到达的空档。"""
        items = sorted(reserved_items, key=lambda item: (item[0] if item[0] is not None else 24 * 60, item[1].name))
        remaining = [a for a in others if _coord_of(a)]
        remaining_without = [a for a in others if not _coord_of(a)]
        ordered: List[Attraction] = []
        current = start
        now = start_min
        for res_time_min, res_attr, advance in items:
            res_coord = _coord_of(res_attr)
            if res_coord is None:
                ordered.append(res_attr)
                continue
            latest = (res_time_min - advance) if res_time_min is not None else None
            while remaining:
                nxt = min(remaining, key=lambda a: _dist_m(current, _coord_of(a)))
                to_n = estimate_travel_minutes(request, current, _coord_of(nxt))
                visit_n = int(nxt.visit_duration or 60)
                after_n = estimate_travel_minutes(request, _coord_of(nxt), res_coord)
                if latest is not None and now + to_n + visit_n + after_n <= latest - 15:
                    now += to_n + visit_n
                    ordered.append(nxt)
                    current = _coord_of(nxt)
                    remaining.remove(nxt)
                    continue
                break
            travel_res = estimate_travel_minutes(request, current, res_coord)
            arrival_est = now + travel_res
            service_start = max(arrival_est, res_time_min) if res_time_min is not None else arrival_est
            now = service_start + int(res_attr.visit_duration or 60)
            ordered.append(res_attr)
            current = res_coord
        if remaining:
            ordered.extend(self._nearest_order(remaining, current))
        return ordered + remaining_without

    def _order_with_reservation(
        self,
        request: TripRequest,
        res_attr: Attraction,
        others: List[Attraction],
        start: Optional[Tuple[float, float]],
        start_min: int,
        res_time_min: Optional[int],
        advance: int,
    ) -> List[Attraction]:
        res_coord = _coord_of(res_attr)
        others_with = [a for a in others if _coord_of(a)]
        others_without = [a for a in others if not _coord_of(a)]
        latest = (res_time_min - advance) if res_time_min is not None else None
        ordered: List[Attraction] = []
        remaining = list(others_with)
        current = start
        now = start_min
        placed = res_coord is None
        if placed:
            ordered.append(res_attr)
        while remaining or not placed:
            if not placed:
                travel_res = estimate_travel_minutes(request, current, res_coord)
                should_go_now = True
                if remaining and latest is not None:
                    nxt = min(remaining, key=lambda a: _dist_m(current, _coord_of(a)))
                    to_n = estimate_travel_minutes(request, current, _coord_of(nxt))
                    visit_n = int(nxt.visit_duration or 60)
                    after_n = estimate_travel_minutes(request, _coord_of(nxt), res_coord)
                    if now + to_n + visit_n + after_n <= latest - 15:
                        should_go_now = False
                if should_go_now:
                    arrival_est = now + travel_res
                    service_start = max(arrival_est, res_time_min) if res_time_min is not None else arrival_est
                    now = service_start + int(res_attr.visit_duration or 60)
                    ordered.append(res_attr)
                    current = res_coord
                    placed = True
                    continue
                nxt = min(remaining, key=lambda a: _dist_m(current, _coord_of(a)))
                now += estimate_travel_minutes(request, current, _coord_of(nxt)) + int(nxt.visit_duration or 60)
                ordered.append(nxt)
                current = _coord_of(nxt)
                remaining.remove(nxt)
                continue
            if remaining:
                nxt = min(remaining, key=lambda a: _dist_m(current, _coord_of(a)))
                ordered.append(nxt)
                current = _coord_of(nxt)
                remaining.remove(nxt)
        return ordered + others_without

    def _ensure_meals(self, plan: TripPlan, city: str) -> None:
        defaults = {
            "breakfast": ("早餐", "酒店或附近早餐店，按出发时间就近选择", 30),
            "lunch": ("午餐", "当日游览片区本地餐馆，建议错峰用餐", 60),
            "dinner": ("晚餐", "酒店或当天最后一站附近餐馆", 80),
        }
        for day in plan.days:
            existing = {m.type: m for m in (day.meals or [])}
            meals: List[Meal] = list(day.meals or [])
            for meal_type, (label, desc, cost) in defaults.items():
                if meal_type not in existing:
                    meals.append(
                        Meal(
                            type=meal_type,
                            name=f"{city}{label}推荐",
                            description=desc,
                            estimated_cost=cost,
                        )
                    )
            order = {"breakfast": 0, "lunch": 1, "snack": 2, "dinner": 3}
            meals.sort(key=lambda m: order.get(m.type, 2))
            day.meals = meals

    def _build_attraction_query(self, request: TripRequest) -> str:
        """构建景点搜索查询 - 直接包含工具调用"""
        keywords = []
        if request.preferences:
            # 只取第一个偏好作为关键词
            keywords = request.preferences[0]
        else:
            keywords = "景点"

        # 直接返回工具调用格式
        query = f"请使用amap_maps_text_search工具搜索{request.city}符合{keywords}的知名地标和代表性景点。\n[TOOL_CALL:amap_maps_text_search:keywords={keywords},city={request.city}]"
        extras = []
        reservations = _request_reservations(request)
        if reservations:
            names = "、".join(f"「{res['name']}」" for res in reservations)
            extras.append(f"用户已预约景点{names}，行程中必须包含这些地点")
        if request.free_text_input:
            extras.append(f"用户补充要求：{request.free_text_input}")
        if extras:
            query += "\n" + "；".join(extras)
        return query

    def _build_planner_query(self, request: TripRequest, attractions: str, weather: str, hotels: str = "") -> str:
        """构建行程规划查询"""
        reservations = _request_reservations(request)
        if reservations:
            reservation_lines = "\n".join(
                f"- 预约景点: {res['name']}；预约日期: {res['date']}；预约时间: {res['time'] or '未填写'}；最迟提前到达: {res['advance']} 分钟"
                for res in reservations
            )
        else:
            reservation_lines = "- 已预约景点: 无"
        current_place = getattr(request, "current_place", "") or "未填写（第一天从首个景点开始）"
        depart_time = getattr(request, "depart_time", "") or "09:00"

        query = f"""请根据以下信息生成{request.city}的{request.travel_days}天旅行计划:

**基本信息:**
- 城市: {request.city}
- 日期: {request.start_date} 至 {request.end_date}
- 天数: {request.travel_days}天
- 出行偏好: {request.transportation}
- 住宿: {request.accommodation}
- 偏好: {', '.join(request.preferences) if request.preferences else '无'}
- 首次出发地点（仅第一天）: {current_place}
- 开始日期出发时间: {depart_time}（之后每天从上一晚酒店出发）
{reservation_lines}

**景点信息:**
{attractions}

**天气信息:**
{weather}

**酒店信息:**
{hotels}

**要求:**
1. 按片区安排景点：同一天集中在相近区域，避免跨区折返；必须返回恰好 {request.travel_days} 个 day，日期从 {request.start_date} 起依次递增；第 1 天至倒数第二天每晚都必须给出 hotel，不得把倒数第二天当作最后一天或省略其 hotel，N 天行程至少有 N-1 晚住宿；当晚酒店按动线选择——除最后一天外必须靠近次日首个景点（如次日上午去迪士尼则前一晚住迪士尼附近），同时兼顾当晚终点，最后一天靠近当日终点，仅返回可核对的酒店全名。
2. 根据游玩时长均衡分配每天景点：迪士尼、环球影城等全天乐园单独占一天；普通游览日综合安排同片区有代表性的场馆、街区、公园或地标，通常博物馆和展馆合计最多两站。保留用户点名和预约，按常见游览时长安排多个候选，为交通和用餐留出时间，避免一天只有短时景点而另一天过满；按建议顺序排列，每天包含早餐、午餐、晚餐（具体推荐+说明+人均费用，餐饮描述不用写具体时间）。
3. 如填写了预约景点：每个预约都仅当该场馆确实位于本次行程城市时安排在对应的预约日期，并保证最迟到达时间之前；多个预约按各自时间顺序安排，不能互相冲突；若不在该城市或无法找到真实场馆，禁止用快闪活动、替代馆或虚假景点顶替，在 requirement_notes 中逐项用 status=unmet 简明说明无法满足。
4. 从首次出发地点开始第一天；第二天起从上一晚酒店出发，当天结束后入住当晚酒店。同一天的出发酒店与到达酒店可以不同，次日再从前一晚酒店出发。
5. 沿用景点搜索结果里的正式名称。全天游玩主题乐园时用乐园本体（如上海迪士尼乐园），有 POI ID 时写入 poi_id。景区只安排一个主站，内部楼阁作为景区内的游览内容。结合出行偏好与天气安排顺序。初次选择优先满足用户点名和预约，再选择既符合旅行偏好又能顺路到达的知名地标、代表性场馆与街区。避免用门店或冷门小展馆凑数。同一片区兼顾体验多样性，小众专题馆优先留作备选。
6. 在 requirement_notes 中逐项写用户补充要求，酒店位置与住宿档位分开列项。酒店与次日首站的距离由程序根据最终结果核对。
7. overall_suggestions 必须写成 3-5 条编号建议，每条一行（1. …、2. …、3. …），覆盖天气穿着、预约/闭馆、交通、餐饮或补充要求；不要只写一段笼统建议。
8. 按系统消息的精简 JSON 结构返回。日期和交通方式等字段由程序添加，补充要求逐项给出简短结论。
"""
        if request.free_text_input:
            query += f"""
**用户补充要求（必须逐项响应并在 requirement_notes 中说明）:**
{request.free_text_input}
"""
        return query

    def _parse_response(self, response: str, request: TripRequest) -> TripPlan:
        """
        解析Agent响应
        
        Args:
            response: Agent响应文本
            request: 原始请求
            
        Returns:
            旅行计划
        """
        try:
            # 尝试从响应中提取JSON
            # 查找JSON代码块
            if "```json" in response:
                json_start = response.find("```json") + 7
                json_end = response.find("```", json_start)
                json_str = response[json_start:json_end].strip()
            elif "```" in response:
                json_start = response.find("```") + 3
                json_end = response.find("```", json_start)
                json_str = response[json_start:json_end].strip()
            elif "{" in response and "}" in response:
                # 直接查找JSON对象
                json_start = response.find("{")
                json_end = response.rfind("}") + 1
                json_str = response[json_start:json_end]
            else:
                raise ValueError("响应中未找到JSON数据")
            
            # 解析JSON
            data = json.loads(json_str)
            if not isinstance(data, dict) or not isinstance(data.get("days"), list):
                raise ValueError("行程须包含日期列表")
            data.pop("weather_info", None)
            data.update(city=request.city, start_date=request.start_date, end_date=request.end_date)
            for index, day in enumerate(data["days"]):
                if not isinstance(day, dict):
                    raise ValueError("每日行程须为对象")
                day.update(day_index=index, transportation=request.transportation, accommodation=request.accommodation)
                day.setdefault("date", "")
                day.setdefault("description", "")
                for attraction in day.get("attractions", []):
                    if isinstance(attraction, dict):
                        attraction.setdefault("address", "")

            # 转换为TripPlan对象
            trip_plan = TripPlan(**data)
            if request.free_text_input and not trip_plan.requirement_notes:
                trip_plan.requirement_notes = _fallback_requirement_notes(request.free_text_input)
            return trip_plan
            
        except (ValueError, TypeError) as exc:
            raise PlanningError("规划模型没有返回可用的行程，请稍后重试。") from exc


# 全局多智能体系统实例
_multi_agent_planner = None
_planner_init_lock = Lock()


def get_trip_planner_agent() -> MultiAgentTripPlanner:
    """获取多智能体旅行规划系统实例(单例模式)"""
    global _multi_agent_planner

    with _planner_init_lock:
        if _multi_agent_planner is None:
            _multi_agent_planner = MultiAgentTripPlanner()
        return _multi_agent_planner

