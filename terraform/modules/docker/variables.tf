variable "container_name" {
  description = "Name of the container"
  type        = string
}

variable "image" {
  description = "Docker image to use"
  type        = string
}

variable "internal_port" {
  description = "Internal port of the container"
  type        = number
  default     = 5000
}

variable "external_port" {
  description = "External port to map"
  type        = number
  default     = 5000
}

variable "environment" {
  description = "Environment variables for the container"
  type        = list(string)
  default     = []
}

variable "volume_host_path" {
  description = "Host path for volume mount"
  type        = string
  default     = ""
}

variable "volume_container_path" {
  description = "Container path for volume mount"
  type        = string
  default     = ""
}

variable "create_volume" {
  description = "Whether to create a named volume"
  type        = bool
  default     = false
}

variable "volume_name" {
  description = "Name of the volume"
  type        = string
  default     = ""
}