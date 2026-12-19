import os
from contextlib import asynccontextmanager
from time import perf_counter

import psycopg
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://taskapp:taskapp@localhost:5432/taskapp",
)


def get_connection():
    return psycopg.connect(DATABASE_URL)


@asynccontextmanager
async def lifespan(_: FastAPI):
    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id SERIAL PRIMARY KEY,
                title TEXT NOT NULL,
                completed BOOLEAN NOT NULL DEFAULT FALSE
            )
            """
        )
    yield


app = FastAPI(title="Task API", version="0.1.0", lifespan=lifespan)

HTTP_REQUESTS = Counter(
    "task_api_http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"],
)
HTTP_REQUEST_DURATION = Histogram(
    "task_api_http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "path"],
)


def record_request(request, status_code, started_at):
    path = request.url.path
    if path != "/metrics":
        HTTP_REQUESTS.labels(request.method, path, str(status_code)).inc()
        HTTP_REQUEST_DURATION.labels(request.method, path).observe(
            perf_counter() - started_at
        )


@app.middleware("http")
async def collect_http_metrics(request, call_next):
    started_at = perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        # Unhandled errors become a 500 outside this middleware, so count them here.
        record_request(request, 500, started_at)
        raise
    record_request(request, response.status_code, started_at)
    return response


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class Task(BaseModel):
    id: int
    title: str
    completed: bool


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/ready")
def ready():
    try:
        with get_connection() as connection:
            connection.execute("SELECT 1")
    except psycopg.OperationalError as error:
        raise HTTPException(status_code=503, detail="Database unavailable") from error
    return {"status": "ready"}


@app.get("/tasks", response_model=list[Task])
def list_tasks():
    with get_connection() as connection:
        rows = connection.execute(
            "SELECT id, title, completed FROM tasks ORDER BY id"
        ).fetchall()
    return [Task(id=row[0], title=row[1], completed=row[2]) for row in rows]


@app.post("/tasks", response_model=Task, status_code=201)
def create_task(task: TaskCreate):
    with get_connection() as connection:
        row = connection.execute(
            "INSERT INTO tasks (title) VALUES (%s) RETURNING id, title, completed",
            (task.title,),
        ).fetchone()
    return Task(id=row[0], title=row[1], completed=row[2])


@app.patch("/tasks/{task_id}/complete", response_model=Task)
def complete_task(task_id: int):
    with get_connection() as connection:
        row = connection.execute(
            "UPDATE tasks SET completed = TRUE WHERE id = %s "
            "RETURNING id, title, completed",
            (task_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return Task(id=row[0], title=row[1], completed=row[2])
