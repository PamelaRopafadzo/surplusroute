#!/bin/bash
# EC2 user data for Ubuntu 24.04: installs Docker, starts SurplusRoute and loads the demo data.
# Progress: sudo tail -f /var/log/surplusroute-setup.log   (about 10 minutes on a t3.medium)
set -euo pipefail
exec > /var/log/surplusroute-setup.log 2>&1

# 2 GB of swap as a safety margin for the image builds
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo "/swapfile none swap sw 0 0" >> /etc/fstab

apt-get update
apt-get install -y docker.io docker-compose-v2 git python3
systemctl enable --now docker

git clone https://github.com/PamelaRopafadzo/surplusroute.git /opt/surplusroute
cd /opt/surplusroute

# Fresh random secrets on the server; nothing secret is stored in the repository
cp .env.example .env
for key in POSTGRES_PASSWORD RABBITMQ_PASSWORD JWT_SECRET ADMIN_PASSWORD; do
  sed -i "s/^${key}=.*/${key}=$(openssl rand -hex 24)/" .env
done

docker compose -f docker-compose.yml -f docker-compose.aws.yml up -d --build

for i in $(seq 120); do
  curl -sf http://localhost/api/health/auth > /dev/null && break
  sleep 5
done
SURPLUSROUTE_API=http://localhost/api python3 scripts/seed_demo.py --publish-offers
echo "SurplusRoute is running"
