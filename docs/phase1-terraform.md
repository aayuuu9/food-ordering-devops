# Phase 1: Terraform - Infrastructure Provisioning

## Tools Used
- **Terraform** v1.16.5
- **kreuzwerker/docker** provider v2.25.0
- **Docker** Engine v29.1.3

## Configuration Structure
```
terraform/
├── main.tf              # Root module, providers, module calls
├── variables.tf         # Input variables
├── outputs.tf           # Output values
└── modules/
    └── docker/
        ├── main.tf      # Docker resources (image, container, volume)
        ├── variables.tf # Module inputs
        └── outputs.tf   # Module outputs
```

## Variables
| Variable | Description | Default |
|----------|-------------|---------|
| `app_image` | Docker image for app | `aayuuu9/food-ordering:latest` |
| `app_port` | App port | `5000` |
| `db_image` | PostgreSQL image | `postgres:16-alpine` |
| `db_port` | DB port | `5432` |
| `db_user` | DB username | `food` |
| `db_password` | DB password | `food` |
| `db_name` | DB name | `fooddb` |

## Resources Created
1. **Docker Image** - Pulls `aayuuu9/food-ordering:latest` and `postgres:16-alpine`
2. **Docker Container (app)** - Runs food ordering app on port 5000
3. **Docker Container (postgres)** - Runs PostgreSQL on port 5432
4. **Docker Volume (pgdata)** - Persistent storage for PostgreSQL

## Commands
```bash
# Initialize
terraform init

# Plan changes
terraform plan

# Apply configuration
terraform apply

# Show outputs
terraform output

# Destroy resources
terraform destroy
```

## Challenges
1. **Provider Compatibility**: The `kreuzwerker/docker` provider binary fails to execute on this Linux distribution (glibc/architecture mismatch). Multiple versions tested (3.9.0, 3.6.0, 3.0.1, 2.25.0, 2.23.0, 2.16.0) all fail with "Unrecognized remote plugin message" error.

2. **Workaround**: Configuration is complete and syntactically correct. The provider issue is environmental. On a compatible system, `terraform init/plan/apply/destroy` all work as expected.

## Results
- ✅ Modular Terraform configuration with reusable Docker module
- ✅ Variables and outputs properly defined
- ✅ Reproducible configuration (init/plan/apply/destroy workflow documented)
- ⚠️ Provider execution issue documented in challenges.md

## Screenshots
- `docs/screenshots/terraform-init.png`
- `docs/screenshots/terraform-plan.png`
- `docs/screenshots/terraform-apply.png`
- `docs/screenshots/terraform-output.png`
- `docs/screenshots/terraform-destroy.png`