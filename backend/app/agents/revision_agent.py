"""调整智能体把自然语言转换为当日受限操作。"""

import json
import re
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, ValidationError, field_validator

from ..models.itinerary import AnalyzeRequest
from ..services.llm_service import get_llm


class RevisionProviderError(RuntimeError):
    """当前无法用配置的模型解析需求。"""


class Edit(BaseModel):
    action: Literal["start_time", "transport", "skip", "move_before", "add", "replace", "indoor", "clarify"]
    target_id: str = Field(default="", max_length=100)
    before_id: str = Field(default="", max_length=100)
    value: str = Field(default="", max_length=100)
    earliest_visit: str = Field(default="", max_length=5)

    @field_validator("target_id", "before_id", "value", "earliest_visit", mode="before")
    @classmethod
    def normalize_optional_fields(cls, value):
        return "" if value is None else value


def interpret_revision(request: AnalyzeRequest, instruction: str) -> Edit:
    context = {
        "city": request.city,
        "date": request.date,
        "day_number": request.day_number,
        "start_time": request.start_time,
        "transport": request.transport,
        "attractions": [
            {"id": stop.id, "name": stop.name, "locked": stop.reservation is not None}
            for stop in request.stops if stop.kind == "attraction"
        ],
        "instruction": instruction,
    }
    system_prompt = (
        "将用户对所选日期行程的一条需求转换为一个 JSON 对象，使用 action、target_id、before_id、value 字段。"
        "支持 start_time（value 为 HH:MM）、transport（transit/walk/taxi/drive/bicycle）、"
        "skip（target_id）、move_before（target_id, before_id）、replace（target_id，value 为用户明确指定的新景点全名）、"
        "indoor（target_id，换为附近室内备选）、add（value 为新增景点名称，before_id 可选，"
        "省略 before_id 时放在当天最后一个景点之后、入住前）。已有景点引用输入中的 ID；"
        "新增地点由高德检索，直接用用户给的名称。"
        "新增时可用 earliest_visit 指定最早游览时刻，晚上默认 18:00。"
        "例：晚上新增游玩外滩，返回 action=add、value=外滩、earliest_visit=18:00。"
        "不能修改或跳过已锁定景点，不能修改其他日期、酒店、餐饮、预算或预约。"
        "如用户说预约照旧、保持预约或不改预约，这是保持原约束，不构成额外修改。"
        "date 和 day_number 表示已选日期和行程中的第几天；提到该日期或序号就是调整这一天。"
        "可将清楚的中文钟点转为 24 小时制，例如十点半为 10:30，下午三点为 15:00。"
        "例如「下午三点出发，预约必须保留」应输出 action=start_time、value=15:00。"
        "省略无关字段或将其设为 null。"
        "遇到多项修改、模糊目标、相对时间、未支持的需求或与当前日期不一致时使用 clarify，value 用中文指出应补充什么。"
        "遇到明确的约束无法用单一动作表达时，返回 clarify，不可私自忽略约束。只输出 JSON。"
    )
    try:
        llm = get_llm()
        options = {"extra_body": {"thinking": {"type": "disabled"}}} if urlparse(llm.base_url).hostname == "chat.ecnu.edu.cn" else {}
        raw = llm.invoke(
            [{"role": "system", "content": system_prompt},
             {"role": "user", "content": json.dumps(context, ensure_ascii=False)}],
            temperature=0,
            max_tokens=1024,
            **options,
        )
    except Exception as exc:
        if getattr(exc.__context__, "status_code", None) in {401, 403}:
            raise RevisionProviderError("行程解析模型拒绝了当前凭据，请检查后端 ChatECNU 配置。") from exc
        raise RevisionProviderError("暂时无法连接行程解析模型，请稍后重试。") from exc
    try:
        clean = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw.strip(), flags=re.IGNORECASE)
        return Edit.model_validate_json(clean)
    except (AttributeError, ValidationError) as exc:
        raise RevisionProviderError("模型未返回可核验的调整指令，请换一种方式描述。") from exc
