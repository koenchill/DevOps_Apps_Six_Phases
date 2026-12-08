variable "region" {
  type        = string
  default     = "us-east-1"
  description = "AWS Region for deployment."
}

variable "environment" {
  type        = string
  default     = "prod"
  description = "Deployment environment label (lab, staging, or prod)."

  validation {
    condition     = contains(["lab", "staging", "prod"], var.environment)
    error_message = "environment must be one of: lab, staging, prod."
  }
}

variable "owner" {
  type        = string
  default     = "platform-ops"
  description = "Owning team or cost-center tag value."
}

variable "ami_id" {
  type        = string
  description = "An Amazon Linux 2023 x86_64 AMI in the selected Region."

  validation {
    condition     = startswith(var.ami_id, "ami-") && length(var.ami_id) >= 12
    error_message = "Supply a valid AWS AMI ID starting with ami-."
  }
}

variable "instance_type" {
  type        = string
  default     = "t3.small"
  description = "EC2 instance type."
}

variable "root_volume_size_gb" {
  type        = number
  default     = 20
  description = "Encrypted gp3 root volume size in GiB."

  validation {
    condition     = var.root_volume_size_gb >= 12 && var.root_volume_size_gb <= 500
    error_message = "root_volume_size_gb must be between 12 and 500."
  }
}

variable "enable_public_ip" {
  type        = bool
  default     = false
  description = "Assign a public IPv4 address. Keep false in production and use SSM Session Manager."
}

variable "enable_ssh" {
  type        = bool
  default     = false
  description = "Allow SSH (TCP 22) from operator_cidr. Prefer SSM Session Manager in production."
}

variable "key_name" {
  type        = string
  default     = null
  description = "Optional EC2 key pair name (required only when enable_ssh is true)."
}

variable "operator_cidr" {
  type        = string
  default     = null
  description = "Operator public IPv4 /32 CIDR when enable_ssh is true."

  validation {
    condition = (
      var.operator_cidr == null ||
      (can(cidrnetmask(var.operator_cidr)) && endswith(var.operator_cidr, "/32"))
    )
    error_message = "Supply a single IPv4 source with a /32 prefix, or leave null when SSH is disabled."
  }
}

variable "https_egress_cidrs" {
  type        = list(string)
  default     = []
  description = "Explicit destination CIDRs permitted for outbound HTTPS (TCP 443), such as an egress proxy or registry CIDR."

  validation {
    condition     = alltrue([for c in var.https_egress_cidrs : can(cidrnetmask(c)) && c != "0.0.0.0/0"])
    error_message = "Supply specific valid IPv4 CIDRs; unrestricted 0.0.0.0/0 egress is disallowed."
  }

  validation {
    condition     = !contains(var.https_egress_cidrs, var.vpc_cidr)
    error_message = "HTTPS to vpc_cidr is already allowed; listing it again creates a duplicate security group rule."
  }
}

variable "vpc_cidr" {
  type        = string
  default     = "10.42.0.0/16"
  description = "CIDR block for the dedicated VPC."

  validation {
    condition     = can(cidrnetmask(var.vpc_cidr))
    error_message = "Supply a valid IPv4 CIDR block for vpc_cidr."
  }
}

variable "subnet_cidr" {
  type        = string
  default     = "10.42.10.0/24"
  description = "CIDR block for the workload subnet."

  validation {
    condition     = can(cidrnetmask(var.subnet_cidr))
    error_message = "Supply a valid IPv4 CIDR block for subnet_cidr."
  }
}

variable "log_retention_days" {
  type        = number
  default     = 365
  description = "CloudWatch log retention in days for VPC Flow Logs. Keep >= 365 outside the lab (OMB M-21-31 requires 12 months of active storage)."

  validation {
    condition     = contains([7, 14, 30, 60, 90, 180, 365, 400, 545, 731, 1096, 1827, 2557, 3653], var.log_retention_days)
    error_message = "log_retention_days must be a valid CloudWatch retention period."
  }

  validation {
    condition     = var.environment == "lab" || var.log_retention_days >= 365
    error_message = "staging and prod must retain flow logs for at least 365 days."
  }
}

variable "backup_retention_days" {
  type        = number
  default     = 30
  description = "Number of days to retain PostgreSQL backups in S3."

  validation {
    condition     = var.backup_retention_days >= 7 && var.backup_retention_days <= 365
    error_message = "backup_retention_days must be between 7 and 365."
  }
}

variable "alarm_sns_topic_arn" {
  type        = string
  default     = ""
  description = "Optional SNS topic ARN for EC2 CloudWatch alarm notifications."
}

variable "enable_interface_endpoints" {
  type        = bool
  default     = true
  description = "Create interface VPC endpoints (SSM, CloudWatch, KMS, STS) so a private host with no internet route stays manageable. Set false for the public lab to save cost."
}

variable "enable_ecr_pull" {
  type        = bool
  default     = true
  description = "Create ECR interface endpoints and grant read-only ECR access so the private host can pull mirrored images. Requires enable_interface_endpoints."
}

variable "access_log_bucket" {
  type        = string
  default     = ""
  description = "Existing central S3 bucket for server access logs of the backup bucket. Leave empty to rely on CloudTrail S3 data events."
}
