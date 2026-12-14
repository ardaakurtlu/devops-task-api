variable "aws_region" {
  description = "AWS region for the ECR repository."
  type        = string
  default     = "eu-central-1"
}

variable "repository_name" {
  description = "Name of the private ECR repository for the Task API image."
  type        = string
  default     = "devops-task-api"
}

variable "github_owner" {
  description = "GitHub user or organization that owns the repository."
  type        = string
  default     = "ardaakurtlu"
}

variable "github_repository" {
  description = "GitHub repository allowed to publish images to ECR."
  type        = string
  default     = "devops-task-api"
}

variable "github_owner_id" {
  description = "Immutable numeric GitHub user or organization ID."
  type        = string

  validation {
    condition     = can(regex("^[0-9]+$", var.github_owner_id))
    error_message = "github_owner_id must be the numeric ID returned by GitHub."
  }
}

variable "github_repository_id" {
  description = "Immutable numeric GitHub repository ID."
  type        = string

  validation {
    condition     = can(regex("^[0-9]+$", var.github_repository_id))
    error_message = "github_repository_id must be the numeric ID returned by GitHub."
  }
}

variable "github_branch" {
  description = "Only this branch may assume the image-publishing role."
  type        = string
  default     = "main"
}
