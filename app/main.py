# FILE: app/main.py
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from app.database import Base, engine, SessionLocal
from app.seed import seed_initial_data
from app.routers import (
    auth_router,
    sites_router,
    employees_router,
    attendance_router,
    payroll_router,
    inventory_router,
)

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Construction Site Management System (Kenya)", version="1.0.0")

app.include_router(auth_router.router)
app.include_router(sites_router.router)
app.include_router(employees_router.router)
app.include_router(attendance_router.router)
app.include_router(payroll_router.router)
app.include_router(inventory_router.router)

app.mount("/static", StaticFiles(directory="static"), name="static")

@app.on_event("startup")
def on_startup():
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()

@app.get("/")
def root():
    return FileResponse("static/index.html")