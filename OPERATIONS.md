# Aegis deployment and release checks

This branch adds a single-host deployment candidate. Run the demo only on loopback with fictional data. Do not expose server.py, reuse a demo database or deploy a gateway that holds an unrestricted fallback credential.

## Architecture

The HTTPS edge routes sign-in traffic to OAuth2 Proxy and API traffic to FastAPI. Each human request sends its cookie to the internal session verifier. The API accepts identity and group information only from that verifier. The edge does not publish the verifier endpoint, database, or app port. Trusted tool adapters call the same HTTPS endpoint with a per-agent key. SQLite uses a local persistent volume and serializes policy writes with approval redemptions. Prometheus scrapes internal counters. No external AI provider is required.

### Infrastructure prerequisites

Use a Linux server with Docker Engine and the Compose plugin, a DNS hostname, a certificate with its chain and private key, and a reachable Keycloak realm. Keep the host clock synchronized. Restrict administrative host access. Use encrypted local storage. The app is a single instance and the database must not be shared over a network filesystem.

1. In Keycloak create a confidential OIDC client named `aegis` with standard authorization code flow and S256 PKCE. Configure the single exact redirect URI `https://YOUR_HOST/oauth2/callback`. Disable direct password grants and implicit flows. Require MFA and verified email. Use a dedicated realm or restrict client assignment.
2. Create an OIDC client scope named `groups`. Add a Group Membership mapper to the ID token with claim name `groups`, full paths off. Assign this scope and the profile and email scopes to the client. Keep tokens small. Set the client audience to include `aegis`. Use distinct users for administration and approvals.
3. Grant exactly one recognized group per user. Start with one `aegis-platform` user. Create companies in the console, then use the displayed numeric company ID in group names. Multiple recognized roles fail closed. Keep realm administrators separate from application operators.

| Group | Access |
| --- | --- |
| aegis-platform | Create companies and manage all tenants. Cannot approve requests. |
| aegis-1-operator | Configure company 1, agents, grants, keys, rules and pauses. Cannot approve. |
| aegis-1-reviewer | Read company 1 and decide its live requests. |
| aegis-1-auditor | Read and export company 1 history. |

Company membership is based on numeric IDs. Keep each deployment paired with its own realm/client groups. Never point an empty or restored database at the wrong identities. Role changes may take up to the remaining cookie lifetime to propagate. For an urgent response pause the agent, revoke its key and disable the compromised identity.

### Start in staging

Use a protected environment file outside this checkout, readable only by its owner. Inject secrets from your organization's secret store. The variables below are names and examples only.

| Variable | Value |
| --- | --- |
| AEGIS_HOST | Fully qualified DNS hostname without scheme or path |
| TLS_DIR | Absolute directory containing fullchain.pem and privkey.pem |
| ISSUER | https://id.example.org/realms/governance |
| EMAIL_DOMAIN | Verified company email domain |
| CLIENT_SECRET | Keycloak client secret |
| COOKIE_SECRET | Random 32-byte key, URL-safe base64 encoded |

Generate the cookie key in a private session with `python -c "import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"`. Environment secrets can be inspected by host administrators. Do not log or commit them.

```sh
docker compose --env-file /etc/aegis/runtime.env config --quiet
docker compose --env-file /etc/aegis/runtime.env up --build -d
docker compose --env-file /etc/aegis/runtime.env ps
docker compose --env-file /etc/aegis/runtime.env exec edge nginx -t
docker compose --env-file /etc/aegis/runtime.env exec prometheus promtool check config /etc/prometheus/prometheus.yml
```

Visit the HTTPS hostname and sign in. Verify that anonymous visits trigger authentication and forged identity headers cannot open the console. The public edge must return 404 for /metrics, /ready and /oauth2/auth. Test sign-out, token expiry and role removal. Prometheus is bound to host loopback on port 9090. Connect an Alertmanager before production and verify delivery. Reload NGINX after renewing TLS or replacing upstream containers.

## Exercise a complete decision

1. Register a test agent. Under Manage → Permissions set model ID `team/model-v1`, quota 10 and only Send email. Set its company policy to Review. All new company rules start blocked. Risk is a reporting label.
2. Rotate that agent's gateway key. Inject it as AEGIS_KEY in an isolated trusted client and AEGIS_ORIGIN as the full HTTPS origin without a trailing slash. Install requirements.txt and run `python guarded_client.py`. The example prints an authorized mock action and sends no email.
3. Within two minutes, use a separate reviewer account to approve the exact request. Confirm the gateway executes once. Confirm repeated redemption fails, other companies cannot see it, revocation invalidates the key, and the audit history records the operator and reviewer.
4. The trusted adapter derives the real model, data classification, action and arguments. Never accept these assertions from a model. It must hold the only downstream credentials and prevent alternate network paths. The platform does not inspect prompt contents, discover unmanaged agents or verify downstream outcomes. Bind the request to a stable operation ID, persist that ID across retries, and enforce idempotency downstream. Stop on every timeout, malformed response or non-Allow result.
5. The six action names are fixed in server.py. Only public and internal data classifications pass the gateway. The quota counts unique evaluations reaching company rules per UTC day, including denied policy checks. Requests expire after 24 hours. Gateway keys expire after 30 days. Company rule changes and pauses invalidate outstanding approvals company-wide. Grant and key changes invalidate that agent's approvals. A pause cannot recall an in-flight action.

## Operations and recovery

- Use only redacted summaries. Data in SQLite and exports is plaintext. Database triggers resist ordinary event updates and deletes. A host administrator can still rewrite history. Stream events from the authenticated history endpoint in 500-row pages with an increasing after cursor to an independently protected archive. Monitor archive lag, disk growth, and retention. Dashboard activity is capped at 50,000 recent events and includes policy simulations.
- Schedule snapshots to a separate encrypted mount. Example with the app volume mounted read-only in a maintenance container and a writable backup mount outside the app follows. Use the actual volume name and a fresh destination each time.

```sh
docker run --rm --network none --user 10001:10001 -v aegis_state:/data:ro -v /srv/aegis-backups:/backup -v "$PWD/backup.py:/backup.py:ro" python:3.13-slim python /backup.py /data/control.db /backup/staging-001.db
```

- Restore into a fresh isolated volume with the service stopped. Copy only a verified snapshot as control.db, owned by UID 10001. Never combine it with old WAL files. Keep external tool access disabled. Start the matching application revision. Verify integrity and tenant mappings, pause each company, rotate all gateway keys, reconcile previously executed operations against downstream idempotency records, then resume deliberately. Practice this before any live rollout.
- For rollback stop traffic, preserve a fresh snapshot and deployment logs, and restore the previous compatible image and volume together. Never delete the original volume during recovery.
- Release gates include fresh dependency and image vulnerability scans, immutable image digests and dependency locks, TLS and Keycloak integration tests, role separation, gateway bypass tests, load and outage tests, alert delivery, backup restoration, audit retention and security review. Set measurable availability and recovery targets with owners. This configuration provides no automatic database failover.

