"""LLM服务模块"""

import os

from hello_agents import HelloAgentsLLM

# 全局LLM实例
_llm_instance = None


def get_llm() -> HelloAgentsLLM:
    """
    获取LLM实例(单例模式)
    
    Returns:
        HelloAgentsLLM实例
    """
    global _llm_instance
    
    if _llm_instance is None:
        key = os.getenv("LLM_API_KEY")
        url = os.getenv("LLM_BASE_URL")
        if key and url:
            # 使用同一套配置的地址和令牌，避免宿主机的其他模型令牌覆盖课程配置。
            _llm_instance = HelloAgentsLLM(provider="custom", api_key=key, base_url=url)
        else:
            _llm_instance = HelloAgentsLLM()

        print(f"✅ LLM服务初始化成功")
        print(f"   提供商: {_llm_instance.provider}")
        print(f"   模型: {_llm_instance.model}")
    
    return _llm_instance


class TripPlanningLLM(HelloAgentsLLM):
    """生成接口控制每轮等待，避免 SDK 重试把一次生成拖到前端超时。"""

    def _create_client(self):
        return super()._create_client().with_options(max_retries=0)


def get_trip_planning_llm() -> HelloAgentsLLM:
    llm = get_llm()
    return TripPlanningLLM(
        model=llm.model,
        provider=llm.provider,
        api_key=llm.api_key,
        base_url=llm.base_url,
        temperature=llm.temperature,
        timeout=llm.timeout,
    )


def reset_llm():
    """重置LLM实例(用于测试或重新配置)"""
    global _llm_instance
    _llm_instance = None

