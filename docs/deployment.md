# Deployment on AWS

SurplusRoute runs on one EC2 server with Docker Compose: the same 13 containers
as on a laptop. A new AWS account on the Free plan receives promotional credits,
which cover a small server for the weeks around a demonstration.

## What is deployed

| Item | Choice | Why |
|---|---|---|
| Server | EC2 `t3.medium` (2 vCPU, 4 GB), Ubuntu 24.04, 20 GB disk | the 13 containers need about 2–3 GB of memory; 2 GB of swap is added as a margin |
| Start-up | `infra/aws/user-data.sh` (EC2 user data) | installs Docker, clones this repository, creates random passwords, starts the system and loads the demo data |
| Ports | `docker-compose.aws.yml` publishes the gateway on port 80 | |
| Firewall | security group: inbound **TCP 80 only** | databases, RabbitMQ, Consul, Redis and Traefik's dashboard stay unreachable from the internet |
| Cost control | AWS Budget with an e-mail alert; stop the server when not needed | |

## Steps

1. **Budget first.** Billing and Cost Management → Budgets → create a cost budget
   (for example USD 10 per month) with an e-mail alert at 80%.
2. **Launch the server.** EC2 → Launch instance:
   - Name `surplusroute`, image *Ubuntu Server 24.04 LTS*, type `t3.medium`.
   - Key pair: *Proceed without a key pair* (EC2 Instance Connect works without one).
   - Network: create a security group allowing **HTTP (port 80) from anywhere** only.
   - Storage: 20 GB gp3.
   - Advanced details → User data: paste the contents of `infra/aws/user-data.sh`.
3. **Wait about 10 minutes**, then open `http://<public IPv4 address>` and sign in
   with a demo account (password `Demo-Pass-2026`).
4. To follow the set-up, connect with *EC2 Instance Connect* and run
   `sudo tail -f /var/log/surplusroute-setup.log`. The admin password is in
   `/opt/surplusroute/.env` (`sudo grep ADMIN /opt/surplusroute/.env`).

## Updating

```bash
cd /opt/surplusroute && sudo git pull
sudo docker compose -f docker-compose.yml -f docker-compose.aws.yml up -d --build
```

## Costs and stopping

A running `t3.medium` costs roughly USD 1–1.5 per day (check the EC2 pricing page for your region) including its public IPv4
address and disk, which the Free plan's credits cover for the demonstration
period. **Stop** the instance when it is not needed (only the disk is charged
while stopped) and **terminate** it after grading.

## Limitations of this deployment

- One server: no high availability; the services are not replicated.
- HTTP only, on the server's IP address: HTTPS would need a domain and a certificate (for example a load balancer with AWS Certificate Manager).
- The demo accounts and their password are public, which is acceptable only because all data is synthetic.
- The database lives on the server's disk; a production set-up would use Amazon RDS for PostgreSQL and Amazon MQ for RabbitMQ.
