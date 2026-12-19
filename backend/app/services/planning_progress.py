"""生成行程时对外报告的阶段。"""

from collections.abc import Callable
from enum import IntEnum


class PlanningStep(IntEnum):
    CONDITIONS = 0
    PLACES = 1
    WEATHER = 2
    ASSEMBLY = 3
    COMPLETE = 4


ProgressReporter = Callable[[PlanningStep], None]


def ignore_progress(_: PlanningStep) -> None:
    pass
