# Task API — DevOps Learning Project

A small task management API used to practice the software delivery lifecycle: containerization, CI, service health, and later deployment and observability.

## Architecture

```mermaid
flowchart LR
    Client[API client] --> API[FastAPI container]
    API --> DB[(PostgreSQL container)]
    Compose[Docker Compose] -. runs .-> API
    Compose -. runs .-> DB
    GitHub[GitHub Actions] --> Build[Build API image]
```

## Current capabilities

- FastAPI endpoints to create, list, and complete tasks
- PostgreSQL storage
- Docker Compose orchestration for local development
- Separate liveness (`/health`) and readiness (`/ready`) endpoints
- Compose health checks for the API and database
- GitHub Actions runs Ruff lint and formatting checks, builds the API image, and scans it for high/critical vulnerabilities on pushes and pull requests
- Dependabot checks Python and GitHub Actions dependencies weekly

## Run locally

Requirements: Docker Desktop or Docker Engine with the Compose plugin.

```bash
docker compose up --build
```

The API listens on `http://localhost:8000`. Open `http://localhost:8000/docs` for the interactive API reference.

### API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Confirms the API process is running |
| `GET` | `/ready` | Confirms the API can reach PostgreSQL |
| `GET` | `/tasks` | Lists tasks |
| `POST` | `/tasks` | Creates a task |
| `PATCH` | `/tasks/{id}/complete` | Marks a task complete |

Example request body for `POST /tasks`:

```json
{
  "title": "Ship the first version"
}
```

Stop the stack with `Ctrl+C` or `docker compose down`. PostgreSQL data is kept in a named Docker volume between restarts. The credentials in `compose.yaml` are for local learning only; do not reuse them in a deployed environment.

## CI workflow

The workflow in `.github/workflows/ci.yml` runs code quality checks, builds the API image, and scans the image for high and critical vulnerabilities on every push and pull request. The scan fails CI when it finds an unfixed high or critical issue. Automated tests and deployment are planned follow-up steps.

## Roadmap

1. Add an automated test suite and run it in CI.
2. Add dependency and container image security scanning.
3. Deploy to local Kubernetes and add resource configuration.
4. Add metrics and dashboards.
5. Add optional cloud infrastructure with Terraform.
