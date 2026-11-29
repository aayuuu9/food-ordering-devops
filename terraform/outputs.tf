output "app_container_id" {
  description = "ID of the food ordering app container"
  value       = module.app.container_id
}

output "app_container_name" {
  description = "Name of the food ordering app container"
  value       = module.app.container_name
}

output "app_port" {
  description = "Port mapped for the food ordering app"
  value       = module.app.ports["5000"]
}

output "db_container_id" {
  description = "ID of the PostgreSQL container"
  value       = module.postgres.container_id
}

output "db_container_name" {
  description = "Name of the PostgreSQL container"
  value       = module.postgres.container_name
}

output "db_port" {
  description = "Port mapped for PostgreSQL"
  value       = module.postgres.ports["5432"]
}

output "database_url" {
  description = "Database connection URL"
  value       = "postgresql+psycopg2://${var.db_user}:${var.db_password}@localhost:${module.postgres.ports["5432"]}/${var.db_name}"
  sensitive   = true
}