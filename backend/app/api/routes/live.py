"""新增实时能力路由：行程核算、逐小时天气、周边搜索与路线 URI。"""

from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from ...models.itinerary import AnalyzeRequest, RevisionRequest

from ...services import amap_rest
from ...services.trip_analysis import analyze_trip
from ...agents.revision_agent import RevisionProviderError
from ...services.trip_revision import preview_revision
from ...services.weather_service import fetch_hourly

router = APIRouter(prefix="/live", tags=["实时行程"])


@router.post("/trip/revise", summary="根据自然语言生成当日调整预览")
def revise(request: RevisionRequest):
    try:
        instruction = request.instruction.strip()
        return preview_revision(request.itinerary, instruction)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RevisionProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/trip/analyze", summary="核算当日行程与周边备选")
def analyze(request: AnalyzeRequest, refresh: bool = False):
    """按当前出发时间核算路线、预约余量与降雨影响，并给出周边室内备选。"""
    return analyze_trip(request, refresh=refresh)


@router.get("/weather/hourly", summary="逐小时天气")
def hourly_weather(
    lat: float = Query(31.2304, ge=-90, le=90, description="参考点纬度"),
    lng: float = Query(121.4737, ge=-180, le=180, description="参考点经度"),
    start_date: Optional[str] = Query(None, description="开始日期 YYYY-MM-DD"),
    end_date: Optional[str] = Query(None, description="结束日期 YYYY-MM-DD"),
):
    return fetch_hourly(lat, lng, start_date, end_date)


@router.get("/poi/nearby", summary="周边搜索")
def nearby(
    location: str = Query(..., description="中心点经度,纬度"),
    radius: int = Query(800, ge=100, le=5000, description="搜索半径（米）"),
    keywords: str = Query("", description="关键词"),
    types: str = Query("", description="POI 类型码"),
    limit: int = Query(3, ge=1, le=25, description="返回数量"),
):
    try:
        lng_s, lat_s = location.split(",", 1)
        center = (float(lng_s), float(lat_s))
        if not (-180 <= center[0] <= 180 and -90 <= center[1] <= 90):
            raise ValueError("坐标超出范围")
    except (ValueError, AttributeError):
        return {"success": False, "message": "location 应为 经度,纬度", "data": []}
    try:
        pois = amap_rest.around_search(center, radius=radius, keywords=keywords, types=types, limit=limit, strict=True)
    except amap_rest.PlaceSearchError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"success": True, "message": "", "data": pois}


@router.get("/route/uri", summary="高德网页路线 URI")
async def route_uri(
    from_name: str,
    to_name: str,
    from_lng: float = Query(ge=-180, le=180),
    from_lat: float = Query(ge=-90, le=90),
    to_lng: float = Query(ge=-180, le=180),
    to_lat: float = Query(ge=-90, le=90),
    mode: Literal["walk", "bus"] = "walk",
):
    return {
        "success": True,
        "uri": amap_rest.build_route_uri(
            from_name,
            (from_lng, from_lat),
            to_name,
            (to_lng, to_lat),
            mode,
        ),
    }
