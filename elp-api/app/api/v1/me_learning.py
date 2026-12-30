"""学习工作台与我的学习接口（API 设计 §8.2、§8.3）。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.api.v1._http import request_id_of as _request_id
from app.api.v1._http import success_json as _success_json
from app.schemas.common import Envelope
from app.schemas.learning_dashboard import (
    LearningDashboardData,
    MyLearningListData,
    MyLearningQuery,
)
from app.services.learning_dashboard import get_learning_dashboard
from app.services.my_learning import list_my_learning
from app.services.session import CurrentSession, DatabaseDependency, get_current_session

router = APIRouter(tags=["learning"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
MyLearningQueryDependency = Annotated[MyLearningQuery, Query()]


@router.get("/me/learning/dashboard", response_model=Envelope[LearningDashboardData])
def read_learning_dashboard(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    return _success_json(get_learning_dashboard(db, current), _request_id(request))


@router.get("/me/learning/courses", response_model=Envelope[MyLearningListData])
def read_my_learning(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    query: MyLearningQueryDependency,
) -> JSONResponse:
    return _success_json(list_my_learning(db, current, query), _request_id(request))
