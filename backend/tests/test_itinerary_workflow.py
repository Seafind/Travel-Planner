import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.agents.trip_planner_agent import MultiAgentTripPlanner, PlanningError, PlanningStageTimeout, planning_stage
from app.api.main import app
from app.models.itinerary import AnalyzeRequest
from app.models.schemas import Hotel, Location, TripRequest
from app.services import amap_rest
from app.services.photo_service import _resolve_key
from app.services.trip_analysis import _analyze_trip_uncached
from app.agents.weather_agent import assess_rain
from test_trip_hotels import make_plan, make_request


def stop(name, longitude, time=None):
    return {
        "id": name, "name": name, "longitude": longitude, "latitude": 31.2,
        "reservation": {"time": time} if time else None,
    }


def itinerary(stops, **kwargs):
    return AnalyzeRequest(
        city="上海", date="2026-12-22", transport="walk",
        start_location={"name": "计划起点", "longitude": 121.4, "latitude": 31.2},
        stops=stops, **kwargs,
    )


class ItineraryWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("app.agents.attraction_agent.diverse_landmarks", return_value=[]))

    def analyze(self, request, *, missing_at=None, candidates=()):
        def route(origin, destination):
            return {"status": "pending" if destination[0] == missing_at else "verified",
                    "duration_seconds": 600, "mode": "walk"}
        with patch("app.agents.weather_agent.fetch_hourly", return_value={"status": "unavailable", "hours": []}), \
             patch.object(amap_rest, "walking_route", side_effect=route), \
             patch.object(amap_rest, "around_search", return_value=list(candidates)), \
             patch.object(amap_rest, "place_detail", return_value={}):
            return _analyze_trip_uncached(request, refresh=True)

    def test_plan_retains_first_stop_and_all_reservations(self):
        result = self.analyze(itinerary(
            [stop("预约一", 121.41, "10:00"), stop("预约二", 121.42, "13:00")],
            start_from_first_stop=True,
        ))
        self.assertEqual([r["stop_id"] for r in result["baseline"]["reservations"]], ["预约一", "预约二"])

    def test_remove_only_the_selected_booking(self):
        result = self.analyze(itinerary(
            [stop("预约一", 121.41, "10:00"), stop("预约二", 121.42, "13:00")],
            target_stop_id="预约二",
        ))
        preview = result["reservation_skip"]
        self.assertEqual(preview["replaced_stop_id"], "预约二")
        self.assertEqual([r["stop_id"] for r in preview["plan"]["reservations"]], ["预约一"])

    def test_pending_downstream_leg_blocks_skip(self):
        result = self.analyze(itinerary(
            [stop("甲", 121.41), stop("乙", 121.42), stop("丙", 121.43)], target_stop_id="甲",
        ), missing_at=121.43)
        self.assertEqual(result["skip"]["status"], "pending")

    def test_manual_replacement_without_rain_preserves_expected_visit_duration(self):
        candidate = dict(id="candidate", name="海事博物馆", address="", longitude=121.44,
                         latitude=31.2, type="科教文化服务;博物馆", typecode="", open_today="")
        result = self.analyze(itinerary(
            [stop("甲", 121.41), stop("乙", 121.42)], target_stop_id="甲",
        ), candidates=[candidate])
        self.assertEqual(result["meta"]["replacement_mode"], "manual")
        self.assertEqual(result["candidates"][0]["plan"]["stops"][1]["poi_id"], "candidate")
        self.assertEqual(result["candidates"][0]["stay_minutes"], 120)

    def test_replacement_checks_named_landmarks_even_without_deferred_pois(self):
        nearby = [
            dict(id="commercial", name="上海恐龙之谷", type="风景名胜;风景名胜",
                 keytag="主题公园", parent_id="mall", longitude=121.4101, latitude=31.2),
            dict(id="minor", name="本地园林", type="公园", longitude=121.4102, latitude=31.2),
            dict(id="library", name="南京东路街道社区图书馆", type="科教文化服务;图书馆",
                 longitude=121.4103, latitude=31.2),
        ]
        landmark = dict(id="landmark", name="人民公园", type="风景名胜;公园",
                        longitude=121.42, latitude=31.2)
        request = itinerary([stop("甲", 121.41), stop("乙", 121.43)], target_stop_id="甲")
        with patch("app.agents.attraction_agent.diverse_landmarks", return_value=[landmark]):
            result = self.analyze(request, candidates=nearby)
        self.assertEqual([item["name"] for item in result["candidates"]], ["人民公园", "本地园林"])

    def test_rain_automatically_targets_the_outdoor_stop(self):
        outdoor = stop("人民公园", 121.41)
        candidate = dict(id="museum", name="海事博物馆", address="", longitude=121.44, latitude=31.2,
                         type="科教文化服务;博物馆", typecode="", open_today="")
        forecast = {"status": "ok", "hours": [
            {"probability": 80, "start_minute": 540, "end_minute": 600,
             "start_time": "09:00", "end_time": "10:00"}
        ]}
        request = itinerary([outdoor, stop("纪念馆", 121.42)])
        with patch("app.agents.weather_agent.fetch_hourly", return_value=forecast), \
             patch.object(amap_rest, "around_search", return_value=[candidate]), \
             patch.object(amap_rest, "place_detail", return_value={}), \
             patch.object(amap_rest, "walking_route", return_value={
                 "status": "verified", "duration_seconds": 600, "mode": "walk"
             }):
            result = _analyze_trip_uncached(request, refresh=True)
        self.assertEqual(result["affected_stop_id"], "人民公园")
        self.assertEqual(result["meta"]["replacement_mode"], "rain")
        self.assertEqual(result["candidates"][0]["name"], "海事博物馆")
        self.assertTrue(result["candidates"][0]["plan"]["stops"][1]["indoor"])

    def test_invalid_time_is_rejected_at_api_boundary(self):
        client = TestClient(app)
        body = itinerary([stop("甲", 121.41)]).model_dump()
        body["start_time"] = "09:75"
        self.assertEqual(client.post("/api/live/trip/analyze", json=body).status_code, 422)

    def test_compact_model_reply_uses_request_metadata(self):
        planner = object.__new__(MultiAgentTripPlanner)
        request = make_request()
        draft = planner._parse_response(
            '{"days":[{"attractions":[{"name":"外滩","location":{"longitude":121.49,"latitude":31.24},'
            '"visit_duration":90,"description":"滨江景观"}]}],"overall_suggestions":"按天气安排行程"}',
            request,
        )
        self.assertEqual(draft.city, request.city)
        self.assertEqual(draft.days[0].transportation, request.transportation)
        self.assertEqual(draft.days[0].attractions[0].address, "")

    def test_wrapped_timeout_reports_stage(self):
        with self.assertRaisesRegex(PlanningStageTimeout, "模型编排行程"):
            with planning_stage("模型编排行程"):
                try:
                    raise TimeoutError()
                except TimeoutError as exc:
                    raise RuntimeError("模型调用失败") from exc

    def test_invalid_model_output_is_an_explicit_error(self):
        planner = object.__new__(MultiAgentTripPlanner)
        with self.assertRaises(PlanningError):
            planner._parse_response("invalid JSON", make_request())

    def test_single_day_request_is_valid(self):
        request = TripRequest(city="上海", start_date="2026-12-22", end_date="2026-12-22",
                              travel_days=1, transportation="步行", accommodation="经济型酒店")
        self.assertEqual(request.travel_days, 1)

    def test_departures_reference_the_previous_night_of_a_multi_day_trip(self):
        plan = make_plan()
        for index, day in enumerate(plan.days):
            day.hotel = Hotel(name=f"酒店 {index}", poi_id=f"H-{index}",
                              location=Location(longitude=121.49 + index / 100, latitude=31.23))
        planner = object.__new__(MultiAgentTripPlanner)
        planner._set_departures(plan, make_request(), None)
        for previous, outgoing in zip(plan.days, plan.days[1:]):
            self.assertEqual(outgoing.departure.hotel_night_id, previous.hotel_night_id)
            self.assertEqual(outgoing.departure.location, previous.hotel.location)
            self.assertEqual(outgoing.departure.name, previous.hotel.name)
            self.assertNotEqual(outgoing.hotel.name, outgoing.departure.name)

    def test_missing_hotel_marks_next_departure_pending(self):
        plan = make_plan()
        planner = object.__new__(MultiAgentTripPlanner)
        planner._set_departures(plan, make_request(), None)
        self.assertEqual(plan.days[1].departure.status, "pending")
        self.assertIsNone(plan.days[1].departure.location)

    def test_bad_poi_does_not_discard_valid_results(self):
        response = {"status": "1", "pois": [
            {"id": "valid", "name": "地点", "location": "121.4,31.2"},
            {"id": "broken", "name": "地点", "location": []},
        ]}
        with patch.object(amap_rest, "_request_json", return_value=response):
            self.assertEqual([item["id"] for item in amap_rest.place_text("地点", "上海")], ["valid"])

    def test_rain_window_obeys_half_open_boundary_at_second_precision(self):
        hours = [{"start_minute": 780, "end_minute": 840,
                  "probability": 80, "start_time": "13:00", "end_time": "14:00"}]
        self.assertTrue(assess_rain(hours, 840 * 60 - 1, 840 * 60 + 1, 60)["hit"])
        self.assertFalse(assess_rain(hours, 840 * 60, 841 * 60, 60)["hit"])

    def test_photo_lookup_preserves_city_and_branch(self):
        self.assertIsNone(_resolve_key("人民公园", "南京"))
        self.assertEqual(_resolve_key("上海博物馆（东馆）", "上海"), "上海博物馆东馆")

    def test_disney_photo_reuses_confirmed_aliases_only(self):
        for name in ("上海迪士尼乐园", "上海迪士尼樂園", "迪士尼乐园", "上海迪士尼乐园（上海国际旅游度假区）"):
            self.assertEqual(_resolve_key(name, "上海市"), "上海迪士尼樂園")
        self.assertIsNone(_resolve_key("迪士尼小镇", "上海"))
        self.assertIsNone(_resolve_key("迪士尼乐园", "南京"))


if __name__ == "__main__":
    unittest.main()
