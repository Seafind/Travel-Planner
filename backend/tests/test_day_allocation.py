"""覆盖上海三日场景中的错分片区、超时和远处酒店回落。"""

import unittest
from unittest.mock import patch

from app.agents.attraction_agent import AttractionAgent
from app.agents.lodging_agent import LodgingAgent
from app.models.itinerary import AnalyzeRequest
from app.models.schemas import Hotel, Location
from app.services.day_allocation import allocate_days, visit_minutes
from app.services.itinerary_timeline import build_timeline
from app.services.trip_analysis import plan_blockers

from test_trip_hotels import make_attraction, make_plan, make_request


class DayAllocationTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("app.services.day_allocation.diverse_landmarks", return_value=[]))

    def test_grouping_keeps_two_ordinary_days_and_an_exclusive_park(self):
        plan = make_plan()
        plan.days[0].attractions = [
            make_attraction("上海博物馆", 121.475, 31.228),
            make_attraction("人民广场", 121.473, 31.230),
        ]
        plan.days[1].attractions = [
            make_attraction("上海迪士尼乐园", 121.660, 31.143),
            make_attraction("迪士尼小镇", 121.661, 31.140),
        ]
        plan.days[2].attractions = [
            make_attraction("东方明珠塔", 121.499, 31.240),
            make_attraction("上海中心大厦", 121.505, 31.233),
            make_attraction("陆家嘴中心绿地", 121.506, 31.238),
        ]
        with patch("app.services.day_allocation.amap_rest.around_search", return_value=[]):
            allocate_days(plan)
        self.assertEqual([[item.name for item in day.attractions] for day in plan.days], [
            ["上海博物馆", "人民广场"], ["上海迪士尼乐园"],
            ["东方明珠塔", "上海中心大厦", "陆家嘴中心绿地"],
        ])

    def test_only_explicitly_requested_out_of_area_sights_are_reported(self):
        for text, should_warn in (("", False), ("想去方塔园", True)):
            with self.subTest(requirement=text):
                plan = make_plan()
                plan.days = plan.days[:1]
                plan.days[0].attractions = [
                    make_attraction("人民广场", 121.473, 31.230),
                    make_attraction("外滩", 121.492, 31.239),
                    make_attraction("上海方塔园", 121.25, 31.01),
                ]
                request = make_request().model_copy(update={"free_text_input": text})
                with patch("app.services.day_allocation.amap_rest.around_search", return_value=[]):
                    allocate_days(plan, request)
                notes = [note for note in plan.requirement_notes if "方塔园" in note.requirement or "方塔园" in note.note]
                self.assertEqual(bool(notes), should_warn)
                if notes:
                    self.assertEqual(notes[0].status, "unmet")

    def test_sparse_ordinary_day_gets_verified_nearby_sights(self):
        plan = make_plan()
        plan.days = plan.days[:1]
        plan.days[0].attractions = [make_attraction("人民广场", 121.473, 31.230)]
        poi = dict(id="museum", name="上海博物馆", type="科教文化服务;博物馆",
                   address="", longitude=121.475, latitude=31.228)
        with patch("app.services.day_allocation.amap_rest.around_search", return_value=[poi]):
            allocate_days(plan)
        self.assertEqual([a.name for a in plan.days[0].attractions], ["人民广场", "上海博物馆"])

    def test_first_plan_prefers_landmarks_that_fit_the_yu_garden_route(self):
        plan = make_plan()
        plan.days = plan.days[:1]
        plan.days[0].attractions = [
            make_attraction("豫园", 121.492, 31.228),
            make_attraction("童涵春堂中药博物馆", 121.493, 31.227),
        ]
        pois = [
            dict(id="shop", name="旅行博物馆(豫园一店)", type="科教文化服务;博物馆",
                 longitude=121.493, latitude=31.229),
            dict(id="bund", name="外滩", type="风景名胜", longitude=121.492, latitude=31.239),
            dict(id="tower", name="东方明珠广播电视塔", type="风景名胜", longitude=121.499, latitude=31.240),
            dict(id="far", name="南京路步行街", type="风景名胜", longitude=121.390, latitude=31.230),
        ]
        with patch("app.services.day_allocation.amap_rest.around_search", return_value=pois):
            allocate_days(plan, make_request())
        names = [a.name for a in plan.days[0].attractions]
        self.assertIn("外滩", names)
        self.assertIn("东方明珠广播电视塔", names)
        self.assertNotIn("童涵春堂中药博物馆", names)
        self.assertNotIn("旅行博物馆(豫园一店)", names)
        self.assertNotIn("南京路步行街", names)

    def test_museum_cluster_leaves_specialty_venues_as_adjustment_options(self):
        plan = make_plan()
        plan.days = plan.days[:1]
        day = plan.days[0]
        day.attractions = []
        museums = [
            ("ShanghaiMuseum", "上海博物馆(人民广场馆)"),
            ("SportsMuseum", "上海体育博物馆"),
            ("LoveMuseum", "上海恋爱博物馆"),
            ("WatchMuseum", "上海手表博物馆"),
        ]
        for poi_id, name in museums:
            attraction = make_attraction(name, 121.475, 31.230)
            attraction.category = "展馆" if poi_id == "WatchMuseum" else "博物馆"
            attraction.poi_id = poi_id
            day.attractions.append(attraction)
        landmarks = [
            dict(id="Street", name="南京路步行街", type="风景名胜;步行街", longitude=121.481, latitude=31.235),
            dict(id="Park", name="人民公园", type="风景名胜;公园", longitude=121.475, latitude=31.234),
        ]
        with patch("app.services.day_allocation.diverse_landmarks", return_value=landmarks), \
             patch("app.services.day_allocation.amap_rest.around_search", return_value=[]):
            allocate_days(plan, make_request())

        self.assertEqual({item.poi_id for item in day.attractions},
                         {"ShanghaiMuseum", "SportsMuseum", "Street", "Park"})
        self.assertEqual(set(day.alternative_poi_ids), {"LoveMuseum", "WatchMuseum"})

        stops = [dict(name=item.name, poi_id=item.poi_id,
                      longitude=item.location.longitude, latitude=item.location.latitude)
                 for item in day.attractions]
        request = AnalyzeRequest(city=plan.city, date=day.date, start_location=stops[0], max_candidates=5,
                                 alternative_poi_ids=day.alternative_poi_ids)
        pois = {poi_id: dict(id=poi_id, name=name, type="科教文化服务;博物馆",
                             city="上海市", longitude=121.475, latitude=31.23)
                for poi_id, name in museums}
        with patch("app.agents.attraction_agent.diverse_landmarks", return_value=landmarks), \
             patch("app.agents.attraction_agent.amap_rest.around_search", return_value=[]), \
             patch("app.agents.attraction_agent.amap_rest.place_detail", side_effect=pois.get):
            stats = {"nearby_requests": 0, "detail_requests": 0}
            choices, _, error = AttractionAgent().alternatives(request, stops[-1], stops, False, stats)
        self.assertFalse(error)
        self.assertEqual({poi["id"] for poi in choices}, {"LoveMuseum", "WatchMuseum"})

    def test_full_day_replaces_generic_poi_with_known_landmark_before_filling(self):
        plan = make_plan()
        plan.days = plan.days[:1]
        day = plan.days[0]
        day.attractions = [
            make_attraction("上海博物馆(人民广场馆)", 121.475, 31.230),
            make_attraction("人民公园", 121.476, 31.233),
            make_attraction("本地小展馆", 121.477, 31.231),
            make_attraction("市区小广场", 121.478, 31.233),
        ]
        exact = dict(id="street", name="南京路步行街", type="风景名胜;步行街",
                     longitude=121.482, latitude=31.236)
        with patch("app.services.day_allocation.diverse_landmarks", return_value=[exact]), \
             patch("app.services.day_allocation.amap_rest.around_search", return_value=[]):
            allocate_days(plan, make_request())
        self.assertEqual(len(day.attractions), 4)
        self.assertIn("南京路步行街", [a.name for a in day.attractions])
        self.assertNotIn("本地小展馆", [a.name for a in day.attractions])

    def test_named_specialty_attraction_is_preserved(self):
        plan = make_plan()
        plan.days = plan.days[:1]
        plan.days[0].attractions = [
            make_attraction("豫园", 121.492, 31.228),
            make_attraction("童涵春堂中药博物馆", 121.493, 31.227),
        ]
        request = make_request().model_copy(update={"free_text_input": "想去童涵春堂中药博物馆"})
        poi = dict(id="bund", name="外滩", type="风景名胜", longitude=121.492, latitude=31.239)
        with patch("app.services.day_allocation.amap_rest.around_search", return_value=[poi]):
            allocate_days(plan, request)
        self.assertIn("童涵春堂中药博物馆", [a.name for a in plan.days[0].attractions])

    def test_theme_town_and_ordinary_park_dont_inherit_all_day_duration(self):
        self.assertEqual(visit_minutes("迪士尼小镇", "休闲街区", 420), 120)
        self.assertLessEqual(visit_minutes("北京天坛公园", "公园", 420), 150)
        self.assertEqual(visit_minutes("上海迪士尼乐园", "主题乐园", 480), 480)

    def test_ordinary_day_with_three_stops_can_add_more_if_the_afternoon_is_free(self):
        plan = make_plan()
        plan.days = plan.days[:1]
        plan.days[0].attractions = [
            make_attraction("豫园", 121.492, 31.228),
            make_attraction("外滩", 121.492, 31.239),
            make_attraction("南京路步行街", 121.485, 31.237),
        ]
        nearby = [dict(id="museum", name="上海博物馆(人民广场馆)", type="科教文化服务;博物馆",
                       address="", longitude=121.475, latitude=31.230),
                  dict(id="renovation", name="殡葬博物馆(装修中)", type="科教文化服务;博物馆",
                       address="", longitude=121.486, latitude=31.233),
                  dict(id="specialist", name="殡葬博物馆", type="科教文化服务;博物馆",
                       address="", longitude=121.486, latitude=31.233)]
        with patch("app.services.day_allocation.amap_rest.around_search", return_value=nearby):
            allocate_days(plan, make_request())
        self.assertEqual(len(plan.days[0].attractions), 4)
        self.assertEqual(plan.days[0].attractions[-1].poi_id, "museum")

    def test_dinner_is_before_the_final_hotel_leg(self):
        class Route:
            def leg(self, *_):
                return {"status": "verified", "duration_seconds": 120, "mode": "walk"}

        sight = {"id": "s", "name": "南京路步行街", "longitude": 121.48, "latitude": 31.23,
                 "visit_duration": 90}
        hotel = {"id": "h", "name": "酒店", "kind": "hotel", "longitude": 121.481, "latitude": 31.23}
        ctx = {"start_node": sight, "start_from_first_stop": True, "start_minutes": 13 * 60 + 51,
               "route_agent": Route(), "meals": [{"type": "dinner"}],
               "weather_hours": [], "threshold": 60}
        timeline = build_timeline(ctx, [sight, hotel])
        dinner = timeline["meal_breaks"][0]
        self.assertEqual((dinner["start"], dinner["end"], dinner["after_stop_id"]), ("17:30", "18:30", "s"))
        self.assertEqual(timeline["stops"][-1]["arrive"], "18:32")

    def test_hotel_prefers_near_final_next_start_over_a_prior_city_hotel(self):
        plan = make_plan()
        plan.days = plan.days[:2]
        plan.days[1].attractions = [make_attraction("上海迪士尼乐园", 121.66, 31.143)]
        plan.days[0].hotel = Hotel(name="人民广场酒店", location=Location(longitude=121.475, latitude=31.230))
        resort = Hotel(name="迪士尼附近酒店", location=Location(longitude=121.679, latitude=31.143))
        with patch.object(LodgingAgent, "_nearby_hotel_candidates", return_value=[resort]):
            LodgingAgent().assign(plan, make_request())
        self.assertEqual(plan.days[0].hotel.name, resort.name)

    def test_meals_interrupt_a_long_visit_and_midnight_is_a_conflict(self):
        class Route:
            def leg(self, *_):
                return {"status": "verified", "duration_seconds": 1800, "mode": "walk"}

        park = {"id": "park", "name": "上海迪士尼乐园", "category": "主题乐园",
                "longitude": 121.66, "latitude": 31.143, "visit_duration": 480}
        hotel = {"id": "hotel", "name": "酒店", "kind": "hotel", "longitude": 121.67, "latitude": 31.14}
        ctx = {"start_node": park, "start_from_first_stop": True, "start_minutes": 9 * 60,
               "route_agent": Route(), "meals": [{"type": "lunch"}, {"type": "dinner"}],
               "weather_hours": [], "threshold": 60}
        timeline = build_timeline(ctx, [park, hotel])
        self.assertEqual([(meal["label"], meal["start"]) for meal in timeline["meal_breaks"]],
                         [("午餐", "11:30"), ("晚餐", "17:30")])
        self.assertEqual(timeline["stops"][-1]["arrive"], "19:15")
        self.assertFalse(plan_blockers(timeline))
        late = build_timeline({**ctx, "start_minutes": 19 * 60}, [park, hotel])
        self.assertTrue(late["stops"][-1]["arrive"].startswith("次日 "))
        self.assertTrue(any(issue["code"] == "overnight" for issue in late["issues"]))
        self.assertTrue(plan_blockers(late))
