import os

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.core.database import check_database_connection

app = FastAPI(
    title="DevMind API",
    version="0.1.0",
    description="AI-powered codebase intelligence assistant",
)

# Allow our local React (Vite) dev server to call this API from the browser
frontend_origin = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[frontend_origin, "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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

