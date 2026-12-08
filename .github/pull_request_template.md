## Summary

Describe the change, the operational impact, and any rollback considerations.

## Verification checklist

- [ ] `ruff check app tests` and `bash scripts/check.sh` pass
- [ ] `shellcheck scripts/*.sh` passes
- [ ] `terraform -chdir=infra/terraform fmt -check` and `validate` pass (if Terraform changed)
- [ ] `helm lint` and `helm template` pass for both default and `values-prod.yaml` (if Helm changed)
- [ ] `trivy config --severity HIGH,CRITICAL .` passes with zero findings
- [ ] No secrets, `.env` files, Terraform state, or database dumps are committed
