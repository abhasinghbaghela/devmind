from app.api.architecture import router as architecture_router
from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.api.files import router as files_router
from app.api.insights import router as insights_router
from app.api.jobs import router as jobs_router
from app.api.onboarding import router as onboarding_router
from app.api.repositories import router as repositories_router
from app.api.search import router as search_router
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from app.core.config import get_frontend_origin
from app.core.database import check_database_connection

app = FastAPI(
    title="DevMind API",
    version="0.1.0",
    description="AI-powered codebase intelligence assistant",
)

# Allow our local React (Vite) dev server to call this API from the browser
app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_frontend_origin(), "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Attach baseline HTTP security headers and strict API CSP to responses."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if not request.url.path.startswith(("/docs", "/redoc", "/openapi.json")):
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        )
    return response
app.include_router(auth_router)
app.include_router(repositories_router)
app.include_router(files_router)
app.include_router(search_router)
app.include_router(chat_router)
app.include_router(architecture_router)
app.include_router(insights_router)
app.include_router(jobs_router)
app.include_router(onboarding_router)

@app.get("/api/health")
def health_check() -> JSONResponse:
    """Verify that the FastAPI server and PostgreSQL database are reachable."""
    try:
        check_database_connection()
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "status": "ok",
                "service": "devmind-api",
                "database": "connected",
            },
        )
    except SQLAlchemyError:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "degraded",
                "service": "devmind-api",
                "database": "disconnected",
            },
        )

