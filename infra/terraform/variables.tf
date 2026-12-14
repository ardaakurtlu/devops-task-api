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
