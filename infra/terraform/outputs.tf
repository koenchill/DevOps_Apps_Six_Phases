output "instance_id" {
  description = "EC2 instance ID."
  value       = aws_instance.lab.id
}

output "public_ip" {
  description = "Public IPv4 address when enable_public_ip is true, otherwise empty."
  value       = aws_instance.lab.public_ip
}

output "vpc_id" {
  description = "Dedicated VPC ID."
  value       = aws_vpc.lab.id
}

output "backup_bucket_name" {
  description = "Encrypted S3 bucket for PostgreSQL backups."
  value       = aws_s3_bucket.backups.bucket
}

output "kms_key_arn" {
  description = "KMS CMK ARN encrypting EBS, CloudWatch Logs, and S3 backups."
  value       = aws_kms_key.ops.arn
}

output "ssm_port_forward_command" {
  description = "AWS SSM Session Manager port-forwarding command (no SSH required)."
  value       = "aws ssm start-session --target ${aws_instance.lab.id} --document-name AWS-StartPortForwardingSession --parameters '{\"portNumber\":[\"8080\"],\"localPortNumber\":[\"18080\"]}'"
}

output "backup_s3_uri" {
  description = "Value for the Ansible backup_s3_uri variable."
  value       = "s3://${aws_s3_bucket.backups.bucket}/postgres"
}

output "interface_endpoints" {
  description = "Interface VPC endpoints created for private management and image pulls."
  value       = sort(keys(aws_vpc_endpoint.interface))
}
