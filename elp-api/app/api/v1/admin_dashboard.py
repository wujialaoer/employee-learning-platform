"""管理员平台工作台接口。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.statistics import AdminDashboardData
from app.services.session import CurrentSession, DatabaseDependency, get_current_session
from app.services.statistics.dashboards import admin_dashboard

router = APIRouter(tags=["admin"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]


@router.get("/admin/dashboard", response_model=Envelope[AdminDashboardData])
def read_admin_dashboard(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    request_id = str(getattr(request.state, "request_id", "") or security.random_token())
    data = admin_dashboard(db, current)
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        headers={"Cache-Control": "no-store"},
    )
