import unittest
from unittest.mock import patch

from app.agents.trip_planner_agent import MultiAgentTripPlanner
from app.services.poi_identity import is_destination, planning_sight_name, resolve_sight, same_visit
from app.services.day_allocation import visit_minutes
from test_trip_hotels import make_attraction, make_plan, make_request


def poi(name, id_, category="风景名胜", longitude=121.475, parent_id=""):
    return dict(name=name, id=id_, type=category, longitude=longitude, latitude=31.23,
                address="", parent_id=parent_id)


class PoiIdentityTests(unittest.TestCase):
    def test_landmark_wins_over_a_same_named_road_or_hotspot(self):
        categories = {"南京路步行街": "购物服务", "外滩": "风景名胜",
                      "人民广场": "风景名胜", "静安寺": "风景名胜"}
        for name, category in categories.items():
            with self.subTest(name=name):
                entities = [poi(name, "road", "地名地址信息;交通地名;道路名"),
                            poi(name, "destination", category)]
                self.assertEqual(resolve_sight(name, "上海", entities)["id"], "destination")

    def test_draft_excludes_a_mall_theme_experience_unless_named(self):
        name = "上海恐龙之谷"
        venue = {**poi(name, "Dinosaur", parent_id="mall"), "keytag": "主题公园"}
        planner = object.__new__(MultiAgentTripPlanner)
        for text in ("", f"想去{name}"):
            with self.subTest(text=text):
                plan = make_plan()
                plan.days = plan.days[:1]
                plan.days[0].attractions = [make_attraction(name, 121.475, 31.23)]
                request = make_request().model_copy(update={"free_text_input": text})
                with patch("app.agents.trip_planner_agent.amap_rest.place_text", return_value=[venue]):
                    planner._verify_places(plan, request)
                self.assertEqual(bool(plan.days[0].attractions), bool(text))

    def test_closure_notice_disqualifies_even_a_matching_poi_id(self):
        name = "殡葬博物馆(装修中)"
        self.assertIsNone(resolve_sight(name, "上海", [poi(name, "closed")], poi_id="closed"))
        entrance = {**poi("美术馆", "closed"), "keytag": "暂停开放"}
        self.assertIsNone(resolve_sight("美术馆", "上海", [entrance]))

    def test_museum_branch_is_selected_by_day_route_but_not_for_an_ambiguous_named_edit(self):
        branches = [poi("上海博物馆(东馆)", "east", "博物馆", 121.538),
                    poi("上海博物馆(人民广场馆)", "square", "博物馆", 121.475, "square-poi")]
        self.assertIsNone(resolve_sight("上海博物馆", "上海", branches))
        route = [poi("人民广场", "square-poi")]
        self.assertEqual(resolve_sight("上海博物馆", "上海", branches, nearby=route)["id"], "square")

    def test_all_day_disney_draft_is_located_at_the_park_instead_of_the_resort(self):
        resort = "上海迪士尼度假区"
        park = "上海迪士尼乐园"
        self.assertEqual(planning_sight_name(resort, "景区", "只去小镇吃饭", "上海"), resort)
        draft = make_plan()
        draft.days = draft.days[:1]
        attraction = make_attraction(resort, 121.66, 31.14)
        attraction.description = "全天畅玩主题乐园"
        draft.days[0].attractions = [attraction]
        planner = object.__new__(MultiAgentTripPlanner)
        with patch("app.agents.trip_planner_agent.amap_rest.place_text",
                   return_value=[poi(park, "park")]) as search:
            planner._verify_places(draft, make_request())
        search.assert_called_once_with(park, "上海", limit=10)
        actual = draft.days[0].attractions[0]
        self.assertEqual(actual.name, park)
        self.assertGreaterEqual(visit_minutes(actual.name, actual.category, actual.visit_duration), 360)

    def test_internal_history_museum_stops_collect_under_main_venue(self):
        museum = "上海市历史博物馆"
        fragments = ["上海市历史博物馆东楼-屋顶花园", "历史博物馆西区展馆", "上海市历史博物馆游客中心"]
        plan = make_plan()
        plan.days = plan.days[:1]
        plan.days[0].attractions = [make_attraction(name, 121.475, 31.23)
                                   for name in ["上海博物馆(人民广场馆)", *fragments]]
        records = {
            museum: [poi(museum, "history", "博物馆")],
            "上海博物馆(人民广场馆)": [poi("上海博物馆(人民广场馆)", "shanghai", "博物馆")],
        }
        planner = object.__new__(MultiAgentTripPlanner)
        with patch("app.agents.trip_planner_agent.amap_rest.place_text",
                   side_effect=lambda name, *_args, **_kw: records[name]):
            planner._verify_places(plan, make_request())
        self.assertEqual([item.poi_id for item in plan.days[0].attractions], ["shanghai", "history"])
        for name in fragments:
            self.assertIsNone(resolve_sight(name, "上海", [poi(name, "internal")]))

    def test_gallery_and_sightseeing_vehicle_are_not_independent_visits(self):
        self.assertFalse(is_destination(poi("上海体育博物馆陈列室", "gallery", "风景名胜")))
        self.assertFalse(is_destination(poi("南京东路观光车", "ride", "风景名胜")))
        self.assertTrue(same_visit("上海体育博物馆陈列室", "上海体育博物馆", "上海"))
        self.assertFalse(same_visit("上海博物馆(东馆)", "上海博物馆(人民广场馆)", "上海"))

    def test_unlocated_candidate_is_only_reported_when_requested(self):
        for text, should_warn in (("", False), ("想去方塔园", True)):
            with self.subTest(requirement=text):
                plan = make_plan()
                plan.days = plan.days[:1]
                plan.days[0].attractions = [make_attraction("上海方塔园", 121.25, 31.01)]
                request = make_request().model_copy(update={"free_text_input": text})
                planner = object.__new__(MultiAgentTripPlanner)
                with patch("app.agents.trip_planner_agent.amap_rest.place_text", return_value=[]):
                    planner._verify_places(plan, request)
                self.assertEqual(bool(plan.requirement_notes), should_warn)

    def test_generation_removes_yu_garden_child_without_removing_an_independent_museum(self):
        records = {
            "豫园": [poi("上海豫园", "garden")],
            "豫园快楼": [poi("豫园-快楼", "tower", parent_id="garden")],
            "人民广场": [poi("上海人民广场", "square")],
            "上海博物馆": [poi("上海博物馆(人民广场馆)", "museum", "博物馆", parent_id="square")],
        }
        plan = make_plan()
        plan.days[0].attractions = [make_attraction(name, 121.475, 31.23) for name in records]
        for day in plan.days[1:]:
            day.attractions.clear()
        planner = object.__new__(MultiAgentTripPlanner)
        with patch("app.agents.trip_planner_agent.amap_rest.place_text", side_effect=lambda name, *_args, **_kw: records[name]):
            planner._verify_places(plan, make_request())
        self.assertEqual([item.poi_id for item in plan.days[0].attractions], ["garden", "square", "museum"])
        self.assertFalse(plan.requirement_notes)
