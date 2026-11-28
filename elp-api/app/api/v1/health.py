from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.core.dependencies import check_database, check_object_storage
from app.core.responses import success_response
from app.schemas.common import Envelope, HealthData, HealthErrorEnvelope

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=Envelope[HealthData],
    responses={503: {"model": HealthErrorEnvelope}},
)
def read_health(
    request: Request,
    database_ok: Annotated[bool, Depends(check_database)],
    object_storage_ok: Annotated[bool, Depends(check_object_storage)],
) -> JSONResponse:
    request_id = str(request.state.request_id)
    is_up = database_ok and object_storage_ok
    data = HealthData(
        status="UP" if is_up else "DOWN",
        database="UP" if database_ok else "DOWN",
        objectStorage="UP" if object_storage_ok else "DOWN",
    )
    headers = {"Cache-Control": "no-store"}
    if is_up:
        success_payload = success_response(data, request_id)
        return JSONResponse(
            status_code=200,
            content=success_payload.model_dump(mode="json"),
            headers=headers,
        )
    failure_payload = HealthErrorEnvelope(
        message="One or more required dependencies are unavailable",
        data=data,
        requestId=request_id,
    )
    return JSONResponse(
        status_code=503,
        content=failure_payload.model_dump(mode="json"),
        headers=headers,
    )
