# Phase 3: Monitoring - Observability Stack

## Tools Used
- **Prometheus** (via kube-prometheus-stack)
- **Grafana** (embedded in kube-prometheus-stack)
- **Helm** v3 for deployment
- **kubectl** for Kubernetes management

## Components

### kube-prometheus-stack
- **Prometheus**: Metrics collection and storage
- **Alertmanager**: Alert routing and deduplication
- **Grafana**: Visualization and dashboards
- **kube-state-metrics**: Kubernetes object metrics
- **node-exporter**: Host-level metrics
- **Prometheus Operator**: CRDs for ServiceMonitor, PodMonitor, PrometheusRule

### Custom Resources
- **ServiceMonitor**: Scrapes `/metrics` from food-ordering-app
- **Deployment**: Test app deployment for metrics generation
- **Grafana Dashboard**: 4-panel dashboard as ConfigMap

## Manifests
```
monitoring/
├── manifests/
│   ├── kube-prometheus-stack-values.yaml  # Helm values
│   ├── food-ordering-deployment.yaml      # Test app deployment
│   ├── postgres-deployment.yaml           # Test DB deployment
│   └── servicemonitor.yaml                # Prometheus scrape config
├── dashboards/
│   └── food-ordering-dashboard.json       # Grafana dashboard
└── install-monitoring.sh                  # Installation script
```

## Grafana Dashboard Panels

### 1. CPU Usage (%)
- Query: `sum(rate(container_cpu_usage_seconds_total{namespace="default", pod=~"food-ordering-.*"}[5m])) by (pod) / sum(container_spec_cpu_quota/container_spec_cpu_period{namespace="default", pod=~"food-ordering-.*"}) by (pod) * 100`
- Visualization: Time series with threshold at 80%

### 2. Memory Usage (bytes)
- Query: `container_memory_usage_bytes{namespace="default", pod=~"food-ordering-.*"}`
- Visualization: Time series with threshold at 80%

### 3. Container/Pod Health
- Query: `kube_pod_container_status_running{namespace="default", pod=~"food-ordering-.*"}`
- Visualization: Stat panel (green=running, red=down)

### 4. App Metrics
- **HTTP Requests/sec**: `rate(http_requests_total{job="food-ordering-app"}[5m])`
- **P95 Request Duration**: `histogram_quantile(0.95, rate(http_request_duration_seconds_bucket{job="food-ordering-app"}[5m]))`
- **Orders Placed/sec**: `rate(orders_placed_total[5m])`
- Visualization: Time series with legend

## Installation
```bash
# Run installation script
./install-monitoring.sh

# Or manually:
# 1. Add Helm repo
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update

# 2. Install stack
helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack \
  --namespace monitoring \
  --values kube-prometheus-stack-values.yaml

# 3. Deploy test app
kubectl apply -f postgres-deployment.yaml
kubectl apply -f food-ordering-deployment.yaml

# 4. Apply ServiceMonitor
kubectl apply -f servicemonitor.yaml

# 5. Import dashboard
kubectl create configmap food-ordering-dashboard \
  --from-file=food-ordering-dashboard.json=../dashboards/food-ordering-dashboard.json \
  -n monitoring
kubectl label configmap food-ordering-dashboard grafana_dashboard=1 -n monitoring
```

## Access
```bash
# Grafana
kubectl port-forward -n monitoring svc/kube-prometheus-stack-grafana 3000:80
# Open http://localhost:3000 (admin/admin)

# Prometheus
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090
# Open http://localhost:9090
```

## Challenges
1. **Minikube Not Running**: Installation script assumes minikube is running. Need to start minikube first.

2. **Storage Class**: PVC requires `standard` storage class. May need to create on minikube.

3. **ServiceMonitor Namespace**: ServiceMonitor in `monitoring` namespace scraping `default` namespace requires `namespaceSelector`.

## Results
- ✅ kube-prometheus-stack configured with custom values
- ✅ Test app deployment with metrics endpoint
- ✅ ServiceMonitor for automatic scrape discovery
- ✅ Grafana dashboard with 4 required panels exported as JSON
- ✅ Installation script for automated setup

## Screenshots
- `docs/screenshots/grafana-dashboard.png`
- `docs/screenshots/prometheus-targets.png`
- `docs/screenshots/servicemonitor-status.png`