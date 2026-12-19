"""Unsplash图片服务"""

import time
from typing import Dict, List, Optional, Tuple

import requests
from ..config import get_settings


class UnsplashService:
    """Unsplash图片服务类"""

    def __init__(self):
        """初始化服务"""
        settings = get_settings()
        self.access_key = settings.unsplash_access_key
        self.base_url = "https://api.unsplash.com"
        self._cache: Dict[Tuple[str, int], Tuple[float, List[dict]]] = {}

    def search_photos(self, query: str, per_page: int = 5) -> List[dict]:
        """
        搜索图片

        Args:
            query: 搜索关键词
            per_page: 每页数量

        Returns:
            图片列表
        """
        if not self.access_key:
            return []

        cache_key = (query, per_page)
        cached = self._cache.get(cache_key)
        if cached and time.time() - cached[0] < 6 * 3600:
            return cached[1]

        try:
            url = f"{self.base_url}/search/photos"
            headers = {"Authorization": f"Client-ID {self.access_key}", "Accept-Version": "v1"}
            params = {"query": query, "per_page": per_page}

            response = requests.get(url, headers=headers, params=params, timeout=10)
            response.raise_for_status()

            data = response.json()
            results = data.get("results", [])

            # 提取图片URL与署名信息
            photos = []
            for photo in results:
                user = photo.get("user", {}) or {}
                photos.append(
                    {
                        "id": photo.get("id"),
                        "url": photo.get("urls", {}).get("regular"),
                        "thumb": photo.get("urls", {}).get("small"),
                        "description": photo.get("description") or photo.get("alt_description"),
                        "photographer": user.get("name"),
                        "credit": f"{user.get('name') or 'Unsplash 摄影师'} · Unsplash",
                        "credit_url": (user.get("links", {}) or {}).get("html"),
                    }
                )

            self._cache[cache_key] = (time.time(), photos)
            return photos

        except Exception as e:
            print(f"❌ Unsplash搜索失败: {str(e)}")
            return []

    def get_photo_url(self, query: str) -> Optional[str]:
        """
        获取单张图片URL

        Args:
            query: 搜索关键词

        Returns:
            图片URL
        """
        photos = self.search_photos(query, per_page=1)
        if photos:
            return photos[0].get("url")
        return None

    def get_photo(self, query: str) -> Optional[dict]:
        """获取单张图片及其署名信息"""
        photos = self.search_photos(query, per_page=1)
        if photos:
            return photos[0]
        return None


# 全局服务实例
_unsplash_service = None


def get_unsplash_service() -> UnsplashService:
    """获取Unsplash服务实例(单例模式)"""
    global _unsplash_service

    if _unsplash_service is None:
        _unsplash_service = UnsplashService()

    return _unsplash_service
