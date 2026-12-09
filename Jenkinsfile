pipeline {
  agent any

  options {
    disableConcurrentBuilds()
    skipDefaultCheckout()
  }

  triggers {
    pollSCM('H/2 * * * *')
  }

    environment {
    PATH = "/usr/local/bin:/opt/homebrew/bin:/Applications/Docker.app/Contents/Resources/bin:${env.PATH}"
    IMAGE_NAME = 'iot-dashboard'
    CONTAINER_NAME = 'iot-dashboard'
  }

  stages {
    stage('Checkout') {
      steps {
        checkout scm
      }
    }

    stage('Syntax & Test') {
      steps {
        sh '''
          docker run --rm \
            -v "$WORKSPACE:/app:ro" \
            -w /app \
            python:3.12-slim \
            sh -c '
              pip install --no-cache-dir -r requirements.txt &&
              PYTHONPYCACHEPREFIX=/tmp/pycache python -m py_compile app.py mqtt_store.py investigate_mqtt.py tests/test_app.py tests/test_mqtt_store.py agent/agent.py &&
              DISABLE_MQTT=1 python -m pytest -v -p no:cacheprovider &&
              DISABLE_MQTT=1 python -c "from app import app; c = app.test_client(); assert c.get(chr(47)).status_code == 200; assert c.get(chr(47) + \"health\").status_code == 200"
            '
        '''
      }
    }

    stage('Build') {
      steps {
        sh 'docker build -t $IMAGE_NAME:$BUILD_NUMBER -t $IMAGE_NAME:latest .'
      }
    }

    stage('Deploy') {
      steps {
        sh '''
          docker rm -f $CONTAINER_NAME || true
          docker run -d \
            --name $CONTAINER_NAME \
            --restart unless-stopped \
            -e MQTT_BROKER=${MQTT_BROKER:-192.168.232.253} \
            -e MQTT_PORT=${MQTT_PORT:-1883} \
            -p 127.0.0.1:5050:5000 \
            $IMAGE_NAME:$BUILD_NUMBER
        '''
      }
    }

    stage('Verify') {
      steps {
        sh '''
          sleep 3
          curl --fail \
            --retry 10 \
            --retry-delay 2 \
            --retry-all-errors \
            --connect-timeout 5 \
            --max-time 10 \
            http://127.0.0.1:5050/health
          curl --fail \
            --connect-timeout 5 \
            --max-time 10 \
            http://127.0.0.1:5050/api/sensors
        '''
      }
    }
  }

  post {
    success {
      echo 'IoT Dashboard deployed and verified successfully.'
    }
    failure {
      echo 'Pipeline failed. Check container logs.'
      sh '''
        docker ps -a --filter name=$CONTAINER_NAME
        docker logs --tail 50 $CONTAINER_NAME || true
      '''
    }
  }
}
