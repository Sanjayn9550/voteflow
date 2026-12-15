pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
        buildDiscarder(logRotator(numToKeepStr: '10'))
    }

    // Local Jenkins usually isn't reachable from GitHub, so poll for changes.
    triggers {
        pollSCM('H/2 * * * *')
    }

    parameters {
        booleanParam(name: 'PUSH_TO_DOCKERHUB', defaultValue: false,
                     description: 'Push images to Docker Hub (needs credentials with id "dockerhub-creds")')
        string(name: 'DOCKERHUB_USER', defaultValue: 'local',
               description: 'Docker Hub username/namespace used in image names')
    }

    environment {
        COMPOSE_PROJECT_NAME = 'voteflow'
        IMAGE_TAG            = "${env.BUILD_NUMBER}"
        DOCKERHUB_USER       = "${params.DOCKERHUB_USER}"
        APP_PORT             = '8090'
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
                sh 'git log -1 --oneline'
            }
        }

        stage('Backend tests') {
            steps {
                // Tests run inside a throwaway image, so the Jenkins host needs no Python setup.
                sh '''
                    docker build -t voteflow-backend-test:${BUILD_NUMBER} backend
                    docker run --rm voteflow-backend-test:${BUILD_NUMBER} python -m pytest -q
                '''
            }
        }

        stage('Build images') {
            steps {
                sh 'docker compose build'
            }
        }

        stage('Push images') {
            when { expression { params.PUSH_TO_DOCKERHUB } }
            steps {
                withCredentials([usernamePassword(credentialsId: 'dockerhub-creds',
                                                  usernameVariable: 'DH_USER',
                                                  passwordVariable: 'DH_PASS')]) {
                    sh '''
                        echo "$DH_PASS" | docker login -u "$DH_USER" --password-stdin
                        docker compose push backend frontend
                        docker logout
                    '''
                }
            }
        }

        stage('Deploy') {
            steps {
                // The real .env (passwords) is never in Git; Jenkins injects it from a secret file.
                withCredentials([file(credentialsId: 'voteflow-env', variable: 'ENV_FILE')]) {
                    sh 'cp "$ENV_FILE" .env && docker compose up -d --remove-orphans'
                }
            }
        }

        stage('Health check') {
            steps {
                sh '''
                    for i in $(seq 1 30); do
                        if curl -fsS http://localhost:${APP_PORT}/api/health | grep -q '"status":"ok"'; then
                            echo "VoteFlow is healthy"; exit 0
                        fi
                        echo "Waiting for VoteFlow... ($i/30)"; sleep 5
                    done
                    docker compose ps
                    docker compose logs --tail=50
                    exit 1
                '''
            }
        }
    }

    post {
        success { echo "Deployed VoteFlow build #${env.BUILD_NUMBER} at http://localhost:8090" }
        failure { echo 'Pipeline failed - check the stage logs above.' }
        always  {
            sh 'rm -f .env'
            sh 'docker image prune -f || true'
        }
    }
}
