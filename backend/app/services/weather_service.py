"""Open-Meteo 逐小时天气。

直接调用非商业免费端点，取 precipitation_probability 与 weather_code。
接口时间戳 14:00 对应 13:00–14:00，构造时段时向前平移一小时。
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

import requests

from . import amap_rest

WEATHER_TIMEZONE = ZoneInfo("Asia/Shanghai")
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

# 上海的 WGS84 参考点
SHANGHAI_REFERENCE = {"latitude": 31.2304, "longitude": 121.4737}

WEATHER_CODE_TEXT = {
    0: "晴",
    1: "晴间多云",
    2: "多云",
    3: "阴",
    45: "雾",
    48: "雾凇",
    51: "毛毛雨",
    53: "毛毛雨",
    55: "毛毛雨",
    56: "冻毛毛雨",
    57: "冻毛毛雨",
    61: "小雨",
    63: "中雨",
    65: "大雨",
    66: "冻雨",
    67: "冻雨",
    71: "小雪",
    73: "中雪",
    75: "大雪",
    77: "霰",
    80: "阵雨",
    81: "阵雨",
    82: "强阵雨",
    85: "阵雪",
    86: "强阵雪",
    95: "雷阵雨",
    96: "雷阵雨伴冰雹",
    99: "强雷阵雨伴冰雹",
}

_weather_cache: Dict[str, Any] = {}


def describe_weather_code(code: Optional[int]) -> str:
    if code is None:
        return "—"
    return WEATHER_CODE_TEXT.get(int(code), "—")


def _cache_get(key: str, ttl: int = 600) -> Optional[Dict[str, Any]]:
    item = _weather_cache.get(key)
    if not item:
        return None
    if time.time() - item["stored_at"] > ttl:
        _weather_cache.pop(key, None)
        return None
    return item["value"]


def _cache_set(key: str, value: Dict[str, Any]) -> None:
    if len(_weather_cache) > 32:
        _weather_cache.clear()
    _weather_cache[key] = {"stored_at": time.time(), "value": value}


def fetch_hourly(
    latitude: float,
    longitude: float,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    *,
    refresh: bool = False,
) -> Dict[str, Any]:
    """返回逐小时预报时段列表。每项包含所属日期、起止时刻、降雨概率与天气码。"""
    now = datetime.now(WEATHER_TIMEZONE)
    today = now.date()
    query_start = start_date or today.isoformat()
    query_end = end_date or (today + timedelta(days=6)).isoformat()
    cache_key = f"{latitude:.4f},{longitude:.4f},{query_start},{query_end}"
    cached = None if refresh else _cache_get(cache_key)
    if cached:
        return cached

    updated_at = now.strftime("%H:%M")

    try:
        start_dt = datetime.strptime(query_start, "%Y-%m-%d").date()
        end_dt = datetime.strptime(query_end, "%Y-%m-%d").date()
    except ValueError:
        return {
            "status": "error",
            "message": "日期格式应为 YYYY-MM-DD",
            "updated_at": updated_at,
            "hours": [],
        }

    forecast_limit = today + timedelta(days=15)
    if start_dt > forecast_limit or end_dt < today or start_dt > end_dt:
        return {
            "status": "out_of_range",
            "message": "所选日期不在 Open-Meteo 预报窗口内，暂无逐小时天气",
            "updated_at": updated_at,
            "timezone": "Asia/Shanghai",
            "hours": [],
        }

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": "precipitation_probability,weather_code,temperature_2m",
        "timezone": "Asia/Shanghai",
        "start_date": max(start_dt, today).isoformat(),
        # 降水概率属于前一小时，用次日 00:00 补齐最后一天的 23:00–24:00。
        "end_date": min(end_dt + timedelta(days=1), forecast_limit).isoformat(),
    }
    try:
        response = requests.get(OPEN_METEO_URL, params=params, timeout=10)
        if response.status_code != 200:
            return {
                "status": "unavailable",
                "message": f"Open-Meteo 返回 HTTP {response.status_code}",
                "updated_at": updated_at,
                "hours": [],
            }
        payload = response.json()
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "unavailable",
            "message": f"Open-Meteo 请求失败：{exc}",
            "updated_at": updated_at,
            "hours": [],
        }

    hourly = payload.get("hourly") or {}
    times = hourly.get("time") or []
    probs = hourly.get("precipitation_probability") or []
    codes = hourly.get("weather_code") or []
    temps = hourly.get("temperature_2m") or []

    slots: List[Dict[str, Any]] = []
    for idx, stamp in enumerate(times):
        try:
            end_dt_i = datetime.strptime(stamp, "%Y-%m-%dT%H:%M")
        except ValueError:
            continue
        start_dt_i = end_dt_i - timedelta(hours=1)
        slot_date = start_dt_i.date().isoformat()
        if slot_date < max(start_dt, today).isoformat() or slot_date > query_end:
            continue
        prob = probs[idx] if idx < len(probs) else None
        code = codes[idx] if idx < len(codes) else None
        temp = temps[idx - 1] if 0 < idx <= len(temps) else None
        try:
            prob_value = int(round(float(prob))) if prob is not None else None
        except (TypeError, ValueError):
            prob_value = None
        try:
            code_value = int(code) if code is not None else None
        except (TypeError, ValueError):
            code_value = None
        try:
            temp_value = round(float(temp), 1) if temp is not None else None
        except (TypeError, ValueError):
            temp_value = None

        end_minutes = end_dt_i.hour * 60 + end_dt_i.minute
        if end_minutes == 0:
            end_minutes = 24 * 60
        start_minutes = start_dt_i.hour * 60 + start_dt_i.minute
        slots.append(
            {
                "date": slot_date,
                "start_time": start_dt_i.strftime("%H:%M"),
                "end_time": "24:00" if end_dt_i.hour == 0 else end_dt_i.strftime("%H:%M"),
                "start_minute": start_minutes,
                "end_minute": end_minutes,
                "probability": prob_value,
                "weather_code": code_value,
                "weather_text": describe_weather_code(code_value),
                "temperature": temp_value,
            }
        )

    result = {
        "status": "ok" if slots else "out_of_range",
        "message": "" if slots else "所选日期暂无逐小时数据",
        "timezone": payload.get("timezone") or "Asia/Shanghai",
        "reference": {"latitude": latitude, "longitude": longitude},
        "updated_at": updated_at,
        "hours": slots,
    }
    if slots:
        _cache_set(cache_key, result)
    return result


def daily_summary(hours: List[Dict[str, Any]], dates: List[str]) -> List[Dict[str, Any]]:
    """按日汇总已有预报，缺测值保持为空。"""
    result: List[Dict[str, Any]] = []
    for day in dates:
        slots = [hour for hour in hours if hour["date"] == day]
        if not slots or all(
            hour["weather_code"] is None and hour["temperature"] is None and hour["probability"] is None
            for hour in slots
        ):
            continue
        daylight = [hour for hour in slots if 6 * 60 <= hour["start_minute"] < 18 * 60]
        nighttime = [hour for hour in slots if hour not in daylight]
        day_codes = [hour["weather_code"] for hour in daylight if hour["weather_code"] is not None]
        night_codes = [hour["weather_code"] for hour in nighttime if hour["weather_code"] is not None]
        temps = [hour["temperature"] for hour in slots if hour["temperature"] is not None]
        rain = [hour["probability"] for hour in slots if hour["probability"] is not None]
        result.append({
            "date": day,
            "day_weather": describe_weather_code(max(day_codes, default=None)),
            "night_weather": describe_weather_code(max(night_codes, default=None)),
            "day_temp": round(max(temps)) if temps else None,
            "night_temp": round(min(temps)) if temps else None,
            "max_precipitation_probability": max(rain, default=None),
            "source": "Open-Meteo",
        })
    return result


def fetch_city_daily(city: str, start_date: str, end_date: str) -> List[Dict[str, Any]]:
    """用城市参考坐标获取行程日期范围内可用的 Open-Meteo 天气。"""
    start = datetime.strptime(start_date, "%Y-%m-%d").date()
    end = datetime.strptime(end_date, "%Y-%m-%d").date()
    today = datetime.now(WEATHER_TIMEZONE).date()
    first = max(start, today)
    last = min(end, today + timedelta(days=15))
    if first > last:
        return []
    if city.strip() in {"上海", "上海市"}:
        reference = SHANGHAI_REFERENCE
    else:
        reference = amap_rest.geocode(city)
    if not reference:
        return []
    hourly = fetch_hourly(reference["latitude"], reference["longitude"], first.isoformat(), last.isoformat())
    dates = [(first + timedelta(days=index)).isoformat() for index in range((last - first).days + 1)]
    return daily_summary(hourly["hours"], dates)
