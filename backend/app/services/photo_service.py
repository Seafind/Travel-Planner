"""景点实景照片服务（在线调用维基媒体 API，不落盘保存图片）。

景点按「名称 → 中文维基条目」精确映射，实时调用：
1. 中文维基百科 pageimages API 取条目首图文件名；
2. Wikimedia Commons imageinfo API 取缩略图 URL、作者与许可；
3. 少数中文条目缺首图的景点，直接按已核对的 Commons 文件名调用 imageinfo。
缺少确切场馆匹配时保留页面占位。
"""

from __future__ import annotations

import html
import re
import threading
import time
from typing import Any, Dict, Optional
from urllib.parse import quote

import requests

ZH_WIKI_API = "https://zh.wikipedia.org/w/api.php"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "Travel-Planner/1.0 (open-source travel planning assistant)"
MIN_INTERVAL = 1.0

# 名称 / 别名 -> 中文维基条目名（用于实时调用 pageimages）
SHANGHAI_TITLES: Dict[str, str] = {
    "豫园": "豫园",
    "上海豫园": "豫园",
    "城隍庙": "上海城隍庙",
    "上海城隍庙": "上海城隍庙",
    "外滩": "外滩",
    "外滩万国建筑博览群": "外滩",
    "东方明珠": "东方明珠广播电视塔",
    "东方明珠塔": "东方明珠广播电视塔",
    "东方明珠广播电视塔": "东方明珠广播电视塔",
    "上海博物馆": "上海博物馆",
    "上海博物馆（人民广场馆）": "上海博物馆",
    "上海博物馆(人民广场馆)": "上海博物馆",
    "上海博物馆人民广场馆": "上海博物馆",
    "上海博物馆东馆": "上海博物馆东馆",
    "上海博物馆（东馆）": "上海博物馆东馆",
    "上海博物馆(东馆)": "上海博物馆东馆",
    "上海科技馆": "上海科技馆",
    "上海自然博物馆": "上海自然博物馆",
    "中华艺术宫": "中华艺术宫",
    "南京路步行街": "南京东路 (上海市)",
    "南京路": "南京东路 (上海市)",
    "南京东路": "南京东路 (上海市)",
    "人民广场": "人民广场 (上海市)",
    "人民公园": "上海人民公园",
    "上海人民公园": "上海人民公园",
    "思南公馆": "思南公馆",
    "田子坊": "田子坊",
    "武康路": "武康路 (上海)",
    "静安寺": "静安寺",
    "上海静安寺": "静安寺",
    "上海中心": "上海中心大厦",
    "上海中心大厦": "上海中心大厦",
    "金茂大厦": "金茂大厦",
    "上海环球金融中心": "上海环球金融中心",
    "环球金融中心": "上海环球金融中心",
    "复星艺术中心": "复星艺术中心",
    "和平饭店": "和平饭店",
    "上海和平饭店": "和平饭店",
    "陆家嘴": "陆家嘴",
    "淮海路": "淮海中路",
    "淮海中路": "淮海中路",
    "多伦路": "多伦路文化名人街",
    "上海大剧院": "上海大剧院",
    "东方艺术中心": "东方艺术中心",
    "上海东方艺术中心": "东方艺术中心",
    "复兴公园": "复兴公园 (上海市)",
    "中山公园": "中山公园 (上海市)",
    "世纪公园": "世纪公园 (上海)",
    "鲁迅公园": "上海鲁迅公园",
    "七宝老街": "七宝镇",
    "七宝古镇": "七宝镇",
    "朱家角": "朱家角镇",
    "朱家角古镇": "朱家角镇",
    "上海迪士尼乐园": "上海迪士尼樂園",
    "上海迪士尼樂園": "上海迪士尼樂園",
    "迪士尼乐园": "上海迪士尼樂園",
    "迪士尼樂園": "上海迪士尼樂園",
    "上海迪士尼乐园(上海国际旅游度假区)": "上海迪士尼樂園",
    "上海迪士尼": "上海迪士尼樂園",
    "外白渡桥": "外白渡桥",
}

HONG_KONG_TITLES: Dict[str, str] = {
    "维多利亚港": "维多利亚港",
    "维港": "维多利亚港",
    "香港维多利亚港": "维多利亚港",
    "太平山": "太平山 (香港)",
    "太平山顶": "太平山 (香港)",
    "山顶": "太平山 (香港)",
    "太平山山顶": "太平山 (香港)",
    "星光大道": "星光大道 (香港)",
    "尖沙咀": "尖沙咀",
    "尖沙咀钟楼": "前九广铁路钟楼",
    "中环": "中环",
    "铜锣湾": "铜锣湾",
    "旺角": "旺角",
    "油麻地": "油麻地",
    "通菜街": "通菜街",
    "女人街": "通菜街",
    "兰桂坊": "兰桂坊",
    "M+博物馆": "M+",
    "M+": "M+",
    "香港艺术馆": "香港艺术馆",
    "香港历史博物馆": "香港历史博物馆",
    "香港科学馆": "香港科学馆",
    "香港太空馆": "香港太空馆",
    "金紫荆广场": "金紫荆广场",
    "香港会议展览中心": "香港会议展览中心",
    "中银大厦": "中银大厦 (香港)",
    "天坛大佛": "天坛大佛",
    "昂坪360": "昂坪360",
    "昂坪缆车": "昂坪360",
    "长洲": "长洲 (香港)",
    "长洲岛": "长洲 (香港)",
    "赤柱": "赤柱",
    "石澳": "石澳",
    "黄大仙祠": "黄大仙祠 (香港)",
    "啬色园黄大仙祠": "黄大仙祠 (香港)",
    "跑马地": "跑马地",
    "海港城": "海港城",
    "朗豪坊": "朗豪坊",
    "砵甸乍街": "砵甸乍街",
    "石板街": "砵甸乍街",
    "荷李活道": "荷李活道",
    "香港杜莎夫人蜡像馆": "香港杜莎夫人蜡像馆",
    "杜莎夫人蜡像馆": "香港杜莎夫人蜡像馆",
    "麦理浩径": "麦理浩径",
    "志莲净苑": "志莲净苑",
    "香港迪士尼乐园": "香港迪士尼乐园",
    "香港迪士尼": "香港迪士尼乐园",
    "香港海洋公园": "香港海洋公园",
    "海洋公园": "香港海洋公园",
    "香港大学": "香港大学",
    "香港中文大学": "香港中文大学",
    # 中文条目没有首图的景点，直接指定已核对的 Commons 文件名（仍通过 API 取图）
    "香港故宫文化博物馆": "File:Hong Kong Palace Museum 2022.jpg",
    "香港故宫博物馆": "File:Hong Kong Palace Museum 2022.jpg",
    "凌霄阁": "File:The Peak Tower 201108.jpg",
    "天星小轮": "File:Tsim Sha Tsui Ferry Pier.jpg",
    "庙街": "File:GateOfTempleInHongKong.jpg",
    "庙街夜市": "File:GateOfTempleInHongKong.jpg",
    "浅水湾": "File:View of Repulse Bay from Sir Cecil's Ride.jpg",
    "西贡": "File:Sai Kung Town Aerial View 201706.jpg",
    "西贡市": "File:Sai Kung Town Aerial View 201706.jpg",
    "九龙寨城公园": "File:Kowloon Walled City Park Overview 201807.jpg",
    "新天地": "File:Xintiandi5.jpg",
    "上海新天地": "File:Xintiandi5.jpg",
    "宝莲禅寺": "File:Po Lin Monastery 2.jpg",
    "国际金融中心": "File:IFC, Hong Kong Island (2796343561)(cropped).jpg",
    "国际金融中心二期": "File:IFC, Hong Kong Island (2796343561)(cropped).jpg",
    "香港湿地公园": "File:Hong Kong Wetland Park overview1 201612.jpg",
    "中环半山扶手电梯": "File:Central-Mid-Levels Escalator and Walkway System 2017.jpg",
    "半山自动扶梯": "File:Central-Mid-Levels Escalator and Walkway System 2017.jpg",
    "中环至半山自动扶手系统": "File:Central-Mid-Levels Escalator and Walkway System 2017.jpg",
    "时代广场": "File:Times Square, Hong Kong.jpg",
    "南莲园池": "File:Nan Lian Garden Overview 201807.jpg",
    "龙脊": "File:龙脊径起点 - Starting Point of Dragon's Back Trail - 2015.01 - panoramio.jpg",
}

# 已通过维基媒体接口核对的条目首图文件名；仅在 pageimages API 限流时用于直连文件地址的兜底
CURATED_FALLBACK_FILES: Dict[str, str] = {
    "豫园": "Shanghai_-_Yu_Garden_-_0035.jpg",
    "上海博物馆东馆": "Shanghai_Museum_East.jpg",
    "上海博物馆": "20694-Shanghai_(32225501024).jpg",
    "思南公馆": "Sinan_Mansions_Shanghai.JPG",
    "外滩": "A_picture_from_China_every_day_101.jpg",
    "东方明珠广播电视塔": "Oriental_Pearl_Tower_in_Shanghai.jpg",
    "南京东路 (上海市)": "East_Nanjing_Road_2020_(50361842166).jpg",
    "上海人民公园": "View_over_People's_Park_from_the_Shanghai_Urban_Planning_Exhibition_Center.jpg",
    "人民广场 (上海市)": "Peoples_Square.jpg",
    "武康路 (上海)": "Wukang_Road_near_Huaihai_Road,_Shanghai.jpg",
    "田子坊": "Shanghai_Tianzifang_上海田子坊_-_panoramio.jpg",
    "静安寺": "静安寺·上海静安.jpg",
    "上海中心大厦": "20211125_Shanghai_Tower_(51713673194).jpg",
    "金茂大厦": "20090426_5223_Shanghai_Jin_Mao_Tower.jpg",
    "上海环球金融中心": "20240309_000619_Shanghai_World_Financial_Center.jpg",
    "复星艺术中心": "上海复星艺术中心.jpg",
    "和平饭店": "The_Peace_Hotel.jpg",
    "上海迪士尼樂園": "上海迪士尼乐园奇幻童话城堡正面.jpg",
    "上海科技馆": "Shanghai_Science_Technology_Museum.jpg",
    "上海自然博物馆": "Shanghai_(December_5,_2015)_-_07.jpg",
    "中华艺术宫": "中华艺术宫正面2013.jpg",
    "朱家角镇": "朱家角中心区·朱家角镇·（俯拍）.jpg",
    "七宝镇": "Bridge_at_Nanxi_Street_over_Puhuitang_River,_Qibao.jpg",
    "淮海中路": "Middle_Huaihai_Rd._2.JPG",
    "外白渡桥": "WaibaiduBridgeOld1.jpg",
    "上海大剧院": "Shanghaigrandtheatre.jpg",
    "东方艺术中心": "东方艺术中心·上海浦东·俯视.jpg",
    "复兴公园 (上海市)": "Fuxing_Park,_Shanghai.JPG",
    "世纪公园 (上海)": "Century_Park_Shanghai,_fishing.jpg",
    "上海鲁迅公园": "Shanghai_-_Lu_Xun_statue.jpg",
    "维多利亚港": "Hong_Kong_Skyline_viewed_from_Victoria_Peak.jpg",
    "太平山 (香港)": "Victoria_Peak_from_Findlay_Road.jpg",
    "星光大道 (香港)": "Avenue_of_Stars_201901.jpg",
    "尖沙咀": "Tsim_Sha_Tsui_Overview_2018.jpg",
    "前九广铁路钟楼": "Hong_Kong_Clock_Tower_during_lumiereshk_201711.jpg",
    "中环": "Hong_Kong_Island_Skyline_2009.jpg",
    "铜锣湾": "Causeway_Bay_(sky_blue_version).JPG",
    "旺角": "HK_Mong_Kok_view2008.jpg",
    "油麻地": "Yau_Ma_Tei_Overview_201105.jpg",
    "通菜街": "Tung_Choi_Street_2021_03_part1.jpg",
    "兰桂坊": "Lan_Kwai_Fong_during_day.JPG",
    "M+": "WKCD_M+,_2021.11.jpg",
    "香港艺术馆": "Hong_Kong_Museum_of_Art_20250716.jpg",
    "香港历史博物馆": "HongKongMuseumOfHistory.png",
    "香港科学馆": "HKScienceMuseumview.jpg",
    "香港太空馆": "Hong_Kong_Space_Museum208.jpg",
    "金紫荆广场": "GoldenBauhiniaSquare.jpg",
    "香港会议展览中心": "Hong_Kong_Convention_and_Exhibition_Centre_200906.jpg",
    "中银大厦 (香港)": "Hong_Kong_Skyline_20180529.jpg",
    "天坛大佛": "Tian_Tan_Buddha_2013.JPG",
    "昂坪360": "Ngong_Ping_360_Cable_Car_and_HKG_2021-09.jpg",
    "长洲 (香港)": "Blick_über_Cheung_Chau.JPG",
    "赤柱": "Stanley_Peninsula.jpg",
    "石澳": "ShekO5.jpg",
    "黄大仙祠 (香港)": "HK_WongTaiSinTemple.JPG",
    "跑马地": "Happy_Valley_2015.jpg",
    "海港城": "Harbour_City_Overview_2011.jpg",
    "朗豪坊": "Langham_Place.jpg",
    "砵甸乍街": "Pottinger_Street_2017.jpg",
    "荷李活道": "East_of_Hollywood_Road.jpg",
    "麦理浩径": "20190604_Maclehose_trail_plate.jpg",
    "志莲净苑": "20260807_Shan_Men,_Chi_Lin_Nunnery.jpg",
    "香港迪士尼乐园": "Hong_Kong_Disneyland_Castle.jpg",
    "香港海洋公园": "Ocean_Park_Lowland_aerial_view_2018.jpg",
}

_CACHE: Dict[str, Dict[str, Any]] = {}
_LOCK = threading.Lock()
_LAST_CALL = 0.0
_SESSION = requests.Session()


def _strip_html(value: Any) -> str:
    text = str(value or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _api_get(api: str, params: Dict[str, Any], timeout: float = 4.0, attempts: int = 2) -> Optional[Dict[str, Any]]:
    """带节流与 429 重试的 MediaWiki API 请求。"""
    global _LAST_CALL
    params = dict(params)
    params.setdefault("format", "json")
    params.setdefault("formatversion", "2")
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    for attempt in range(attempts):
        wait = MIN_INTERVAL - (time.time() - _LAST_CALL)
        if wait > 0:
            time.sleep(wait)
        _LAST_CALL = time.time()
        try:
            response = _SESSION.get(api, params=params, headers=headers, timeout=timeout)
        except Exception:  # noqa: BLE001
            time.sleep(0.8 + attempt * 0.6)
            continue
        if response.status_code == 200:
            try:
                data = response.json()
                if isinstance(data, dict):
                    if data.get("error"):
                        return None
                    return data
            except ValueError:
                return None
        if response.status_code == 429:
            if attempt + 1 >= attempts:
                return None
            retry_after = response.headers.get("Retry-After")
            try:
                delay = float(retry_after) if retry_after else 1.4 * (attempt + 1)
            except ValueError:
                delay = 1.4 * (attempt + 1)
            time.sleep(min(delay, 4.0))
            continue
        return None
    return None


def _credit_from_meta(meta: Dict[str, Any]) -> str:
    def val(key: str) -> str:
        item = meta.get(key) or {}
        return _strip_html(item.get("value")) if isinstance(item, dict) else ""

    artist = val("Artist") or "Wikimedia Commons 编者"
    license_name = val("LicenseShortName") or val("License")
    if len(artist) > 46:
        artist = artist[:43] + "…"
    return f"{artist} · {license_name or 'Wikimedia Commons'}"


def _commons_file_info(file_title: str) -> Optional[Dict[str, Any]]:
    """调用 Commons imageinfo API，返回缩略图与署名许可；API 限流时回退到文件地址。"""
    if not file_title.lower().startswith("file:"):
        file_title = f"File:{file_title}"
    bare_name = file_title.split(":", 1)[1].strip()
    for api in (COMMONS_API, ZH_WIKI_API):
        data = _api_get(
            api,
            {
                "action": "query",
                "prop": "imageinfo",
                "iiprop": "url|extmetadata",
                "iiurlwidth": 900,
                "titles": file_title,
            },
            attempts=2,
        )
        pages = ((data or {}).get("query") or {}).get("pages") or []
        if pages:
            info_list = pages[0].get("imageinfo")
            if info_list:
                info = info_list[0]
                ext = info.get("extmetadata") or {}
                image_url = info.get("thumburl") or info.get("url") or ""
                if image_url:
                    return {
                        "photo_url": image_url,
                        "credit": f"{_credit_from_meta(ext)} · Wikimedia Commons",
                        "credit_url": info.get("descriptionurl") or "",
                        "source": "wikimedia",
                        "page_title": file_title,
                    }
    # API 临时限流或缺少元数据：仍通过维基共享资源的文件地址取图，并保留来源页
    fallback_url = f"https://commons.wikimedia.org/wiki/Special:FilePath/{quote(bare_name)}?width=900"
    return {
        "photo_url": fallback_url,
        "credit": "Wikimedia Commons 编者 · 查看来源",
        "credit_url": f"https://commons.wikimedia.org/wiki/File:{quote(bare_name.replace(' ', '_'))}",
        "source": "wikimedia",
        "page_title": file_title,
    }


def _wiki_page_image(title: str) -> Optional[Dict[str, Any]]:
    """调用中文维基 pageimages API 取条目首图，再尝试用 imageinfo 补署名。"""
    data = _api_get(
        ZH_WIKI_API,
        {
            "action": "query",
            "prop": "pageimages",
            "piprop": "name|thumbnail",
            "pithumbsize": 900,
            "redirects": "1",
            "titles": title,
        },
        attempts=3,
    )
    pages = ((data or {}).get("query") or {}).get("pages") or []
    if not pages:
        fallback_file = CURATED_FALLBACK_FILES.get(title)
        return _commons_file_info(fallback_file) if fallback_file else None
    page = pages[0]
    if page.get("missing") or page.get("invalid"):
        fallback_file = CURATED_FALLBACK_FILES.get(title)
        return _commons_file_info(fallback_file) if fallback_file else None
    file_name = page.get("pageimage") or ""
    thumb_url = (page.get("thumbnail") or {}).get("source") or ""
    page_title = page.get("title") or title
    if file_name and file_name.lower().endswith(".svg"):
        return None
    if not thumb_url and not file_name:
        fallback_file = CURATED_FALLBACK_FILES.get(page_title) or CURATED_FALLBACK_FILES.get(title)
        return _commons_file_info(fallback_file) if fallback_file else None

    fallback = {
        "photo_url": thumb_url
        or f"https://commons.wikimedia.org/wiki/Special:FilePath/{quote(file_name)}?width=900",
        "credit": "Wikimedia Commons 编者 · 查看来源",
        "credit_url": f"https://commons.wikimedia.org/wiki/File:{quote(file_name.replace(' ', '_'))}"
        if file_name
        else f"https://zh.wikipedia.org/wiki/{quote(page_title)}",
        "source": "wikimedia",
        "page_title": page_title,
    }
    if not file_name:
        return fallback
    info = _commons_file_info(file_name)
    if info:
        info["page_title"] = page_title
        return info
    return fallback


def _resolve_key(name: str, city: str) -> Optional[str]:
    normalized = re.sub(r"\s+", "", name).translate(str.maketrans("（）", "()"))
    if city in {"上海", "上海市"}:
        titles = SHANGHAI_TITLES
    elif city in {"香港", "香港特别行政区"}:
        titles = HONG_KONG_TITLES
    else:
        return None
    return titles.get(normalized)


def get_wikimedia_photo(name: str, city: str) -> Optional[Dict[str, Any]]:
    """只查询已核对城市和场馆身份的维基媒体条目。"""
    target = _resolve_key(name, city.strip())
    if not target:
        return None
    with _LOCK:
        cached = _CACHE.get(target)
        ttl = 12 * 3600 if cached and cached["value"] else 120
        if cached and time.monotonic() - cached["stored_at"] < ttl:
            return cached["value"]

        if target.lower().startswith("file:"):
            result = _commons_file_info(target)
        else:
            result = _wiki_page_image(target)
        _CACHE[target] = {"stored_at": time.monotonic(), "value": result}
        return result
