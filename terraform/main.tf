terraform {
  required_version = ">= 1.0"
  required_providers {
    docker = {
      source  = "kreuzwerker/docker"
      version = "3.6.2"
    }
  }
}

provider "docker" {
  host = "unix:///var/run/docker.sock"
}

module "app" {
  source = "./modules/docker"

  container_name        = "food-ordering-app"
  image                 = var.app_image
  internal_port         = var.app_port
  external_port         = var.app_port
  environment           = [
    "DATABASE_URL=postgresql+psycopg2://${var.db_user}:${var.db_password}@localhost:${var.db_port}/${var.db_name}",
    "FLASK_ENV=production"
  ]
  healthcheck_enabled   = true
  healthcheck_test      = ["CMD", "curl", "-f", "http://localhost:${var.app_port}/health"]
  healthcheck_interval  = "30s"
  healthcheck_timeout   = "10s"
  healthcheck_retries   = 3
  healthcheck_start_period = "10s"
  depends_on            = [module.postgres]
}

module "postgres" {
  source = "./modules/docker"

  container_name        = "food-ordering-db"
  image                 = var.db_image
  internal_port         = var.db_port
  external_port         = var.db_port
  environment           = [
    "POSTGRES_USER=${var.db_user}",
    "POSTGRES_PASSWORD=${var.db_password}",
    "POSTGRES_DB=${var.db_name}"
  ]
  create_volume         = true
  volume_name           = "pgdata"
}