variable "region" {
  description = "AWS region (kept for compatibility)"
  type        = string
  default     = "us-east-1"
}

variable "instance_type" {
  description = "Instance type (kept for compatibility)"
  type        = string
  default     = "t3.micro"
}

variable "key_name" {
  description = "Key pair name (kept for compatibility)"
  type        = string
  default     = ""
}

variable "app_image" {
  description = "Docker image for the food ordering app"
  type        = string
  default     = "aayuuu9/food-ordering:latest"
}

variable "app_port" {
  description = "Port for the food ordering app"
  type        = number
  default     = 5000
}

variable "db_image" {
  description = "Docker image for PostgreSQL"
  type        = string
  default     = "postgres:16-alpine"
}

variable "db_port" {
  description = "Port for PostgreSQL"
  type        = number
  default     = 5432
}

variable "db_user" {
  description = "PostgreSQL username"
  type        = string
  default     = "food"
}

variable "db_password" {
  description = "PostgreSQL password"
  type        = string
  default     = "food"
  sensitive   = true
}

variable "db_name" {
  description = "PostgreSQL database name"
  type        = string
  default     = "fooddb"
}