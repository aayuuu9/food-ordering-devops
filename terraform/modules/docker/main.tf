terraform {
  required_providers {
    docker = {
      source  = "kreuzwerker/docker"
      version = "3.6.2"
    }
  }
}

resource "docker_image" "this" {
  name         = var.image
  keep_locally = true
}

resource "docker_container" "this" {
  name  = var.container_name
  image = docker_image.this.image_id

  ports {
    internal = var.internal_port
    external = var.external_port
  }

  env = var.environment

  dynamic "volumes" {
    for_each = var.volume_host_path != "" ? [1] : []
    content {
      host_path      = var.volume_host_path
      container_path = var.volume_container_path
      read_only      = false
    }
  }

  dynamic "healthcheck" {
    for_each = var.healthcheck_enabled ? [1] : []
    content {
      test        = var.healthcheck_test
      interval    = var.healthcheck_interval
      timeout     = var.healthcheck_timeout
      retries     = var.healthcheck_retries
      start_period = var.healthcheck_start_period
    }
  }

  restart = "unless-stopped"
}

resource "docker_volume" "this" {
  count = var.create_volume ? 1 : 0
  name  = var.volume_name
}