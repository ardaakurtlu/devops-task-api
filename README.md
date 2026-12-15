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
- GitHub Actions runs Ruff lint and formatting checks, builds the API image, generates a downloadable SPDX SBOM, and scans the image for high/critical vulnerabilities on pushes and pull requests
- Dependabot checks Python and GitHub Actions dependencies weekly
- Kubernetes manifests with persistent PostgreSQL storage, resource limits, probes, a PostgreSQL startup wait, and a non-root API container
- Prometheus deployment that scrapes API metrics every 15 seconds
- Prometheus alert rules for an unavailable API target and elevated 5xx responses
- Grafana dashboard provisioned from a version-controlled JSON file, with request rate, p95 latency, request volume, and 5xx panels
- Automated API tests for health/readiness, task operations, validation, error handling, and Prometheus metrics

## Grafana dashboard

![Task API Grafana dashboard](docs/images/grafana-dashboard.png)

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

## Local Kubernetes deployment

The manifests in `deploy/k8s/` target a local Kubernetes cluster and expect the API image to be available to that cluster. In Docker Desktop, create a **Kubeadm** single-node cluster for this local image workflow. Docker Desktop documents that its Kubeadm cluster works with the Docker image store; its Kind cluster uses the containerd image store.

Before applying the manifests, confirm that `kubectl` points to Docker Desktop and the node is ready:

```powershell
kubectl config current-context
kubectl get nodes
```

The context should be `docker-desktop` and the node should show `Ready`.

### Helm chart

The chart in `charts/task-api/` packages the API and PostgreSQL resources. It expects the `task-api-db` Secret to exist in the release namespace with `DATABASE_URL`, `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD` keys. Validate the chart locally with:

```powershell
helm lint .\charts\task-api
helm template task-api .\charts\task-api --namespace task-api
```

The optional Ingress is disabled by default. The Prometheus and Grafana resources remain in `deploy/k8s/`.

For a local Helm deployment through Traefik, first install the Traefik controller:

```powershell
helm repo add traefik https://traefik.github.io/charts
helm repo update
helm upgrade --install traefik traefik/traefik --namespace traefik --create-namespace
kubectl -n traefik rollout status deployment/traefik
```

Build the API image for the Docker Desktop Kubeadm cluster, create a separate namespace and its local-only database Secret, then install the chart with Ingress enabled:

```powershell
docker build -t task-api:security-v1 .
kubectl create namespace task-api-helm
kubectl -n task-api-helm create secret generic task-api-db --from-literal=DATABASE_URL='postgresql://taskapp:taskapp@postgres:5432/taskapp' --from-literal=POSTGRES_DB=taskapp --from-literal=POSTGRES_USER=taskapp --from-literal=POSTGRES_PASSWORD=taskapp
helm upgrade --install task-api charts/task-api --namespace task-api-helm --set ingress.enabled=true
kubectl -n task-api-helm rollout status statefulset/postgres
kubectl -n task-api-helm rollout status deployment/task-api
kubectl -n task-api-helm get ingress
```

The default Ingress host is `localhost` and the class is `traefik`. Open `http://localhost/health` to verify the route. These credentials and the local namespace are for learning; delete the `task-api-helm` namespace when the demo is no longer needed.

### Deploy the image published to Amazon ECR

The CI workflow publishes the image to a private ECR repository with the full commit SHA as its tag. To deploy that image to the existing local Helm release, first make sure Docker Desktop Kubernetes is ready and sign in to AWS CLI. ECR login tokens expire after 12 hours, so refresh the Kubernetes pull Secret before scheduling pods with an expired token.

```powershell
$awsAccountId = aws sts get-caller-identity --profile task-api-login --query Account --output text
$ecrRegistry = "$awsAccountId.dkr.ecr.eu-north-1.amazonaws.com"
$ecrPassword = aws ecr get-login-password --profile task-api-login --region eu-north-1
kubectl -n task-api-helm create secret docker-registry ecr-pull --docker-server=$ecrRegistry --docker-username=AWS --docker-password=$ecrPassword --dry-run=client -o yaml | kubectl apply -f -
$imageTag = (git rev-parse HEAD).Trim()
helm upgrade task-api .\charts\task-api --namespace task-api-helm --reuse-values --set-string image.repository="$ecrRegistry/devops-task-api" --set-string image.tag=$imageTag --set-string 'imagePullSecrets[0].name=ecr-pull'
Remove-Variable ecrPassword,awsAccountId,ecrRegistry
kubectl -n task-api-helm rollout status deployment/task-api
kubectl -n task-api-helm port-forward service/task-api 8000:8000
```

Open `http://localhost:8000/docs` to verify the API. The pull Secret contains a temporary ECR token; do not print or commit it.

### Prometheus and Grafana monitoring

The Prometheus manifest also defines two alert rules. Apply it and restart Prometheus so it loads the updated configuration:

```powershell
kubectl apply -f deploy/k8s/prometheus.yaml
kubectl -n task-api rollout restart deployment/prometheus
kubectl -n task-api rollout status deployment/prometheus
```

Then open `http://localhost:9090/alerts` using the existing Prometheus port-forward. These rules show alert state in Prometheus; email or chat notifications need a separately configured Alertmanager.

Create the dashboard ConfigMap from the JSON file in the repository, then apply the Grafana manifests. The dashboard is provisioned under the existing `Task API Overview` UID, so Grafana keeps its URL while the dashboard definition remains reviewable in Git.

```powershell
kubectl -n task-api create configmap grafana-dashboard --from-file=task-api-overview.json=deploy/grafana/task-api-overview.json --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f deploy/k8s/grafana.yaml
kubectl -n task-api rollout status deployment/grafana
```

Open separate PowerShell windows for port forwarding, then browse the local UIs:

```powershell
kubectl -n task-api port-forward service/prometheus 9090:9090
kubectl -n task-api port-forward service/grafana 3000:3000
```

Prometheus is at `http://localhost:9090/targets`; Grafana is at `http://localhost:3000`. Sign in with the local `grafana-admin` Secret values. The current demo password is only for local practice; change it before exposing Grafana outside your computer.

```powershell
docker build -t task-api:security-v1 .
kubectl apply -f deploy/k8s/namespace.yaml
kubectl -n task-api create secret generic task-api-db --from-literal=DATABASE_URL='postgresql://taskapp:taskapp@postgres:5432/taskapp' --from-literal=POSTGRES_DB=taskapp --from-literal=POSTGRES_USER=taskapp --from-literal=POSTGRES_PASSWORD=taskapp
kubectl apply -f deploy/k8s/postgres.yaml
kubectl apply -f deploy/k8s/api.yaml
kubectl -n task-api rollout status deployment/task-api
kubectl -n task-api port-forward service/task-api 8000:8000
```

Open `http://localhost:8000/docs`. The Kubernetes secret values above are disposable local-learning credentials. For a real environment, use managed secrets and a managed database. To remove the local deployment, delete the `task-api` namespace; this also deletes its database PVC and data.

## CI workflow

The workflow in `.github/workflows/ci.yml` runs Terraform formatting and validation, Ruff lint and formatting checks, the API test suite, Helm chart linting and rendering, builds the API image, generates an SPDX software bill of materials (SBOM) as a downloadable workflow artifact, and scans the image for high and critical vulnerabilities on every push and pull request. Terraform validation uses the committed provider lock file and does not need AWS credentials or create cloud resources. An optional job publishes an immutable SHA-tagged image to ECR on pushes to `main` when the repository variable `AWS_ROLE_ARN` is configured. It authenticates with GitHub OIDC and needs no stored AWS access keys. The scan fails CI when it finds an unfixed high or critical issue. Dependabot checks Python and GitHub Actions dependencies weekly.

## Terraform: AWS image registry

`infra/terraform` defines a private Amazon ECR repository for the API image and an IAM role for GitHub Actions. The repository enables image scanning on push, immutable tags, AES-256 encryption, and lifecycle cleanup for old images. The role uses GitHub OIDC instead of long-lived AWS keys and is restricted to this repository's `main` branch. Its ECR permissions allow pushing to this repository only.

GitHub's immutable OIDC subject includes numeric owner and repository IDs for repositories created after July 15, 2026. Retrieve the IDs with GitHub CLI, then save them in the ignored local file `infra/terraform/terraform.tfvars`:

```powershell
gh api repos/ardaakurtlu/devops-task-api --jq '{owner_id: .owner.id, repository_id: .id}'
```

```hcl
github_owner_id      = "<owner_id from the command>"
github_repository_id = "<repository_id from the command>"
```

Terraform only describes the infrastructure; `init`, `validate`, and `plan` do not create AWS resources. Running `apply` creates the ECR repository and IAM resources. ECR storage and image scanning may incur AWS charges. Review the plan and current AWS pricing before applying. If the account already has the GitHub OIDC provider, import the existing provider into Terraform instead of creating a duplicate.

With Terraform and AWS credentials configured, run these commands from the repository root:

```powershell
terraform -chdir=infra/terraform fmt -check
terraform -chdir=infra/terraform init
terraform -chdir=infra/terraform validate
terraform -chdir=infra/terraform plan
```

The plan should show the ECR repository, lifecycle policy, OIDC provider, and restricted IAM role. A plan still requires AWS credentials to read the account. After applying the reviewed infrastructure, copy the `github_actions_role_arn` output into the repository's **Settings → Secrets and variables → Actions → Variables** as `AWS_ROLE_ARN`.

The ECR publishing job then runs on pushes to `main` and tags images with the full Git commit SHA.

## Roadmap

1. Add an optional, cost-controlled cloud deployment using Terraform and Helm.
2. Add deployment checks and document cleanup and cost controls.
