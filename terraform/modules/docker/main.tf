terraform {
  required_providers {
    docker = {
      source  = "kreuzwerker/docker"
      version = "~> 2.0"
    }
  }
}

resource "docker_image" "this" {
  name         = var.image
  keep_locally = true
}

resource "docker_container" "this" {
  name  = var.container_name
  image = docker_image.this.latest

  ports {
    internal = var.internal_port
    external = var.external_port
  }

  env = var.environment

  volumes {
    host_path      = var.volume_host_path
    container_path = var.volume_container_path
    read_only      = false
  }

  healthcheck {
    test        = ["CMD", "curl", "-f", "http://localhost:${var.internal_port}/health"]
    interval    = 30
    timeout     = 10
    retries     = 3
    start_period = 10
  }

  restart = "unless-stopped"
}

resource "docker_volume" "this" {
  count = var.create_volume ? 1 : 0
  name  = var.volume_name
}