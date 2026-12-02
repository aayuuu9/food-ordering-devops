# Phase 2: Ansible - Configuration Management

## Tools Used
- **Ansible** Core 2.20
- **community.docker** collection v3.0+
- **Python** 3.14

## Role Structure
```
ansible/
├── inventory.ini              # Inventory with localhost
├── playbook.yml               # Main playbook (all roles)
├── playbook-config.yml        # Config-only playbook
├── requirements.yml           # Collection dependencies
└── roles/
    ├── docker/
    │   └── tasks/main.yml     # Install Docker Engine
    ├── kubernetes/
    │   └── tasks/main.yml     # Install kubectl, minikube, helm
    ├── app-deploy/
    │   └── tasks/main.yml     # Deploy app + postgres containers
    └── config/
        ├── tasks/main.yml     # Create .env, copy configs
        └── templates/.env.j2  # Environment template
```

## Roles

### 1. Docker Role
- Installs Docker Engine, CLI, containerd, compose plugin
- Adds Docker GPG key and repository
- Starts and enables Docker service
- Adds user to docker group

### 2. Kubernetes Role
- Installs `kubectl` from official release
- Installs `minikube` latest
- Installs `helm` v3 via install script
- Starts minikube with Docker driver

### 3. App-Deploy Role
- Pulls `postgres:16-alpine` and `aayuuu9/food-ordering:latest`
- Creates Docker network `food-network`
- Creates volume `pgdata`
- Runs PostgreSQL container with health check
- Runs app container with health check and env vars

### 4. Config Role
- Creates `.env` file from Jinja2 template
- Creates `app-config` directory
- Copies `docker-compose.yml` to config directory

## Idempotency Verification
```bash
# First run
ansible-playbook -i inventory.ini playbook-config.yml
# Result: changed=1 (files created)

# Second run
ansible-playbook -i inventory.ini playbook-config.yml
# Result: changed=0 (no changes)
```

## Commands
```bash
# Install collections
ansible-galaxy collection install -r requirements.yml

# Syntax check
ansible-playbook -i inventory.ini playbook.yml --syntax-check

# Run config role (no sudo needed)
ansible-playbook -i inventory.ini playbook-config.yml

# Run full playbook (requires sudo)
ansible-playbook -i inventory.ini playbook.yml -K
```

## Challenges
1. **Sudo Password**: Non-interactive terminal prevents sudo password prompt. Requires passwordless sudo or interactive terminal for full playbook execution.

2. **Variable Resolution**: `ansible_user` undefined on localhost; fixed by using `ansible_env.HOME`.

3. **File Paths**: Relative paths in copy module resolved to role directory; fixed with absolute path.

## Results
- ✅ Four idempotent roles created
- ✅ Inventory configured for localhost
- ✅ Config role tested and verified idempotent (changed=0 on second run)
- ✅ Docker, Kubernetes tools, app deployment, and config management covered

## Screenshots
- `docs/screenshots/ansible-first-run.png`
- `docs/screenshots/ansible-second-run-changed0.png`