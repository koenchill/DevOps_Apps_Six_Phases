pipeline {
  agent { label 'docker' }
  options {
    disableConcurrentBuilds()
    timeout(time: 20, unit: 'MINUTES')
    timestamps()
  }
  environment {
    OPS_HOST_PORT = "${18000 + (env.BUILD_NUMBER.toInteger() % 1000)}"
  }
  stages {
    stage('Python and Bash checks') {
      steps {
        sh '''#!/usr/bin/env bash
          set -euo pipefail
          ruff check app tests
          bash scripts/check.sh
          if command -v shellcheck >/dev/null 2>&1; then
            shellcheck scripts/*.sh
          fi
        '''
      }
    }
    stage('IaC and Helm checks') {
      steps {
        sh '''#!/usr/bin/env bash
          set -euo pipefail
          if command -v terraform >/dev/null 2>&1; then
            terraform -chdir=infra/terraform fmt -check
            terraform -chdir=infra/terraform init -backend=false -input=false
            terraform -chdir=infra/terraform validate
          fi
          if command -v helm >/dev/null 2>&1; then
            helm lint deploy/helm/ops-status
            helm lint deploy/helm/ops-status -f deploy/helm/ops-status/values-prod.yaml
          fi
        '''
      }
    }
    stage('Security scan') {
      steps {
        sh '''#!/usr/bin/env bash
          set -euo pipefail
          if command -v trivy >/dev/null 2>&1; then
            trivy config --severity HIGH,CRITICAL --exit-code 1 .
            trivy fs --scanners vuln,secret --severity HIGH,CRITICAL --exit-code 1 .
          else
            echo "trivy not installed on this agent; GitHub security.yml remains the gate"
          fi
        '''
      }
    }
    stage('Compose integration test') {
      steps {
        sh 'bash scripts/integration.sh'
      }
    }
  }
  post {
    always {
      cleanWs()
    }
  }
}
