#!/bin/bash
set -e

echo "=== Creating logging namespace ==="
kubectl create namespace logging --dry-run=client -o yaml | kubectl apply -f -

echo "=== Deploying Elasticsearch ==="
kubectl apply -f elasticsearch.yaml

echo "Waiting for Elasticsearch to be ready..."
kubectl wait --for=condition=ready pod -l app=elasticsearch -n logging --timeout=300s

echo "=== Deploying Fluentd ==="
kubectl apply -f fluentd.yaml

echo "=== Deploying Kibana ==="
kubectl apply -f kibana.yaml

echo "Waiting for Kibana to be ready..."
kubectl wait --for=condition=ready pod -l app=kibana -n logging --timeout=180s

echo "=== EFK Stack deployed ==="
echo "Access Kibana: kubectl port-forward -n logging svc/kibana 5601:5601"
echo "Then open http://localhost:5601"
echo ""
echo "In Kibana:"
echo "1. Go to Stack Management > Index Patterns"
echo "2. Create index pattern: fluentd-*"
echo "3. Use @timestamp as time field"
echo "4. Go to Discover to see logs from food-ordering pods"