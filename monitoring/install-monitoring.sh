#!/bin/bash
set -e

echo "=== Installing kube-prometheus-stack ==="

# Add Prometheus community Helm repo
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update

# Create monitoring namespace
kubectl create namespace monitoring --dry-run=client -o yaml | kubectl apply -f -

# Install kube-prometheus-stack
helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack \
  --namespace monitoring \
  --values kube-prometheus-stack-values.yaml \
  --wait --timeout 10m

echo "=== Deploying Food Ordering App for monitoring ==="

# Deploy PostgreSQL
kubectl apply -f postgres-deployment.yaml

# Wait for PostgreSQL to be ready
kubectl wait --for=condition=ready pod -l app=food-ordering-db --timeout=120s

# Deploy Food Ordering App
kubectl apply -f food-ordering-deployment.yaml

# Wait for app to be ready
kubectl wait --for=condition=ready pod -l app=food-ordering --timeout=120s

echo "=== Applying ServiceMonitor ==="

# Apply ServiceMonitor
kubectl apply -f servicemonitor.yaml

echo "=== Importing Grafana Dashboard ==="

# Import Grafana dashboard
kubectl create configmap food-ordering-dashboard \
  --from-file=food-ordering-dashboard.json=../dashboards/food-ordering-dashboard.json \
  -n monitoring \
  --dry-run=client -o yaml | kubectl apply -f -

# Label the ConfigMap for Grafana sidecar to pick up
kubectl label configmap food-ordering-dashboard grafana_dashboard=1 -n monitoring --overwrite

echo "=== Monitoring setup complete ==="
echo "Access Grafana: kubectl port-forward -n monitoring svc/kube-prometheus-stack-grafana 3000:80"
echo "Default credentials: admin / admin"