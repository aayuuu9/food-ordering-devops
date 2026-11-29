output "container_id" {
  description = "ID of the container"
  value       = docker_container.this.id
}

output "container_name" {
  description = "Name of the container"
  value       = docker_container.this.name
}

output "ports" {
  description = "Port mappings"
  value       = { for p in docker_container.this.ports : p.internal => p.external }
}

output "volume_id" {
  description = "ID of the created volume"
  value       = var.create_volume ? docker_volume.this[0].id : null
}