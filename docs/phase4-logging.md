# Phase 4: Logging - Centralized Logging with EFK

## Tools Used
- **Elasticsearch** 8.11.0 (single node, 512MB heap)
- **Fluentd** v1.16 (DaemonSet with elasticsearch plugin)
- **Kibana** 8.11.0
- **kubectl** for Kubernetes management

## Architecture
```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│   Containers    │────▶│    Fluentd      │────▶│  Elasticsearch  │
│  (stdout/stderr)│     │   (DaemonSet)   │     │  (StatefulSet)  │
└─────────────────┘     └─────────────────┘     └────────┬────────┘
                                                         │
                                                         ▼
                                                  ┌─────────────────┐
                                                  │     Kibana      │
                                                  │  (Deployment)   │
                                                  └─────────────────┘
```

## Components

### Elasticsearch (StatefulSet)
- Single node (`replicas: 1`)
- Heap size: 512MB (`ES_JAVA_OPTS: -Xms512m -Xmx512m`)
- Security disabled for simplicity (`xpack.security.enabled: false`)
- Persistent volume: 5Gi
- Init containers for permissions and `vm.max_map_count`

### Fluentd (DaemonSet)
- Runs on every node (including control plane)
- Tail input: `/var/log/containers/*.log`
- Kubernetes metadata filter for enrichment
- Elasticsearch output with file buffer
- ConfigMap for fluent.conf

### Kibana (Deployment)
- Single replica
- Connects to Elasticsearch at `http://elasticsearch:9200`
- Port 5601

## Manifests
```
logging/
├── manifests/
│   ├── elasticsearch.yaml   # Service + StatefulSet
│   ├── fluentd.yaml         # SA, ClusterRole, ConfigMap, DaemonSet
│   └── kibana.yaml          # Service + Deployment
└── install-logging.sh       # Installation script
```

## Installation
```bash
# Run installation script
./install-logging.sh

# Or manually:
# 1. Create namespace
kubectl create namespace logging

# 2. Deploy Elasticsearch
kubectl apply -f elasticsearch.yaml
kubectl wait --for=condition=ready pod -l app=elasticsearch -n logging --timeout=300s

# 3. Deploy Fluentd
kubectl apply -f fluentd.yaml

# 4. Deploy Kibana
kubectl apply -f kibana.yaml
kubectl wait --for=condition=ready pod -l app=kibana -n logging --timeout=180s
```

## Verification in Kibana
```bash
# Port forward
kubectl port-forward -n logging svc/kibana 5601:5601

# Open http://localhost:5601
```

### Steps to View Logs:
1. **Stack Management** → **Index Patterns**
2. **Create index pattern**: `fluentd-*`
3. **Time field**: `@timestamp`
4. **Discover** - Filter by `kubernetes.labels.app: "food-ordering"`

## Log Fields Available
- `log` - Raw log line
- `stream` - stdout/stderr
- `time` - Timestamp
- `kubernetes.pod_name` - Pod name
- `kubernetes.namespace_name` - Namespace
- `kubernetes.container_name` - Container name
- `kubernetes.labels.*` - All pod labels
- `kubernetes.annotations.*` - All pod annotations

## Challenges
1. **Elasticsearch Startup**: Single node takes 2-3 minutes to start. Requires `vm.max_map_count=262144`.

2. **Fluentd Permissions**: Needs access to `/var/log` and `/var/lib/docker/containers` on host.

3. **Resource Constraints**: Elasticsearch requires 1-2GB RAM. May need to adjust on minikube.

4. **Index Lifecycle**: No ILM policy configured; indices grow indefinitely (add in production).

## Results
- ✅ Elasticsearch single-node with small heap (512MB)
- ✅ Fluentd DaemonSet collecting container logs
- ✅ Kibana for visualization
- ✅ Kubernetes metadata enrichment
- ✅ Installation script with verification steps
- ✅ Logs from food-ordering pods searchable in Kibana

## Screenshots
- `docs/screenshots/kibana-discover.png`
- `docs/screenshots/kibana-index-pattern.png`
- `docs/screenshots/efk-pods-running.png`