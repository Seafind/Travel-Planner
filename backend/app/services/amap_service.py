"""高德地图MCP服务封装"""

from typing import List, Dict, Any, Optional
from hello_agents.tools import MCPTool
from ..config import get_settings
from ..models.schemas import Location, POIInfo

# 全局MCP工具实例
_amap_mcp_tool = None


def get_amap_mcp_tool() -> MCPTool:
    """
    获取高德地图MCP工具实例(单例模式)
    
    Returns:
        MCPTool实例
    """
    global _amap_mcp_tool
    
    if _amap_mcp_tool is None:
        settings = get_settings()
        
        if not settings.amap_api_key:
            raise ValueError("高德地图API Key未配置,请在.env文件中设置AMAP_API_KEY")
        
        # 创建MCP工具
        _amap_mcp_tool = MCPTool(
            name="amap",
            description="高德地图服务，支持 POI 搜索与路线规划",
            server_command=["uvx", "amap-mcp-server"],
            env={"AMAP_MAPS_API_KEY": settings.amap_api_key},
            auto_expand=True  # 自动展开为独立工具
        )
        
        print(f"✅ 高德地图MCP工具初始化成功")
        print(f"   工具数量: {len(_amap_mcp_tool._available_tools)}")
        
        # 打印可用工具列表
        if _amap_mcp_tool._available_tools:
            print("   可用工具:")
            for tool in _amap_mcp_tool._available_tools[:5]:  # 只打印前5个
                print(f"     - {tool.get('name', 'unknown')}")
            if len(_amap_mcp_tool._available_tools) > 5:
                print(f"     ... 还有 {len(_amap_mcp_tool._available_tools) - 5} 个工具")
    
    return _amap_mcp_tool


class AmapService:
    """高德地图服务封装类"""

    def __init__(self):
        """初始化服务（MCP 工具在首次需要时惰性启动）"""
        self._mcp_tool = None

    @property
    def mcp_tool(self):
        if self._mcp_tool is None:
            self._mcp_tool = get_amap_mcp_tool()
        return self._mcp_tool

    def search_poi(self, keywords: str, city: str, citylimit: bool = True) -> List[POIInfo]:
        """
        搜索POI
        
        Args:
            keywords: 搜索关键词
            city: 城市
            citylimit: 是否限制在城市范围内
            
        Returns:
            POI信息列表
        """
        try:
            # 调用MCP工具
            result = self.mcp_tool.run({
                "action": "call_tool",
                "tool_name": "maps_text_search",
                "arguments": {
                    "keywords": keywords,
                    "city": city,
                    "citylimit": str(citylimit).lower()
                }
            })
            
            # 解析结果
            # 注意: MCP工具返回的是字符串,需要解析
            # 这里简化处理,实际应该解析JSON
            print(f"POI搜索结果: {result[:200]}...")  # 打印前200字符
            
            # TODO: 解析实际的POI数据
            return []
            
        except Exception as e:
            print(f"❌ POI搜索失败: {str(e)}")
            return []
    
    def plan_route(
        self,
        origin_address: str,
        destination_address: str,
        origin_city: Optional[str] = None,
        destination_city: Optional[str] = None,
        route_type: str = "walking"
    ) -> Dict[str, Any]:
        """
        规划路线（步行与公交走路径规划 REST 接口，地址先经地理编码转为坐标）

        Args:
            origin_address: 起点地址
            destination_address: 终点地址
            origin_city: 起点城市
            destination_city: 终点城市
            route_type: 路线类型 (walking/driving/transit)

        Returns:
            路线信息
        """
        try:
            from datetime import date, datetime
            from . import amap_rest

            if route_type not in ("walking", "walk", "transit", "bus"):
                print(f"⚠️  暂不支持路线类型: {route_type}")
                return {}

            origin_geo = amap_rest.geocode(origin_address, origin_city)
            destination_geo = amap_rest.geocode(destination_address, destination_city)
            if not origin_geo or not destination_geo:
                print("❌ 路线规划失败: 起点或终点无法定位")
                return {}

            origin_coord = (origin_geo["longitude"], origin_geo["latitude"])
            dest_coord = (destination_geo["longitude"], destination_geo["latitude"])
            city = origin_city or destination_city or "上海"

            if route_type in ("walking", "walk"):
                route = amap_rest.walking_route(origin_coord, dest_coord)
            else:
                route = amap_rest.transit_route(
                    origin_coord,
                    dest_coord,
                    city,
                    date.today().isoformat(),
                    datetime.now().strftime("%H:%M"),
                )

            if route.get("duration_seconds") is None:
                print(f"❌ 路线规划失败: {route.get('status_reason')}")
                return {}

            return {
                "distance": route.get("distance_meters") or 0,
                "duration": route["duration_seconds"],
                "route_type": route_type,
                "description": route.get("line_summary") or "",
                "mode": route.get("mode"),
                "distance_meters": route.get("distance_meters"),
                "duration_seconds": route["duration_seconds"],
                "walking_distance_meters": route.get("walking_distance_meters"),
                "transfers": route.get("transfers"),
                "status": route.get("status"),
                "query_time": route.get("query_time"),
                "geometry": route.get("polylines"),
                "steps": [
                    {
                        "instruction": s.get("instruction"),
                        "distance_meters": s.get("distance_meters"),
                        "duration_seconds": s.get("duration_seconds"),
                    }
                    for s in route.get("steps", [])
                ],
                "amap_uri": amap_rest.build_route_uri(
                    origin_address,
                    origin_coord,
                    destination_address,
                    dest_coord,
                    route.get("mode", "walk"),
                ),
            }

        except Exception as e:
            print(f"❌ 路线规划失败: {str(e)}")
            return {}
    
    def geocode(self, address: str, city: Optional[str] = None) -> Optional[Location]:
        """
        地理编码(地址转坐标)

        Args:
            address: 地址
            city: 城市

        Returns:
            经纬度坐标
        """
        try:
            arguments = {"address": address}
            if city:
                arguments["city"] = city

            result = self.mcp_tool.run({
                "action": "call_tool",
                "tool_name": "maps_geo",
                "arguments": arguments
            })

            print(f"地理编码结果: {result[:200]}...")

            # TODO: 解析实际的坐标数据
            return None

        except Exception as e:
            print(f"❌ 地理编码失败: {str(e)}")
            return None

    def get_poi_detail(self, poi_id: str) -> Dict[str, Any]:
        """
        获取POI详情

        Args:
            poi_id: POI ID

        Returns:
            POI详情信息
        """
        try:
            result = self.mcp_tool.run({
                "action": "call_tool",
                "tool_name": "maps_search_detail",
                "arguments": {
                    "id": poi_id
                }
            })

            print(f"POI详情结果: {result[:200]}...")

            # 解析结果并提取图片
            import json
            import re

            # 尝试从结果中提取JSON
            json_match = re.search(r'\{.*\}', result, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                return data

            return {"raw": result}

        except Exception as e:
            print(f"❌ 获取POI详情失败: {str(e)}")
            return {}


# 创建全局服务实例
_amap_service = None


def get_amap_service() -> AmapService:
    """获取高德地图服务实例(单例模式)"""
    global _amap_service
    
    if _amap_service is None:
        _amap_service = AmapService()
    
    return _amap_service

