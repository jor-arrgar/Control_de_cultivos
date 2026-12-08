"""FastAPI backend for CAP Management System."""
import os
import logging
import time
import traceback

import httpx
import uvicorn
from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
import json

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

DEBUG_MODE = os.getenv("FASTAPI_DEBUG", "true").lower() in {"1", "true", "yes", "on"}

# Initialize FastAPI app
app = FastAPI(
    title="CAP Management API",
    description="Backend for parcel and campaign management",
    version="1.0",
    debug=DEBUG_MODE,
)

STREAMLIT_PORT = int(os.getenv("STREAMLIT_PORT", 8000))
FASTAPI_PORT = int(os.getenv("FASTAPI_PORT", 8001))
AZF_BASE_URL = os.getenv("AZURE_FUNCTIONS_BASE_URL", "http://127.0.0.1:7071/api")
AZURE_FUNCTIONS_KEY = os.getenv("AZURE_FUNCTIONS_KEY")


def _azure_function_headers() -> dict[str, str]:
    if AZURE_FUNCTIONS_KEY:
        return {"x-functions-key": AZURE_FUNCTIONS_KEY}
    return {}


# MARK: Exception Handlers
@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(request, exc):
    return JSONResponse(
        status_code=422,
        content={
            "detail": exc.errors(),
            "message": "Request validation failed",
            "path": str(request.url.path),
        },
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request, exc):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": exc.detail,
            "message": "HTTP error",
            "path": str(request.url.path),
        },
    )


@app.exception_handler(httpx.TimeoutException)
async def upstream_timeout_exception_handler(request, exc):
    logger.error(
        "Upstream timeout (path=%s, error_type=%s)",
        request.url.path,
        type(exc).__name__,
    )
    return JSONResponse(
        status_code=504,
        content={
            "detail": "The upstream service timed out",
            "message": "Gateway timeout",
            "path": str(request.url.path),
        },
    )


@app.exception_handler(httpx.RequestError)
async def upstream_request_exception_handler(request, exc):
    logger.error(
        "Upstream request failed (path=%s, error_type=%s)",
        request.url.path,
        type(exc).__name__,
    )
    return JSONResponse(
        status_code=502,
        content={
            "detail": "The upstream service could not be reached",
            "message": "Bad gateway",
            "path": str(request.url.path),
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request, exc):
    traceback.print_exc()
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error",
            "message": str(exc) if DEBUG_MODE else "An unexpected server error occurred",
            "path": str(request.url.path),
            "error_type": type(exc).__name__,
        },
    )


@app.middleware("http")
async def log_request_duration(request, call_next):
    started_at = time.perf_counter()
    logger.info(
        "Request started (method=%s, path=%s)",
        request.method,
        request.url.path,
    )
    try:
        response = await call_next(request)
    except Exception as exc:
        logger.error(
            "Request failed (method=%s, path=%s, error_type=%s, duration_ms=%.1f)",
            request.method,
            request.url.path,
            type(exc).__name__,
            (time.perf_counter() - started_at) * 1000,
        )
        raise

    logger.info(
        "Request completed (method=%s, path=%s, status=%s, duration_ms=%.1f)",
        request.method,
        request.url.path,
        response.status_code,
        (time.perf_counter() - started_at) * 1000,
    )
    return response


# MARK: Root Endpoints
@app.get("/", tags=["Root"])
async def root():
    return JSONResponse(
        content={
            "message": "CAP Management System API",
            "docs_url": "/docs",
            "redoc_url": "/redoc",
            "gui_streamlit_port": STREAMLIT_PORT,
            "api_port": FASTAPI_PORT,
        }
    )

# MARK: Health Checks
@app.get("/health", tags=["Health"])
async def health_check(
    level: int = Query(1, description="Health check level (0-1)"),
):
    if level == 0:
        return JSONResponse(content={"status": "healthy", "code": 200})

    elif level == 1:
        # Check Azure Functions availability
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(
                    f"{AZF_BASE_URL}/health",
                    headers=_azure_function_headers(),
                )
                response.raise_for_status()
                azf_status = response.json()
                if not isinstance(azf_status, dict):
                    raise ValueError("Azure Functions returned an invalid health response")
        except (httpx.HTTPError, ValueError) as e:
            logger.exception("Azure Functions health check failed")
            azf_status = {"status": "unhealthy", "error": str(e)}

        proxy_healthy = azf_status.get("status") == "healthy"
        return JSONResponse(
            content={
                "proxy_status": "healthy" if proxy_healthy else "unhealthy",
                "azure_functions_status": azf_status,
            },
            status_code=200 if proxy_healthy else 503,
        )


@app.get("/api/status", tags=["Info"])
async def get_status():
    return JSONResponse(
        content={
            "service": "CAP Management",
            "streamlit_port": STREAMLIT_PORT,
            "fastapi_port": FASTAPI_PORT,
            "azure_functions_available": True,
            "user_data_manager_path": "/src/user_data_manager",
        }
    )


# MARK: General database endpoints
@app.get("/proxy/generaldb/get_table_struct", tags=["Proxy"])
async def get_table_struct(
    table_name: str = Query(...),
):

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(
            f"{AZF_BASE_URL}/get_table_structure",
            headers=_azure_function_headers(),
            params={
                "table_name": table_name,
                "check":0
            },
        )
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise HTTPException(status_code=exc.response.status_code, detail=exc.response.text)
        return response.json()

@app.get("/proxy/generaldb/get_column_uniques", tags=["Proxy"])
async def get_column_uniques(
    table_name: str = Query(...),
    column_name: str = Query(...)
):
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(
            f"{AZF_BASE_URL}/get_column_uniques",
            headers=_azure_function_headers(),
            params={
                "table_name":table_name,
                "column_name":column_name,
                "check":0
            }
        )
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise HTTPException(status_code=exc.response.status_code, detail=exc.response.text)
        return response.json()
    



# MARK: User data Endpoints
@app.get("/proxy/user_data/explotations", tags=["Proxy"])
async def user_explotations(
    user: str = Query(...),
    user_key: str = Query(..., alias="userKey"),
    check: int = Query(0),
):
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(
            f"{AZF_BASE_URL}/get_explotations_list",
            headers=_azure_function_headers(),
            params={
                "check": check,
                "user": user,
                "userKey": user_key,
            },
        )
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            logger.error(
                "Azure Functions returned HTTP %s for /get_explotations_list",
                exc.response.status_code,
            )
            raise HTTPException(status_code=exc.response.status_code, detail=exc.response.text)
        return response.json()


@app.get("/proxy/user_data/explotation", tags=["Proxy"])
async def user_explotation(
    user: str = Query(...),
    user_key: str = Query(..., alias="userKey"),
    explotation: str = Query(...),
    check: int = Query(0),
):
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(
            f"{AZF_BASE_URL}/get_explotation_data",
            headers=_azure_function_headers(),
            params={
                "check": check,
                "user": user,
                "userKey": user_key,
                "explotation": explotation,
            },
        )
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            logger.error(
                "Azure Functions returned HTTP %s for /get_explotation_data",
                exc.response.status_code,
            )
            raise HTTPException(status_code=exc.response.status_code, detail=exc.response.text)
        return response.json()


@app.post("/proxy/user_data/explotation", tags=["Proxy"])
async def save_user_explotation(
    payload: dict = Body(..., description="Exploitation data to save as JSON."),
):
    if not isinstance(payload.get("file_data"), dict):
        raise HTTPException(status_code=422, detail="'file_data' must be a JSON object.")

    async with httpx.AsyncClient(timeout=35.0) as client:
        response = await client.post(
            f"{AZF_BASE_URL}/save_explotation_data",
            headers=_azure_function_headers(),
            json=payload,
        )
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            logger.error(
                "Azure Functions returned HTTP %s for /save_explotation_data",
                exc.response.status_code,
            )
            raise HTTPException(status_code=exc.response.status_code, detail=exc.response.text)
        return response.json()


@app.get("/proxy/user_data/user_info", tags=["Proxy"])
async def user_info(user: str = Query(...)):
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(
            f"{AZF_BASE_URL}/get_user_data",
            headers=_azure_function_headers(),
            params={"user": user, "check": 0},
        )
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise HTTPException(status_code=exc.response.status_code, detail=exc.response.text)
        return response.json()


@app.post("/proxy/user_data/insert_new_user", tags=["Proxy"])
async def new_user(user_data: dict = Body(..., description="User data in JSON format")):
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            f"{AZF_BASE_URL}/insert_new_user",
            headers=_azure_function_headers(),
            json=user_data,
        )
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise HTTPException(status_code=exc.response.status_code, detail=exc.response.text)
        try:
            return response.json()
        except json.JSONDecodeError:
            return response






if __name__ == "__main__":
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8001,
        reload=True,
    )