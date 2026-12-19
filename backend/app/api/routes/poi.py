"""POI相关API路由"""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
from urllib.parse import urlsplit
from ...services import amap_rest
from ...services.poi_identity import venue_key
from ...services.amap_service import get_amap_service
from ...services.photo_service import get_wikimedia_photo

router = APIRouter(prefix="/poi", tags=["POI"])


class POIDetailResponse(BaseModel):
    """POI详情响应"""
    success: bool
    message: str
    data: Optional[dict] = None


@router.get(
    "/detail/{poi_id}",
    response_model=POIDetailResponse,
    summary="获取POI详情",
    description="根据POI ID获取详细信息,包括图片"
)
async def get_poi_detail(poi_id: str):
    """
    获取POI详情
    
    Args:
        poi_id: POI ID
        
    Returns:
        POI详情响应
    """
    try:
        amap_service = get_amap_service()
        
        # 调用高德地图POI详情API
        result = amap_service.get_poi_detail(poi_id)
        
        return POIDetailResponse(
            success=True,
            message="获取POI详情成功",
            data=result
        )
        
    except Exception as e:
        print(f"❌ 获取POI详情失败: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"获取POI详情失败: {str(e)}"
        )


@router.get(
    "/search",
    summary="搜索POI",
    description="根据关键词搜索POI"
)
async def search_poi(keywords: str, city: str = "北京"):
    """
    搜索POI

    Args:
        keywords: 搜索关键词
        city: 城市名称

    Returns:
        搜索结果
    """
    try:
        amap_service = get_amap_service()
        result = amap_service.search_poi(keywords, city)

        return {
            "success": True,
            "message": "搜索成功",
            "data": result
        }

    except Exception as e:
        print(f"❌ 搜索POI失败: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"搜索POI失败: {str(e)}"
        )


@router.get("/photo", summary="查询已核对地点的配图")
def get_attraction_photo(
    name: str,
    city: str = "",
    poi_id: str = Query("", max_length=32, pattern=r"^[A-Za-z0-9]*$"),
    amap_only: bool = False,
):
    photo = None if amap_only else get_wikimedia_photo(name, city)
    source = "wikimedia" if photo else None
    if photo is None and poi_id:
        detail = amap_rest.place_detail(poi_id, include_photos=True)
        detail_city = detail.get("city") or ""
        same_city = not city or not detail_city or city.removesuffix("市") == detail_city.removesuffix("市")
        same_name = venue_key(detail.get("name") or "", city) == venue_key(name, city)
        if detail.get("id") == poi_id and same_name and same_city:
            for entry in detail.get("photos") or []:
                url = entry.get("url") if isinstance(entry, dict) else None
                if not isinstance(url, str):
                    continue
                if url.startswith("http://") and urlsplit(url).netloc == "store.is.autonavi.com":
                    url = "https://" + url.removeprefix("http://")
                if not url.startswith("https://"):
                    continue
                photo = {
                    "photo_url": url,
                    "credit": "高德地图地点图库",
                    "credit_url": f"https://uri.amap.com/poidetail?poiid={poi_id}",
                }
                source = "amap"
                break
    return {
        "success": True,
        "message": "获取图片成功" if photo else "暂未找到对应地点的配图",
        "data": {
            "name": name,
            "photo_url": (photo or {}).get("url") or (photo or {}).get("photo_url"),
            "credit": (photo or {}).get("credit"),
            "credit_url": (photo or {}).get("credit_url"),
            "source": source,
        },
    }
