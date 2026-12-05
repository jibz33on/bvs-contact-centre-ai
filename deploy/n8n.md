# Private acknowledgement email deployment

This adds n8n 3.4.4 beside the backend on the existing Lightsail server. The backend reaches `http://n8n:5678` through the `acknowledgements` Docker bridge. The web container has no connection to that bridge. n8n has no published host port or Caddy route. The bridge permits outbound Gmail SMTP.

The instance has 2 GB RAM. The read-only check on 5 December 2026 reported 1,905 MiB usable RAM, 1,244 MiB available, backend usage of 103 MiB and web usage of 12 MiB. n8n has a 768 MiB container ceiling, including a 512 MiB Node heap ceiling. The pinned image reached readiness locally at about 562 MiB under these limits. The limits are not a prediction of live usage. Swap is excluded from the n8n allowance. Recheck `free -m` before starting it. If the available memory cannot accommodate n8n and the existing workload, stop and report the measurements.

## 1. Prepare the server-only settings

Connect from the laptop using the existing SSH port and key.

```sh
ssh -p 2222 -i ~/.ssh/bvs-demo-lightsail.pem ubuntu@3.216.245.216
cd /home/ubuntu/bvs-contact-centre-ai
free -m
umask 077
nano deploy/n8n.env
```

Enter these settings privately, replacing the encryption-key placeholder yourself. The same template is committed as `deploy/n8n.env.example`.

```dotenv
N8N_ENCRYPTION_KEY=<long-random-encryption-key>
N8N_HOST=localhost
N8N_PORT=5678
N8N_LISTEN_ADDRESS=0.0.0.0
N8N_PROTOCOL=http
N8N_EDITOR_BASE_URL=http://localhost:5679/
WEBHOOK_URL=http://n8n:5678/
N8N_SECURE_COOKIE=false
GENERIC_TIMEZONE=Asia/Dubai
TZ=Asia/Dubai
```

```sh
chmod 600 deploy/n8n.env
```

Keep this encryption key stable and back it up privately with the `n8n_data` volume. The volume contains SQLite, workflows, the owner account and encrypted SMTP/Header Auth credentials. The encryption key differs from the webhook secret. Gmail credentials and the webhook secret are entered in n8n by the operator.

The editor uses HTTP only on laptop localhost inside the SSH tunnel. Port 5679 avoids the local n8n instance already using 5678. Keep acknowledgement sending disabled by leaving `N8N_ACK_WEBHOOK_URL` unset or empty until step 5.

Create `deploy/n8n.env` before approving the push, because the existing auto-deploy timer can deploy after CI passes. No push is part of preparing this change.

## 2. Deploy after the push is approved

Once the commit is available on the remote, the existing auto-deploy timer can deploy it after CI. To deploy manually on the server:

```sh
cd /home/ubuntu/bvs-contact-centre-ai
git pull --ff-only
./deploy/deploy.sh
docker compose ps n8n
docker stats --no-stream --format '{{.Name}} {{.MemUsage}}'
```

The script checks all required env files, restricts their permissions, validates Compose quietly, and waits up to 120 seconds for service health. It retains the existing `DEPLOY_REF` path used by auto-deploy. The backend remains usable while email is disabled.

n8n should show `healthy`. If it restarts or exceeds the available memory budget, stop n8n with `docker compose stop n8n` and report the measurements. The data volume survives stopping or recreating the container.

## 3. Open the editor through an SSH tunnel

Run these commands in a laptop terminal. They obtain the container's current private IP without reading env files or credentials, then open the tunnel.

```sh
N8N_IP=$(ssh -p 2222 -i ~/.ssh/bvs-demo-lightsail.pem ubuntu@3.216.245.216 'cd /home/ubuntu/bvs-contact-centre-ai && docker inspect --format "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}" "$(docker compose ps -q n8n)"')
ssh -p 2222 -i ~/.ssh/bvs-demo-lightsail.pem -N -o ExitOnForwardFailure=yes -L "127.0.0.1:5679:${N8N_IP}:5678" ubuntu@3.216.245.216
```

Keep that terminal open and visit `http://localhost:5679`. Run the IP lookup again after recreating the container. Complete the n8n owner-account setup privately.

## 4. Import and configure the workflow

1. In the private editor, create a workflow and use **Import JSON** to upload `workflows/bvs-acknowledgement.json` from the laptop checkout. Import once to avoid duplicate webhook paths.
2. Open **Send acknowledgement**. Create or select a Gmail SMTP credential. Enter the SMTP user `<gmail-mailbox>` and app password `<gmail-app-password>` privately. Use `smtp.gmail.com` with port `465` and SSL/TLS enabled. Run the credential connection test.
3. Set **From Email** to `<gmail-mailbox>`. Keep **To Email** as `={{ $json.body.email }}`. Keep the supplied subject, plain-text body and disabled n8n attribution.
4. Open **Acknowledgement webhook**. Keep POST, path `bvs-acknowledgement`, Header Auth and **Using Respond to Webhook Node**.
5. Create a Header Auth credential with **Name** `X-BVS-Webhook-Secret` and **Value** `<webhook-secret-you-enter-privately>`. This value must match the backend setting in step 5.
6. Save and publish/activate **BVS acknowledgement email**. Use its production webhook, not the temporary test webhook.

Compose disables saving successful, failed, manual and in-progress execution payloads because webhook input includes customer contact details and the authentication header. Keep those settings when editing the workflow. Delivery is checked at the test inbox. No automatic retry is made after an ambiguous failure, since the email may already have been sent.

## 5. Enable the backend

Privately add these two lines to the server's `backend/.env`:

```dotenv
N8N_ACK_WEBHOOK_URL=http://n8n:5678/webhook/bvs-acknowledgement
N8N_WEBHOOK_SECRET=<same-webhook-secret-as-the-n8n-header-auth-credential>
```

Then recreate the backend to load them:

```sh
cd /home/ubuntu/bvs-contact-centre-ai
docker compose up -d --no-deps backend
```

Use a fresh live chat with an authorised test mailbox and open a ticket. Confirm exactly one acknowledgement reaches that inbox, with the correct first name, topic, team and reply time. Follow up in the same chat to check that the ticket does not trigger another email. Real case lookups use the existing database email, so choose a test record whose destination you control.

To disable sending, clear `N8N_ACK_WEBHOOK_URL` privately and recreate the backend with the same command. Chat continues normally when sending is disabled or n8n is unavailable.

## References

The pinned version and installation settings were checked against the official release and hosting documentation. [n8n 3.4.4 release](https://github.com/n8n-io/n8n/releases/tag/n8n%403.4.4), [Docker installation](https://docs.n8n.io/hosting/installation/docker/), [execution-data settings](https://docs.n8n.io/hosting/configuration/environment-variables/executions/).
