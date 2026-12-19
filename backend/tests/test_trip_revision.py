import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.models.itinerary import AnalyzeRequest
from app.services.trip_revision import preview_revision


class TripRevisionTests(unittest.TestCase):
    def setUp(self):
        self.request = AnalyzeRequest(
            city="上海",
            date="2026-12-19",
            start_time="09:00",
            start_location={"name": "豫园", "longitude": 121.49, "latitude": 31.23},
            start_from_first_stop=True,
            stops=[
                {"id": "garden", "name": "豫园", "longitude": 121.49, "latitude": 31.23},
                {
                    "id": "museum", "name": "上海博物馆",
                    "longitude": 121.47, "latitude": 31.23,
                    "reservation": {"time": "14:00", "advance_minutes": 15},
                },
            ],
        )

    @patch("app.services.trip_revision.analyze_trip")
    @patch("app.agents.revision_agent.get_llm")
    def test_null_unused_fields_and_late_reservation(self, model_factory, analyze):
        model_factory.return_value = SimpleNamespace(
            base_url="https://chat.ecnu.edu.cn/open/api/v1",
            invoke=lambda *args, **kwargs: (
                '{"action":"start_time","target_id":null,"before_id":null,"value":"15:00"}'
            ),
        )
        analyze.return_value = {
            "success": True,
            "baseline": {
                "stops": [
                    {"name": "豫园", "reservation_status": "none", "rain_hit": False},
                    {"name": "上海博物馆", "reservation_status": "late", "late_minutes": 95, "rain_hit": False},
                ],
                "totals": {"pending_legs": 0},
            },
            "weather": {"status": "ok", "hours": [{"probability": 30}]},
        }

        result = preview_revision(self.request, "出发改到下午三点")
        self.assertEqual(result["payload"]["start_time"], "15:00")
        self.assertEqual(self.request.start_time, "09:00")
        self.assertFalse(result["can_apply"])
        self.assertIn("95 分钟", result["blockers"][0])
        self.assertEqual(analyze.call_args.args[0].stops[1].reservation.time, "14:00")

    def test_evening_add_resolves_new_poi_and_keeps_hotel(self):
        request = AnalyzeRequest(
            city="上海", date="2099-01-01", start_from_first_stop=True, transport="walk",
            start_location={"name": "上海迪士尼乐园", "longitude": 121.66, "latitude": 31.143},
            stops=[
                {"id": "park", "name": "上海迪士尼乐园", "longitude": 121.66, "latitude": 31.143,
                 "visit_duration": 150},
                {"id": "hotel", "kind": "hotel", "name": "酒店", "longitude": 121.67, "latitude": 31.143,
                 "visit_duration": 0},
            ],
        )
        result_poi = {"id": "town", "name": "迪士尼小镇", "type": "购物服务;特色商业街;商业街区",
                      "longitude": 121.661, "latitude": 31.141, "address": ""}
        llm = SimpleNamespace(base_url="https://chat.ecnu.edu.cn/open/api/v1",
                              invoke=lambda *args, **kw: '{"action":"add","value":"迪士尼小镇","earliest_visit":"18:00"}')
        with (
            patch("app.agents.revision_agent.get_llm", return_value=llm),
            patch("app.services.trip_revision.amap_rest.place_text", return_value=[result_poi]),
            patch("app.services.trip_revision.amap_rest.place_detail", return_value={}),
            patch("app.agents.weather_agent.fetch_hourly", return_value={"status": "unavailable", "hours": []}),
            patch("app.agents.route_agent.amap_rest.walking_route",
                  return_value={"status": "verified", "duration_seconds": 300, "mode": "walk"}),
        ):
            result = preview_revision(request, "晚上新增游玩迪士尼小镇")
        self.assertTrue(result["can_apply"], result["blockers"])
        stops = result["analysis"]["baseline"]["stops"]
        self.assertEqual([stop["id"] for stop in stops], ["park", "poi-town", "hotel"])
        self.assertEqual(stops[0]["stay_minutes"], 420)
        self.assertEqual(stops[1]["visit_start_seconds"], 18 * 3600)
        self.assertEqual([stop.id for stop in request.stops], ["park", "hotel"])

    @patch("app.services.trip_revision.analyze_trip")
    @patch("app.agents.revision_agent.get_llm")
    def test_locked_stop_cannot_be_removed(self, model_factory, analyze):
        model_factory.return_value = SimpleNamespace(
            base_url="https://chat.ecnu.edu.cn/open/api/v1",
            invoke=lambda *args, **kwargs: '{"action":"skip","target_id":"museum"}',
        )

        with self.assertRaisesRegex(ValueError, "已锁定预约"):
            preview_revision(self.request, "跳过上海博物馆")
        analyze.assert_not_called()


if __name__ == "__main__":
    unittest.main()
