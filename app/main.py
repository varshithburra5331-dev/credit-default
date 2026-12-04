"""
app/main.py - FastAPI application entry point.

Local demonstration only: no login, no passwords, no authentication.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import BASE_DIR
from app.routers import analytics, customers, flags, system

app = FastAPI(
    title="Credit Card Risk Workbench API",
    description="Local demonstration workbench for credit-card default risk analysis.",
    version="0.3.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(system.router)
app.include_router(customers.router)
app.include_router(flags.router)
app.include_router(analytics.router)

# Serve config JSONs and offline frontend assets
app.mount("/config", StaticFiles(directory=str(BASE_DIR / "config")), name="config")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
app.mount("/", StaticFiles(directory=str(BASE_DIR / "static"), html=True), name="frontend")
