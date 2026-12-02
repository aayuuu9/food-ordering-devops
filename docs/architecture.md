# Architecture Diagram

## Food Ordering DevOps Pipeline

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  Developer  │────▶│   GitHub    │────▶│   Jenkins   │────▶│   Docker    │
│             │     │  (Source    │     │  (CI/CD     │     │  (Build &   │
│  (Code)     │     │   Control)  │     │  Pipeline)  │     │  Push)      │
└─────────────┘     └─────────────┘     └─────────────┘     └─────────────┘
                                                                        │
                                                                        ▼
┌─────────────┐     ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  End User   │◀────│  Monitoring │◀────│ Kubernetes  │◀────│  Docker Hub │
│  (Browser)  │     │  (Grafana/  │     │  (Minikube/ │     │  (Registry) │
│             │     │  Prometheus)│     │   Cluster)  │     │             │
└─────────────┘     └─────────────┘     └─────────────┘     └─────────────┘
       ▲                                        ▲
       │                                        │
       ▼                                        ▼
┌─────────────────────────────────────────────────────────────────┐
│                        Logging (EFK)                            │
│  Elasticsearch ◀── Fluentd (DaemonSet) ──▶ Kibana             │
└─────────────────────────────────────────────────────────────────┘
```

## Component Details

### 1. Developer → GitHub
- Developer pushes code to feature branches
- Pull Requests trigger CI pipeline
- Code reviews and automated tests run

### 2. GitHub → Jenkins
- Webhook triggers Jenkins pipeline on PR/merge
- Jenkins pulls code from GitHub
- Runs build, test, and security scans

### 3. Jenkins → Docker
- Builds Docker image from Dockerfile
- Runs unit tests in container
- Pushes image to Docker Hub (`aayuuu9/food-ordering:latest`)

### 4. Docker Hub → Kubernetes
- Kubernetes pulls image from Docker Hub
- Deploys via manifests (Deployment, Service, ConfigMap, Secret)
- Uses PostgreSQL database (StatefulSet + PVC)

### 5. Kubernetes → Monitoring
- Prometheus scrapes `/metrics` endpoint via ServiceMonitor
- kube-prometheus-stack provides cluster monitoring
- Grafana dashboards visualize:
  - CPU Usage
  - Memory Usage
  - Container/Pod Health
  - App Metrics (HTTP requests, latency, orders)

### 6. Kubernetes → Logging
- Fluentd DaemonSet collects container logs
- Elasticsearch stores logs (single-node, 512MB heap)
- Kibana provides log visualization and search

### 7. Monitoring/Logging → End User
- Health checks at `/health` endpoint
- Metrics at `/metrics` (Prometheus format)
- Logs available in Kibana for debugging

## Infrastructure as Code

### Terraform
- Provisions Docker containers locally (kreuzwerker/docker provider)
- Modules: app, postgres
- Variables: image, ports, environment, volumes

### Ansible
- Roles: docker, kubernetes, app-deploy, config
- Idempotent playbooks
- Inventory: localhost

### Kubernetes Manifests
- Deployments: food-ordering-app, food-ordering-db
- Services: ClusterIP for internal communication
- ServiceMonitor for Prometheus scraping
- PVC for PostgreSQL persistence

## Network Flow

```
External Request (port 5000)
         │
         ▼
   ┌─────────┐
   │ Service │ (ClusterIP)
   └────┬────┘
        │
        ▼
┌───────────────┐
│ food-ordering │ (Deployment, 1+ replicas)
│    -app       │
└───────┬───────┘
        │
        ▼
┌───────────────┐     ┌───────────────┐
│ food-ordering │     │   PostgreSQL  │
│     -db       │◀───▶│   (StatefulSet)│
└───────────────┘     └───────────────┘
```

## Security Considerations

- Database credentials in Kubernetes Secrets
- Non-root containers
- Read-only root filesystem where possible
- Resource limits on all containers
- Network policies (future enhancement)
- TLS for inter-service communication (future enhancement)