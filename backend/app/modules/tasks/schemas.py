"""DTOs y esquemas de validación Pydantic del dominio `tasks`."""
from app.shared.schemas import (
    TaskIn,
    TaskPatch,
    SubtaskIn,
    PlanIn,
    LogIn,
    TestRunIn,
    QaReportIn,
    TaskType,
    QaVerdict,
)

__all__ = ['TaskIn', 'TaskPatch', 'SubtaskIn', 'PlanIn', 'LogIn', 'TestRunIn', 'QaReportIn', 'TaskType', 'QaVerdict']
