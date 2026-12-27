# Aegis AI Governance

## Deployment candidate

See [OPERATIONS.md](OPERATIONS.md) for the HTTPS deployment with Keycloak, OAuth2 Proxy, NGINX, FastAPI, SQLite and Prometheus. Use the deployment entry point `service:app` with the supplied Compose configuration. The deployment starts empty with deny-by-default policies, named roles, per-agent grants and operation-bound approvals. Use `guarded_client.py` with this deployment.

For development use Python 3.13, install `requirements.txt` in a virtual environment and run `python -m unittest -v`. The service tests substitute a local session verifier. Validate actual identity, TLS, backup and monitoring integrations in staging before release.

## Local demonstration only

A single-machine pilot for testing governance across companies. Python 3.13, no additional packages. Extract the archive into a writable folder.

## Run

Run `python server.py` from the extracted folder. Keep the terminal open. If the browser does not open, copy the private startup URL from the terminal. The group key changes at restart. Do not share it. Use Ctrl+C to stop. To run with a separate empty database, stop the demo and run `python server.py --clean`. This reuses the separate database on subsequent starts. Neither command resets existing data.

## Try it

1. The demo seeds 18 agents across four fictional companies. Choose a company from the top menu. Dashboard activity includes demo and simulation decisions in rolling 24-hour buckets. The dashboard and export use up to the latest 50,000 events. Click Refresh for updates.
2. Choose Policies → Test action. Test Read records, Send email and Export data for an active agent. The defaults allow, request review and block respectively. Unknown actions are denied. Test approvals cannot be redeemed by a gateway.
3. In Approvals, review a request. In Audit log, filter by result or search by company, agent or detail. Export JSON saves matching records. Protect the export.
4. In Agents → Manage, pause an agent. Repeat a read check. In Companies, pause all agents for one company. Pauses apply to subsequent checks. They cannot cancel an in-flight operation. Changing a rule, pausing or resuming invalidates every outstanding approval in that company.
5. Group admins can create companies and issue company admin keys from Companies. Use a separate private browser session at http://127.0.0.1:8765/ and enter that key. Company admins can change their own rules, manage agents, issue gateway keys, review actions and read their own events. One active key per company and per gateway. Rotation replaces it.
6. Run `python -m unittest -v` for the isolated test suite.

## Connect a test gateway

Use Agents → Manage → Rotate gateway key with a disposable demo agent. Provide this secret in the AEGIS_KEY environment variable to a trusted local process running `python gateway.py`. Refresh Approvals and approve the welcome message within two minutes. The example prints an authorized mock delivery only. It sends no email. A timeout leaves a request that can be manually rejected or will expire.

The Integration page describes the JSON API. POST /evaluate with an agent bearer key, action (80 characters maximum) and detail (240 maximum). Only the exact decision Allow permits execution. Review returns a request ID. POST /redeem with the same key and request ID. Pending returns Review. Approved returns Allow once, with action and detail. Treat all other outcomes and errors as a stop. Expiration is 24 hours from submission. Never retry execution blindly. Use downstream idempotency for real tools.

## Boundaries

Keep this on loopback with synthetic data. The agent must have no direct tool credentials. Its trusted gateway must map actual tool operations to the six supported action names and enforce every decision. The pilot cannot discover unmanaged agents, intercept independent API calls or verify that an external operation completed. Risk labels are informational. Group administrators can access every company.

SQLite stores plaintext operational data locally. The audit trail is editable by anyone with database access. Roles use shared bearer keys without individual attribution or separation of duties. Restrict access to the machine and terminal. Keep secrets and personal data out of request details. Before a shared deployment add named SSO identities, reviewer separation, protected network transport, secret management, tamper-resistant external logging, retention rules, backups, pagination, rate limits and an independent security review.
