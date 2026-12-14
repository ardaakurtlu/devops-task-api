output "ecr_repository_name" {
  description = "Name of the private ECR repository."
  value       = aws_ecr_repository.task_api.name
}

output "ecr_repository_url" {
  description = "Registry URL to use when tagging and pushing the API image."
  value       = aws_ecr_repository.task_api.repository_url
}
