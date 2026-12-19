"""每日行程核算与调整的请求模型。"""

from datetime import date
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, model_validator

from .schemas import CalendarDate, ClockTime, Latitude, Longitude, StopReservation

class StartLocationInput(BaseModel):
    name: str = "计划出发地"
    address: str = ""
    longitude: Optional[Longitude] = None
    latitude: Optional[Latitude] = None
    category: str = ""


class StopInput(BaseModel):
    id: str
    name: str
    address: str = ""
    longitude: Longitude
    latitude: Latitude
    visit_duration: int = Field(default=60, ge=0, le=1440)
    category: str = ""
    description: str = ""
    indoor: Optional[bool] = None
    reservation: Optional[StopReservation] = None
    replaced_from: Optional[str] = None
    kind: Literal["attraction", "hotel"] = "attraction"
    poi_id: str = ""
    parent_poi_id: str = ""
    earliest_visit: Optional[ClockTime] = None


class MealInput(BaseModel):
    type: str
    name: str = ""
    duration_minutes: Optional[int] = Field(default=None, ge=1, le=180)


class AnalyzeRequest(BaseModel):
    city: str = Field(min_length=1)
    date: CalendarDate
    day_number: Optional[int] = Field(default=None, ge=1, le=30)
    start_time: ClockTime = "09:00"
    start_location: StartLocationInput
    transport: str = "walkbus"
    stops: List[StopInput] = Field(default_factory=list)
    meals: List[MealInput] = Field(default_factory=list)
    start_from_first_stop: bool = False
    target_stop_id: Optional[str] = None
    threshold: int = Field(default=40, ge=0, le=100)
    alternative_keywords: str = ""
    alternative_poi_ids: List[str] = Field(default_factory=list, max_length=4)
    alternative_types: str = ""
    radius: int = Field(default=800, ge=100, le=5000)
    max_candidates: int = Field(default=3, ge=1, le=5)
    include_alternatives: bool = True
    indoor_alternatives: bool = False


    @model_validator(mode="after")
    def validate_itinerary(self):
        date.fromisoformat(self.date)
        ids = set()
        for stop in self.stops:
            if not stop.id.strip() or stop.id in ids or stop.id == "start":
                raise ValueError("行程站点 ID 必须唯一")
            ids.add(stop.id)
            if stop.reservation and (stop.kind != "attraction" or stop.reservation.date not in (None, self.date)):
                raise ValueError("预约必须绑定到当日的景点")
        if self.target_stop_id and self.target_stop_id not in ids:
            raise ValueError("选择的调整站点已不在当天行程中")
        if (self.start_location.longitude is None) != (self.start_location.latitude is None):
            raise ValueError("出发地需要同时提供经度和纬度")
        return self


class RevisionRequest(BaseModel):
    instruction: str = Field(min_length=2, max_length=300)
    itinerary: AnalyzeRequest
