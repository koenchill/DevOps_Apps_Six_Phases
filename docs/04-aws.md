# Phase 4 AWS Staging with Terraform and Ansible

Use a dedicated AWS sandbox. Confirm the active account, Region, cost owner, and permissions for EC2, VPC and the instance role. Prepare a regional Amazon Linux 2023 x86_64 AMI ID, an EC2 key pair and your current source IPv4 /32. This example gives the EC2 instance a public IPv4 with TCP 22 limited to that source. The API stays on loopback. The instance profile enables Systems Manager if the AMI has a functioning agent and access to the service endpoints.

```bash
cp infra/terraform/lab.tfvars.example infra/terraform/lab.tfvars
```

Edit lab.tfvars. Then run the plan with an authenticated AWS session. Review the account and expected resources before applying.

```bash
terraform -chdir=infra/terraform init
terraform -chdir=infra/terraform validate
terraform -chdir=infra/terraform plan -var-file=lab.tfvars -out=lab.tfplan
terraform -chdir=infra/terraform apply lab.tfplan
terraform -chdir=infra/terraform output -raw public_ip
```

Keep the state and plan in private storage. This lab uses local state. The second clean checkout uses the same protected state if it manages the same infrastructure. For a full rebuild, tear down the first environment after retaining the evidence and any wanted data.

Install Ansible, fill in inventory.ini from the example, and put the private key in your normal SSH location. Confirm the host key using your approved verification process. Obtain the Linux x86_64 Compose v2.32.4 release checksum from the official Docker Compose release. Use the successful GHCR digest from Phase 3 and a new random alphanumeric PostgreSQL password.

```bash
cd infra/ansible
cp inventory.ini.example inventory.ini
cp vault.yml.example vault.yml
ansible-vault encrypt vault.yml
ansible-vault edit vault.yml
ansible-galaxy collection install -r requirements.yml
ansible-playbook -i inventory.ini deploy.yml --ask-vault-pass
ansible-playbook -i inventory.ini deploy.yml --ask-vault-pass
```

If you use a private image, configure the approved read-only GHCR login for root on the deployment host first. Review the second Ansible run for unexpected changes. From your workstation, forward a local port, then run `bash scripts/smoke.sh http://127.0.0.1:18080` from the repo root in a second terminal.

```bash
ssh -N -L 18080:127.0.0.1:8080 ec2-user@YOUR_EC2_PUBLIC_IP
```

After preserving evidence, use `terraform -chdir=infra/terraform plan -destroy -var-file=lab.tfvars` from the repo root. Review the listed resources before running `terraform -chdir=infra/terraform destroy -var-file=lab.tfvars`. Tag the verified project `v0.4.0-aws`.
