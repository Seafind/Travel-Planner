"""数据模型定义"""

from typing import Annotated, List, Optional
from pydantic import BaseModel, Field, TypeAdapter, field_validator, model_validator
from datetime import date


ClockTime = Annotated[str, Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")]
CalendarDate = Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]
Longitude = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
Latitude = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]


class StopReservation(BaseModel):
    time: ClockTime
    advance_minutes: int = Field(default=10, ge=0, le=1440)
    date: Optional[CalendarDate] = None


# ============ 请求模型 ============

class ReservationInput(BaseModel):
    """预约景点条目"""
    name: str = Field(default="", description="预约景点名称")
    date: str = Field(default="", description="预约日期 YYYY-MM-DD")
    time: str = Field(default="", description="预约时间 HH:MM")
    advance: int = Field(default=10, ge=0, le=1440, description="最迟提前到达分钟数")


class TripRequest(BaseModel):
    """旅行规划请求"""
    city: str = Field(..., min_length=1, description="目的地城市", example="北京")
    start_date: CalendarDate = Field(..., description="开始日期 YYYY-MM-DD", example="2025-06-01")
    end_date: CalendarDate = Field(..., description="结束日期 YYYY-MM-DD", example="2025-06-03")
    travel_days: int = Field(..., description="旅行天数", ge=1, le=30, example=3)
    transportation: str = Field(..., description="交通方式", example="公共交通")
    accommodation: str = Field(..., description="住宿偏好", example="经济型酒店")
    preferences: List[str] = Field(default=[], description="旅行偏好标签", example=["历史文化", "美食"])
    free_text_input: Optional[str] = Field(default="", description="额外要求", example="希望多安排一些博物馆")
    current_place: Optional[str] = Field(default="", description="首次出发地点")
    depart_time: Optional[str] = Field(default="", description="开始日期出发时间 HH:MM")
    reservations: List[ReservationInput] = Field(default_factory=list, description="多个预约景点")
    reservation_name: Optional[str] = Field(default="", description="预约景点名称(兼容单预约)")
    reservation_date: Optional[str] = Field(default="", description="预约日期 YYYY-MM-DD")
    reservation_time: Optional[str] = Field(default="", description="预约时间 HH:MM")
    reservation_advance: int = Field(default=10, ge=0, le=1440, description="最迟提前到达分钟数")
    
    @model_validator(mode="after")
    def validate_calendar(self):
        self.city = self.city.strip()
        if not self.city:
            raise ValueError("目的地不能为空")
        start, end = date.fromisoformat(self.start_date), date.fromisoformat(self.end_date)
        if (end - start).days + 1 != self.travel_days:
            raise ValueError("旅行天数须与起止日期一致")
        if self.depart_time:
            TypeAdapter(ClockTime).validate_python(self.depart_time)
        rows = self.reservations
        if not rows and self.reservation_name:
            rows = [ReservationInput(name=self.reservation_name, date=self.reservation_date or "",
                                     time=self.reservation_time or "", advance=self.reservation_advance)]
        seen = set()
        for row in rows:
            name = "".join(row.name.split()).casefold()
            if not name or name in seen:
                raise ValueError("预约景点名称不能为空或重复")
            seen.add(name)
            booking_date = date.fromisoformat(row.date or self.start_date)
            if not start <= booking_date <= end:
                raise ValueError("预约日期须在行程日期范围内")
            StopReservation(time=row.time, advance_minutes=row.advance)
        return self

    class Config:
        json_schema_extra = {
            "example": {
                "city": "北京",
                "start_date": "2025-06-01",
                "end_date": "2025-06-03",
                "travel_days": 3,
                "transportation": "公共交通",
                "accommodation": "经济型酒店",
                "preferences": ["历史文化", "美食"],
                "free_text_input": "希望多安排一些博物馆"
            }
        }


class POISearchRequest(BaseModel):
    """POI搜索请求"""
    keywords: str = Field(..., description="搜索关键词", example="故宫")
    city: str = Field(..., description="城市", example="北京")
    citylimit: bool = Field(default=True, description="是否限制在城市范围内")


class RouteRequest(BaseModel):
    """路线规划请求"""
    origin_address: str = Field(..., description="起点地址", example="北京市朝阳区阜通东大街6号")
    destination_address: str = Field(..., description="终点地址", example="北京市海淀区上地十街10号")
    origin_city: Optional[str] = Field(default=None, description="起点城市")
    destination_city: Optional[str] = Field(default=None, description="终点城市")
    route_type: str = Field(default="walking", description="路线类型: walking/driving/transit")


# ============ 响应模型 ============

class Location(BaseModel):
    """地理位置"""
    longitude: Longitude = Field(..., description="经度")
    latitude: Latitude = Field(..., description="纬度")


class Attraction(BaseModel):
    """景点信息"""
    name: str = Field(..., description="景点名称")
    address: str = Field(..., description="地址")
    location: Location = Field(..., description="经纬度坐标")
    visit_duration: int = Field(..., description="建议游览时间(分钟)")
    description: str = Field(..., description="景点描述")
    category: Optional[str] = Field(default="景点", description="景点类别")
    rating: Optional[float] = Field(default=None, description="评分")
    photos: Optional[List[str]] = Field(default_factory=list, description="景点图片URL列表")
    parent_poi_id: str = ""
    poi_id: Optional[str] = Field(default="", description="POI ID")
    sight_tags: str = Field(default="", description="地图分类标签")
    image_url: Optional[str] = Field(default=None, description="图片URL")
    ticket_price: int = Field(default=0, description="门票价格(元)")
    stop_id: str = ""
    reservation: Optional[StopReservation] = None


class Meal(BaseModel):
    """餐饮信息"""
    type: str = Field(..., description="餐饮类型: breakfast/lunch/dinner/snack")
    name: str = Field(..., description="餐饮名称")
    address: Optional[str] = Field(default=None, description="地址")
    location: Optional[Location] = Field(default=None, description="经纬度坐标")
    description: Optional[str] = Field(default=None, description="描述")
    estimated_cost: int = Field(default=0, description="预估费用(元)")


class Hotel(BaseModel):
    """酒店信息"""
    name: str = Field(..., description="酒店名称")
    poi_id: str = ""
    address: str = Field(default="", description="酒店地址")
    location: Optional[Location] = Field(default=None, description="酒店位置")
    price_range: str = Field(default="", description="价格范围")
    rating: str = Field(default="", description="评分")
    distance: str = Field(default="", description="距离景点距离")
    type: str = Field(default="", description="酒店类型")
    estimated_cost: int = Field(default=0, description="预估费用(元/晚)")


class PlannedDeparture(BaseModel):
    name: str
    address: str = ""
    location: Optional[Location] = None
    hotel_night_id: Optional[str] = None
    from_first_stop: bool = False
    status: str = "ready"


class DayPlan(BaseModel):
    """单日行程"""
    date: str = Field(..., description="日期 YYYY-MM-DD")
    day_index: int = Field(..., description="第几天(从0开始)")
    description: str = Field(..., description="当日行程描述")
    transportation: str = Field(..., description="交通方式")
    accommodation: str = Field(..., description="住宿")
    hotel: Optional[Hotel] = Field(default=None, description="推荐酒店")
    hotel_night_id: Optional[str] = None
    departure: Optional[PlannedDeparture] = None
    depart_time: ClockTime = "09:00"
    attractions: List[Attraction] = Field(default=[], description="景点列表")
    alternative_poi_ids: List[str] = Field(default_factory=list, description="日程备选景点")
    meals: List[Meal] = Field(default=[], description="餐饮列表")


class WeatherInfo(BaseModel):
    """天气信息"""
    date: str = Field(..., description="日期 YYYY-MM-DD")
    day_weather: str = Field(default="", description="白天天气")
    night_weather: str = Field(default="", description="夜间天气")
    day_temp: Optional[int] = Field(default=None, description="白天温度")
    night_temp: Optional[int] = Field(default=None, description="夜间温度")
    wind_direction: str = Field(default="", description="风向")
    wind_power: str = Field(default="", description="风力")

    source: str = ""
    max_precipitation_probability: Optional[int] = None

    @field_validator('day_temp', 'night_temp', mode='before')
    @classmethod
    def parse_temperature(cls, v):
        """解析温度,移除°C等单位"""
        if isinstance(v, str):
            # 移除°C, ℃等单位符号
            v = v.replace('°C', '').replace('℃', '').replace('°', '').strip()
            try:
                return int(v)
            except ValueError:
                return None
        return v


class Budget(BaseModel):
    """预算信息"""
    total_attractions: int = Field(default=0, description="景点门票总费用")
    total_hotels: int = Field(default=0, description="酒店总费用")
    total_meals: int = Field(default=0, description="餐饮总费用")
    total_transportation: int = Field(default=0, description="交通总费用")
    total: int = Field(default=0, description="总费用")


class RequirementNote(BaseModel):
    """补充要求满足情况"""
    requirement: str = Field(default="", description="要求原文或摘要")
    status: str = Field(default="partial", description="met / partial / unmet")
    note: str = Field(default="", description="满足方式或未满足原因")


class TripPlan(BaseModel):
    """旅行计划"""
    city: str = Field(..., description="目的地城市")
    start_date: str = Field(..., description="开始日期")
    end_date: str = Field(..., description="结束日期")
    days: List[DayPlan] = Field(..., description="每日行程")
    weather_info: List[WeatherInfo] = Field(default=[], description="天气信息")
    overall_suggestions: str = Field(..., description="总体建议")
    budget: Optional[Budget] = Field(default=None, description="预算信息")
    requirement_notes: List[RequirementNote] = Field(default=[], description="补充要求满足情况")
    itinerary_version: int = 1


class TripPlanResponse(BaseModel):
    """旅行计划响应"""
    success: bool = Field(..., description="是否成功")
    message: str = Field(default="", description="消息")
    data: Optional[TripPlan] = Field(default=None, description="旅行计划数据")


class POIInfo(BaseModel):
    """POI信息"""
    id: str = Field(..., description="POI ID")
    name: str = Field(..., description="名称")
    type: str = Field(..., description="类型")
    address: str = Field(..., description="地址")
    location: Location = Field(..., description="经纬度坐标")
    tel: Optional[str] = Field(default=None, description="电话")


class POISearchResponse(BaseModel):
    """POI搜索响应"""
    success: bool = Field(..., description="是否成功")
    message: str = Field(default="", description="消息")
    data: List[POIInfo] = Field(default=[], description="POI列表")


class RouteInfo(BaseModel):
    """路线信息"""
    distance: float = Field(..., description="距离(米)")
    duration: int = Field(..., description="时间(秒)")
    route_type: str = Field(..., description="路线类型")
    description: str = Field(..., description="路线描述")
    mode: Optional[str] = Field(default=None, description="实际模式 walk/transit")
    distance_meters: Optional[int] = Field(default=None, description="距离(米)")
    duration_seconds: Optional[int] = Field(default=None, description="耗时(秒)")
    walking_distance_meters: Optional[int] = Field(default=None, description="步行距离(米)")
    transfers: Optional[int] = Field(default=None, description="换乘次数")
    status: Optional[str] = Field(default=None, description="verified/pending")
    query_time: Optional[str] = Field(default=None, description="查询时间")
    geometry: Optional[List[List[List[float]]]] = Field(default=None, description="分段几何坐标")
    steps: Optional[List[dict]] = Field(default=None, description="分段说明")
    amap_uri: Optional[str] = Field(default=None, description="高德网页路线链接")


class RouteResponse(BaseModel):
    """路线规划响应"""
    success: bool = Field(..., description="是否成功")
    message: str = Field(default="", description="消息")
    data: Optional[RouteInfo] = Field(default=None, description="路线信息")


class WeatherResponse(BaseModel):
    """天气查询响应"""
    success: bool = Field(..., description="是否成功")
    message: str = Field(default="", description="消息")
    data: List[WeatherInfo] = Field(default=[], description="天气信息")


# ============ 错误响应 ============

class ErrorResponse(BaseModel):
    """错误响应"""
    success: bool = Field(default=False, description="是否成功")
    message: str = Field(..., description="错误消息")
    error_code: Optional[str] = Field(default=None, description="错误代码")

