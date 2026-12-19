import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import poi


class AttractionPhotoTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(poi.router)
        self.client = TestClient(app)

    @patch.object(poi, "get_wikimedia_photo", return_value=None)
    @patch.object(poi.amap_rest, "place_detail")
    def test_photo_fallback_uses_verified_poi(self, place_detail, _wikimedia):
        place_detail.return_value = {
            "id": "B0FFGYMCF9",
            "name": "迪士尼小镇",
            "city": "上海市",
            "photos": [{"url": "http://store.is.autonavi.com/spot.jpg"}],
        }
        params = {"name": "迪士尼小镇", "city": "上海", "poi_id": "B0FFGYMCF9"}
        result = self.client.get("/poi/photo", params=params).json()["data"]
        self.assertEqual(result["source"], "amap")
        self.assertEqual(result["photo_url"], "https://store.is.autonavi.com/spot.jpg")
        place_detail.assert_called_once_with("B0FFGYMCF9", include_photos=True)

        place_detail.return_value["name"] = "上海迪士尼乐园"
        result = self.client.get("/poi/photo", params=params).json()["data"]
        self.assertIsNone(result["photo_url"])
