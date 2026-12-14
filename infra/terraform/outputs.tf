output "ecr_repository_name" {
  description = "Name of the private ECR repository."
  value       = aws_ecr_repository.task_api.name
}

output "ecr_repository_url" {
  description = "Registry URL to use when tagging and pushing the API image."
  value       = aws_ecr_repository.task_api.repository_url
}

output "github_actions_role_arn" {
  description = "IAM role ARN for GitHub Actions OIDC federation."
  value       = aws_iam_role.github_actions_ecr_publisher.arn
}
