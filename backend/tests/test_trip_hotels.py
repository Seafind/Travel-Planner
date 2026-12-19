import unittest
from unittest.mock import patch

from app.agents import lodging_agent as agent_mod
from app.agents.trip_planner_agent import MultiAgentTripPlanner
from app.agents.lodging_agent import (
    LodgingAgent,
    _collect_hotel_candidates,
    _hotel_from_poi,
    _hotel_tier,
    _is_lodging_poi,
    _is_placeholder_hotel_name,
    _preferred_hotel_tiers,
)
from app.models.itinerary import StartLocationInput
from app.models.schemas import (
    Attraction,
    DayPlan,
    Hotel,
    Location,
    RequirementNote,
    TripPlan,
    TripRequest,
)


def make_request(days: int = 3) -> TripRequest:
    return TripRequest(
        city="上海",
        start_date="2026-12-20",
        end_date="2026-12-22",
        travel_days=days,
        transportation="公共交通",
        accommodation="经济型酒店",
    )


def make_attraction(name: str, lng: float, lat: float) -> Attraction:
    return Attraction(
        name=name,
        address="",
        location=Location(longitude=lng, latitude=lat),
        visit_duration=90,
        description="",
        category="景点",
    )


def make_plan() -> TripPlan:
    days = [
        DayPlan(
            date="2026-12-20",
            day_index=0,
            description="第一天",
            transportation="公共交通",
            accommodation="经济型酒店",
            attractions=[make_attraction("外滩", 121.49, 31.24)],
        ),
        DayPlan(
            date="2026-12-21",
            day_index=1,
            description="第二天",
            transportation="公共交通",
            accommodation="经济型酒店",
            attractions=[make_attraction("上海豫园", 121.492, 31.227)],
        ),
        DayPlan(
            date="2026-12-22",
            day_index=2,
            description="第三天",
            transportation="公共交通",
            accommodation="经济型酒店",
            attractions=[make_attraction("上海迪士尼乐园", 121.658, 31.143)],
        ),
    ]
    return TripPlan(
        city="上海",
        start_date="2026-12-20",
        end_date="2026-12-22",
        days=days,
        weather_info=[],
        overall_suggestions="1. 按天气准备衣物。",
    )


class LodgingPoiTests(unittest.TestCase):
    def test_real_lodging_names_pass(self):
        self.assertFalse(_is_placeholder_hotel_name("梦安庭MENG AN TING HOTEL酒店(上海国际旅游度假区店)"))
        self.assertFalse(_is_placeholder_hotel_name("和平饭店"))
        self.assertTrue(_is_placeholder_hotel_name("迪士尼周边经济型酒店（建议预订）"))
        self.assertTrue(_is_placeholder_hotel_name("外滩片区住宿首选"))

    def test_type_and_name_filter(self):
        self.assertTrue(_is_lodging_poi({
            "name": "和平饭店", "typecode": "100102|050000",
            "type": "住宿服务;宾馆酒店;五星级宾馆|餐饮服务;餐饮相关场所;餐饮相关",
        }))
        self.assertTrue(_is_lodging_poi({
            "name": "朱家角青园小隐花园河畔民宿", "typecode": "100000",
            "type": "住宿服务;住宿服务相关;住宿服务相关",
        }))
        self.assertFalse(_is_lodging_poi({
            "name": "南里山房·上海菜·淮扬菜(迪士尼小镇店)", "typecode": "100000",
            "type": "住宿服务;住宿服务相关;住宿服务相关",
        }))
        self.assertFalse(_is_lodging_poi({
            "name": "玩具总动员酒店大堂", "typecode": "100100",
            "type": "住宿服务;宾馆酒店;宾馆酒店",
        }))
        self.assertFalse(_is_lodging_poi({
            "name": "和平饭店-商务中心", "typecode": "100100",
            "type": "住宿服务;宾馆酒店;宾馆酒店",
        }))


class HotelTierTests(unittest.TestCase):
    def poi(self, name, keytag, typecode="100100", cost="", rating="4.5"):
        return {
            "name": name, "keytag": keytag, "typecode": typecode,
            "type": "住宿服务;宾馆酒店;宾馆酒店", "address": "",
            "longitude": 121.47, "latitude": 31.23, "cost": cost, "rating": rating,
        }

    def test_tier_and_reference_price(self):
        self.assertEqual(_hotel_tier(self.poi("上海邻家美利亚酒店", "豪华型")), "豪华型")
        luxury = _hotel_from_poi(self.poi("上海邻家美利亚酒店", "豪华型"), "经济型酒店")
        self.assertEqual(luxury.type, "豪华型")
        self.assertEqual(luxury.price_range, "约 ¥900 以上/晚")
        self.assertEqual(luxury.estimated_cost, 1200)
        economy = _hotel_from_poi(self.poi("汉庭酒店(上海外滩店)", "经济型"), "经济型酒店")
        self.assertEqual(economy.type, "经济型")
        self.assertEqual(economy.price_range, "约 ¥150-300/晚")
        self.assertEqual(economy.rating, "4.5")
        # 高德给出 cost 时优先用真实参考价
        priced = _hotel_from_poi(self.poi("某民宿", "民宿", cost="328.00"), "民宿")
        self.assertIn("328", priced.price_range)
        self.assertEqual(priced.estimated_cost, 328)

    def test_preferred_tier_filters_candidates(self):
        pois = [
            self.poi("上海迪士尼乐园酒店", "豪华型"),
            self.poi("汉庭酒店(上海外滩店)", "经济型"),
            self.poi("全季酒店(人民广场店)", "舒适型"),
        ]
        result = _collect_hotel_candidates(pois, "经济型酒店")
        self.assertEqual([h.type for h in result], ["经济型", "舒适型"])
        self.assertTrue(all("价格待确认" not in h.price_range for h in result))
        self.assertEqual(_preferred_hotel_tiers("民宿"), ("民宿", "舒适型"))
        self.assertEqual([h.type for h in _collect_hotel_candidates(pois, "民宿")], ["舒适型"])

    def test_nearby_candidates_keep_only_preferred_tier(self):
        planner = LodgingAgent()
        agent_mod._NEARBY_HOTEL_CACHE.clear()
        mixed = [
            self.poi("上海迪士尼乐园酒店", "豪华型"),
            self.poi("汉庭酒店(上海外滩店)", "经济型"),
            self.poi("全季酒店(人民广场店)", "舒适型"),
        ]
        with patch("app.agents.lodging_agent.amap_rest.around_search", return_value=mixed):
            result = planner._nearby_hotel_candidates((121.47, 31.23), make_request())
        self.assertEqual({h.type for h in result}, {"经济型", "舒适型"})
        self.assertTrue(all(h.price_range for h in result))

    def test_start_location_has_category(self):
        self.assertEqual(StartLocationInput(name="X").category, "")
        self.assertEqual(StartLocationInput(name="X", category="前一晚酒店").category, "前一晚酒店")


class DayAlignmentTests(unittest.TestCase):
    def setUp(self):
        self.planner = object.__new__(MultiAgentTripPlanner)

    def test_missing_last_day_is_added(self):
        plan = make_plan()
        plan.days = plan.days[:2]  # 模型只给两天，倒数第二天会被误当成最后一天
        self.planner._align_days_to_request(plan, make_request(3))
        self.assertEqual(len(plan.days), 3)
        self.assertEqual([d.date for d in plan.days], ["2026-12-20", "2026-12-21", "2026-12-22"])
        self.assertEqual([d.day_index for d in plan.days], [0, 1, 2])
        self.assertEqual(plan.end_date, "2026-12-22")

    def test_sync_night_hotels_fills_missing_day(self):
        plan = make_plan()
        plan.days[0].hotel = Hotel(
            name="汉庭酒店(上海外滩店)",
            location=Location(longitude=121.48, latitude=31.24),
            type="经济型",
        )
        plan.days[1].hotel = None
        LodgingAgent()._sync_night_hotels(plan)
        self.assertEqual(plan.days[1].hotel.name, "汉庭酒店(上海外滩店)")
        self.assertEqual(plan.days[1].hotel.location.longitude, 121.48)
        self.assertEqual(plan.days[2].hotel.name, "汉庭酒店(上海外滩店)")

    def test_extra_days_are_merged(self):
        plan = make_plan()
        plan.days.append(DayPlan(
            date="2026-12-23", day_index=3, description="多余",
            transportation="公共交通", accommodation="经济型酒店",
            attractions=[make_attraction("静安寺", 121.445, 31.223)],
        ))
        self.planner._align_days_to_request(plan, make_request(3))
        self.assertEqual(len(plan.days), 3)
        self.assertIn("静安寺", [a.name for a in plan.days[-1].attractions])


class NightHotelTests(unittest.TestCase):
    def setUp(self):
        self.planner = LodgingAgent()
        self.plan = make_plan()
        self.request = make_request()
        self.fallback = [Hotel(
            name="上海尔谊宾馆(一大会址·新天地站店)",
            address="",
            location=Location(longitude=121.472, latitude=31.212),
        ), Hotel(
            name="川沙乐园酒店",
            location=Location(longitude=121.669, latitude=31.143),
        )]

    def test_requirement_uses_final_hotel_and_next_day_first_sight(self):
        self.plan.days[0].attractions = self.plan.days[2].attractions
        self.plan.days[0].hotel = self.fallback[0]
        requirement = RequirementNote(
            requirement="第一晚酒店靠近次日首个景点",
            status="unmet",
            note="迪士尼和市中心距离较远。",
        )
        tier = RequirementNote(requirement="第一晚住经济型酒店", status="partial")
        self.plan.requirement_notes = [requirement, tier]
        self.planner.verify_proximity_requirements(self.plan)
        self.assertEqual(requirement.status, "met")
        self.assertIn("上海豫园", requirement.note)
        self.assertNotIn("迪士尼", requirement.note)
        self.assertEqual(tier.status, "partial")

        self.plan.days[0].hotel = self.fallback[1]
        self.planner.verify_proximity_requirements(self.plan)
        self.assertEqual(requirement.status, "unmet")

    def test_penultimate_day_always_has_hotel(self):
        with patch.object(LodgingAgent, "_nearby_hotel_candidates", return_value=[]), \
             patch.object(LodgingAgent, "_city_hotel_candidates", return_value=self.fallback):
            self.planner._assign_night_hotels(self.plan, self.request)
        self.assertTrue(all(d.hotel and d.hotel.name for d in self.plan.days))
        self.assertIn("方便次日", self.plan.days[1].description)
        self.assertIn("距次日首站", self.plan.days[1].hotel.distance)

    def test_next_day_without_attractions_still_uses_next_hotel(self):
        self.plan.days[2].attractions = []
        self.plan.days[2].hotel = Hotel(
            name="上海迪士尼乐园酒店",
            location=Location(longitude=121.66, latitude=31.145),
        )
        with patch.object(LodgingAgent, "_nearby_hotel_candidates", return_value=[]) as nearby, \
             patch.object(LodgingAgent, "_city_hotel_candidates", return_value=self.fallback):
            self.planner._assign_night_hotels(self.plan, self.request)
        self.assertIn("方便次日", self.plan.days[1].description)
        self.assertIsNotNone(nearby.call_args_list[1].args[0])

    def test_empty_last_day_does_not_turn_penultimate_into_last(self):
        self.plan.days[2].attractions = []
        with patch.object(LodgingAgent, "_nearby_hotel_candidates", return_value=[]), \
             patch.object(LodgingAgent, "_city_hotel_candidates", return_value=self.fallback):
            self.planner._assign_night_hotels(self.plan, self.request)
        self.assertIn("方便次日", self.plan.days[1].description)
        self.assertTrue(all(d.hotel and d.hotel.name for d in self.plan.days))
        # 最后一天的酒店不应继承候选池里“距次日首站”的旧说明
        self.assertNotIn("距次日首站", self.plan.days[2].hotel.distance)

    def test_nearby_search_filters_poi_and_does_not_cache_empty(self):
        agent_mod._NEARBY_HOTEL_CACHE.clear()
        mixed = [
            {"name": "南里山房·上海菜·淮扬菜(迪士尼小镇店)", "typecode": "100000",
             "type": "住宿服务;住宿服务相关;住宿服务相关", "address": "", "longitude": 121.65, "latitude": 31.14},
            {"name": "朱家角青园小隐花园河畔民宿", "typecode": "100000",
             "type": "住宿服务;住宿服务相关;住宿服务相关", "address": "", "longitude": 121.05, "latitude": 31.11},
        ]
        with patch("app.agents.lodging_agent.amap_rest.around_search", return_value=mixed) as around:
            result = self.planner._nearby_hotel_candidates((121.05, 31.11), self.request)
        self.assertEqual([h.name for h in result], ["朱家角青园小隐花园河畔民宿"])
        self.assertEqual(around.call_args.kwargs["types"], "100000")
        self.assertEqual(len(agent_mod._NEARBY_HOTEL_CACHE), 1)

        agent_mod._NEARBY_HOTEL_CACHE.clear()
        with patch("app.agents.lodging_agent.amap_rest.around_search", return_value=[]):
            self.assertEqual(self.planner._nearby_hotel_candidates((121.06, 31.12), self.request), [])
        self.assertEqual(agent_mod._NEARBY_HOTEL_CACHE, {})


if __name__ == "__main__":
    unittest.main()
