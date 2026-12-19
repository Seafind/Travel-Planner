"""天气智能体获取预报，按活动时段判断降雨影响。"""

from typing import Any

from ..services.weather_service import SHANGHAI_REFERENCE, fetch_city_daily, fetch_hourly


class WeatherAgent:
    def forecast(self, city: str, start_date: str, end_date: str) -> list[dict]:
        return fetch_city_daily(city, start_date, end_date)

    def hourly(self, city: str, day: str, longitude: float, latitude: float, *, refresh: bool = False):
        if city.strip() in {"上海", "上海市"}:
            longitude = SHANGHAI_REFERENCE["longitude"]
            latitude = SHANGHAI_REFERENCE["latitude"]
            label = "上海参考点"
        else:
            label = "计划出发地参考坐标"
        forecast = fetch_hourly(latitude, longitude, day, day, refresh=refresh)
        return {
            **forecast, "reference_label": label,
            "reference": forecast.get("reference") or {"latitude": latitude, "longitude": longitude},
        }


def assess_rain(hours: list[dict[str, Any]], arrive_seconds: int, depart_seconds: int, threshold: int) -> dict[str, Any]:
    if not hours:
        return {"hit": False, "probability": None, "window": None, "missing": True, "overlap": False}
    overlapping = [h for h in hours if arrive_seconds < (h["end_minute"] * 60) and depart_seconds > (h["start_minute"] * 60)]
    if not overlapping:
        return {"hit": False, "probability": None, "window": None, "missing": depart_seconds > arrive_seconds, "overlap": False}
    known = [h for h in overlapping if h["probability"] is not None]
    covered = sum(min(depart_seconds, (h["end_minute"] * 60)) - max(arrive_seconds, (h["start_minute"] * 60)) for h in known)
    missing = covered < depart_seconds - arrive_seconds
    if not known:
        return {"hit": False, "probability": None, "window": None, "missing": True, "overlap": True}
    hits = [h for h in known if h["probability"] >= threshold]
    max_prob = max(h["probability"] for h in known)
    if hits:
        window = f"{hits[0]['start_time']}–{hits[-1]['end_time']}"
        return {"hit": True, "probability": max_prob, "window": window, "missing": missing, "overlap": True}
    return {"hit": False, "probability": max_prob, "window": None, "missing": missing, "overlap": True}


