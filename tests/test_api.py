import psycopg
import pytest
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

from app import main


class FakeCursor:
    def __init__(self, rows=()):
        self.rows = list(rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class FakeDatabase:
    def __init__(self):
        self.tasks = []
        self.next_id = 1

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, query, parameters=()):
        query = " ".join(query.split())
        if query.startswith("CREATE TABLE"):
            return FakeCursor()
        if query == "SELECT 1":
            return FakeCursor([(1,)])
        if query.startswith("SELECT id, title, completed FROM tasks"):
            return FakeCursor(self.tasks.copy())
        if query.startswith("INSERT INTO tasks"):
            row = (self.next_id, parameters[0], False)
            self.next_id += 1
            self.tasks.append(row)
            return FakeCursor([row])
        if query.startswith("UPDATE tasks SET completed = TRUE"):
            task_id = parameters[0]
            for index, row in enumerate(self.tasks):
                if row[0] == task_id:
                    updated = (row[0], row[1], True)
                    self.tasks[index] = updated
                    return FakeCursor([updated])
            return FakeCursor()
        raise AssertionError(f"Unexpected SQL query: {query}")


@pytest.fixture
def database(monkeypatch):
    fake_database = FakeDatabase()
    monkeypatch.setattr(main, "get_connection", lambda: fake_database)
    return fake_database


@pytest.fixture
def client(database):
    with TestClient(main.app) as test_client:
        yield test_client


def test_health_and_readiness(client):
    assert client.get("/health").status_code == 200
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").status_code == 200
    assert client.get("/ready").json() == {"status": "ready"}


def test_readiness_returns_503_when_database_is_unavailable(client, monkeypatch):
    def unavailable_connection():
        raise psycopg.OperationalError("connection refused")

    monkeypatch.setattr(main, "get_connection", unavailable_connection)

    response = client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}


def test_create_list_and_complete_task(client):
    created = client.post("/tasks", json={"title": "Write tests"})

    assert created.status_code == 201
    assert created.json() == {
        "id": 1,
        "title": "Write tests",
        "completed": False,
    }
    assert client.get("/tasks").json() == [created.json()]

    completed = client.patch("/tasks/1/complete")

    assert completed.status_code == 200
    assert completed.json() == {
        "id": 1,
        "title": "Write tests",
        "completed": True,
    }


def test_complete_missing_task_returns_404(client):
    response = client.patch("/tasks/999/complete")

    assert response.status_code == 404
    assert response.json() == {"detail": "Task not found"}


@pytest.mark.parametrize("title", ["", "x" * 201])
def test_invalid_task_titles_are_rejected(client, title):
    response = client.post("/tasks", json={"title": title})

    assert response.status_code == 422


def test_metrics_endpoint_exposes_http_request_counters(client):
    client.get("/health")

    response = client.get("/metrics")

    assert response.status_code == 200
    assert 'task_api_http_requests_total{method="GET",path="/health",status="200"}' in (
        response.text
    )


def test_unhandled_errors_are_counted_as_500(database, monkeypatch):
    def unavailable_connection():
        raise psycopg.OperationalError("connection refused")

    labels = {"method": "GET", "path": "/tasks"}

    def samples():
        return (
            REGISTRY.get_sample_value(
                "task_api_http_requests_total", {**labels, "status": "500"}
            )
            or 0,
            REGISTRY.get_sample_value(
                "task_api_http_request_duration_seconds_count", labels
            )
            or 0,
        )

    with TestClient(main.app, raise_server_exceptions=False) as client:
        monkeypatch.setattr(main, "get_connection", unavailable_connection)
        requests_before, durations_before = samples()

        response = client.get("/tasks")

    assert response.status_code == 500
    assert samples() == (requests_before + 1, durations_before + 1)
