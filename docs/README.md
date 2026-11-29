# Food Ordering DevOps - Infrastructure Monitoring Documentation

## Overview
This directory contains documentation for the DevOps capstone project infrastructure monitoring tasks.

## Phases

### Phase 1: Terraform
- **Location**: `../terraform/`
- **Documentation**: `phase1-terraform.md`
- **Status**: Configuration complete, provider compatibility issue documented

### Phase 2: Ansible
- **Location**: `../ansible/`
- **Documentation**: `phase2-ansible.md`
- **Status**: 4 idempotent roles created and tested

### Phase 3: Monitoring
- **Location**: `../monitoring/`
- **Documentation**: `phase3-monitoring.md`
- **Status**: kube-prometheus-stack, ServiceMonitor, Grafana dashboard complete

### Phase 4: Logging
- **Location**: `../logging/`
- **Documentation**: `phase4-logging.md`
- **Status**: EFK stack manifests complete

## Architecture
- **Diagram**: `architecture.md`

## Challenges
- **Log**: `challenges.md`

## Quick Start

### Terraform
```bash
cd ../terraform
terraform init
terraform plan
terraform apply
```

### Ansible
```bash
cd ../ansible
ansible-galaxy collection install -r requirements.yml
ansible-playbook -i inventory.ini playbook-config.yml
```

### Monitoring
```bash
cd ../monitoring
# Requires running minikube
./install-monitoring.sh
```

### Logging
```bash
cd ../logging
# Requires running Kubernetes cluster
./install-logging.sh
```

## Screenshots Directory
All screenshots should be saved in `docs/screenshots/`:

- `terraform-init.png`
- `terraform-plan.png`
- `terraform-apply.png`
- `terraform-output.png`
- `terraform-destroy.png`
- `ansible-first-run.png`
- `ansible-second-run-changed0.png`
- `grafana-dashboard.png`
- `prometheus-targets.png`
- `servicemonitor-status.png`
- `kibana-discover.png`
- `kibana-index-pattern.png`
- `efk-pods-running.png`

## Repository Structure
```
food-ordering-devops/
├── terraform/           # Phase 1: Infrastructure as Code
├── ansible/             # Phase 2: Configuration Management
├── monitoring/          # Phase 3: Observability
├── logging/             # Phase 4: Centralized Logging
├── docs/                # Documentation
│   ├── screenshots/     # Evidence screenshots
│   ├── challenges.md    # Challenge log
│   ├── architecture.md  # Architecture diagram
│   └── phase*.md        # Phase documentation
└── ...                  # App source code (owned by other team member)
```

## Git Workflow
- Branch: `feature/infra-monitoring`
- Commits: Small, frequent with conventional prefixes (feat:, fix:, docs:)
- PR: Into `develop` branch when each phase works
- Never push to `main`

## Ownership
- **This team member**: `terraform/`, `ansible/`, `monitoring/`, `logging/`, `docs/`
- **Other team member**: `k8s/`, `gitops/`, `Jenkinsfile`