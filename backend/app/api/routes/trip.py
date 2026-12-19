"""旅行规划 API 路由。"""

from collections import OrderedDict
from threading import Lock
from time import perf_counter
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response

from ...agents.trip_planner_agent import PlanningError, PlanningStageTimeout, get_trip_planner_agent, planning_stage
from ...models.schemas import TripRequest, TripPlanResponse
from ...services.planning_progress import PlanningStep

router = APIRouter(prefix="/trip", tags=["旅行规划"])
_generation_lock = Lock()
_progress_lock = Lock()
_progress: OrderedDict[UUID, PlanningStep] = OrderedDict()


@router.get("/plan/progress/{request_id}", summary="行程生成进度")
def plan_progress(request_id: UUID, response: Response):
    response.headers["Cache-Control"] = "no-store"
    with _progress_lock:
        return {"step": _progress.get(request_id)}


@router.post("/plan", response_model=TripPlanResponse, summary="生成旅行计划")
def plan_trip(request: TripRequest, request_id: UUID | None = None):
    def report(step: PlanningStep) -> None:
        if request_id is None:
            return
        with _progress_lock:
            _progress[request_id] = step
            _progress.move_to_end(request_id)
            if len(_progress) > 256:
                _progress.popitem(last=False)

    started = perf_counter()
    planner_locked = False
    report(PlanningStep.CONDITIONS)
    try:
        planner_locked = _generation_lock.acquire(blocking=False)
        if not planner_locked:
            raise HTTPException(status_code=409, detail="已有行程正在生成，请等待该任务结束后再试。")
        with planning_stage("规划服务初始化"):
            planner = get_trip_planner_agent()
        trip_plan = planner.plan_trip(request, report=report)
        report(PlanningStep.COMPLETE)
        return TripPlanResponse(success=True, message="旅行计划生成成功", data=trip_plan)
    except HTTPException:
        raise
    except PlanningStageTimeout as exc:
        raise HTTPException(status_code=504, detail=f"{exc}，请稍后重试。") from exc
    except PlanningError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        cause = exc.__cause__ or exc.__context__ or exc
        reason = type(cause).__name__
        print(f"[行程生成] 失败：{reason}", flush=True)
        if isinstance(cause, TimeoutError) or "Timeout" in reason:
            raise HTTPException(status_code=504, detail="上游服务响应超时，请稍后重试。") from exc
        raise HTTPException(status_code=502, detail="行程生成服务调用失败，请稍后重试") from exc
    finally:
        if planner_locked:
            _generation_lock.release()
        print(f"[行程生成] 请求总耗时 {perf_counter() - started:.1f} 秒", flush=True)


@router.get("/health", summary="检查行程规划服务")
def health_check():
    try:
        planner = get_trip_planner_agent()
        return {
            "status": "healthy",
            "service": "trip-planner",
            "agent_name": planner.planner_agent.name,
            "tools_count": len(planner.attraction_agent.list_tools()),
        }
    except Exception as exc:
        raise HTTPException(status_code=503, detail="行程规划服务未就绪。") from exc
