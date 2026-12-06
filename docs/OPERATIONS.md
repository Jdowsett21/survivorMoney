# Operations and continuous hosting

## Codex workspace

The repository is self-contained and runs on the selected Codex Cloud machine:

```sh
cd /workspace/survivorMoney
python -m desk.cli run --host 0.0.0.0 --port 3000
```

Connect the private GitHub repository in **Settings → Codex Cloud → Environments**, select `main`, and mount it at `survivorMoney`. Use the command above as the project run command. Configure paper credentials as secrets, not direct text in the repository. This Default chat's machine is a workspace, not evidence of a saved reusable configuration or guaranteed continuous uptime. Promote/publish a saved configuration when the UI offers it; future chats must be checked against that saved version.

A running process stops when its host is suspended or destroyed. `nohup`, an open chat, or a scheduled Codex task does not guarantee a 24/7 broker monitor. For uninterrupted operation, put this worker on an always-on VM/container host and use Codex for development and review. Docker's restart policy handles a container restart, not the disappearance of its host. This project does not provision paid infrastructure.

## Dedicated always-on host

The included `compose.yaml` binds its dashboard to localhost and persists state/data in named volumes:

```sh
cp .env.example .env
# Fill .env through a secret manager or protected local editor; chmod 600 .env.
docker compose up -d --build
docker compose logs --tail=100 desk
```

Container runs as uid 10001. Back up both volumes and the reviewed mandate. Restrict the host's network access to your account’s needs; use an authenticated reverse proxy if sharing the dashboard. Do not expose port 3000 publicly without access control. Prefer private SSH forwarding for personal monitoring. No public preview is automatically opened.

Alternatively, install under `/opt/survivorMoney`, create an unprivileged `desk` user, create writable `state` and `data` directories, install `deploy/desk.service`, and put secrets in `/etc/survivorMoney.env` (root-owned, mode 600). Review paths and Python availability before enabling the service. These files are provided; no external host has been provisioned or service installed.

## Schedule (America/New_York, DST-aware)

| Time | Owner | Outcome |
| --- | --- | --- |
| 22:00 | Chief of Staff | Night plan, at most ten ideas |
| 22:10 | Scout / Analyst | Optional sourced research and bounded template cards |
| 00:30 | Quant | Register template handoffs |
| 02:00 | Skeptic | Walk-forward tests and all-trial gate refresh |
| 05:30 | Risk | Check regimes and size survivors |
| 06:30 | Chief of Staff | Persist morning brief |
| 07:00 | Chief of Staff | Mark brief ready in journal/dashboard |
| 09:35 weekdays | Risk / paper desk | Revalidate and consider paper orders |

Monitoring polls every 30 seconds while the worker is running. There is no email, Slack, phone push or chat posting integration; briefs and critical events appear in the dashboard and SQLite journal. Configure external health monitoring before unattended paper execution. `/healthz` checks heartbeat freshness, not data or broker readiness; also inspect halted state, job failures and credentials.

Jobs are claimed before work starts. A crash leaves an incomplete record; it will **not** blindly retry. On restart, due research jobs run once, while execution more than 15 minutes late is skipped. Review failed jobs with SQLite or the journal; rerun the relevant one-off command after stopping the worker. Job records are retained, not truncated.

## Stop, recovery and backups

1. Stop entries with the persistent halt command. To stop the process, send SIGTERM or stop the service; shutdown alone does not flatten positions.
2. `halt REASON --flatten` cancels and requests closure for all positions in the dedicated paper account. Verify the broker afterward. Exchange outages, closed markets or API failures can leave exposure; a logged request is not a confirmed fill.
3. If a submission is ambiguous, inspect the `client_order_id` at Alpaca and run `reconcile`. Never delete a pending row and resubmit blindly.
4. Fix the cause, review account, orders, risk configuration and journal, then use `resume --acknowledge`. A breached daily stop/drawdown blocks resuming.
5. Back up SQLite with its backup API or SQLite `.backup`, including the data manifests. Copying only the database while WAL is active can lose recent writes. Protect backups like financial records.

The journal is auditable but not cryptographically tamper-proof. Anyone with filesystem access can edit it. Separate service credentials and account permissions are the actual boundary; the six roles share a process and are not sandboxed identities.

## Before live use

There is no live adapter in this project. Thirty calendar days of paper records, adequate executed trades, an independently reviewed comparison against OOS performance (Sharpe at least half the tested value and no deeper drawdown), and explicit approval for **each** live order are prerequisites in the source blueprint. A future implementation must enforce those conditions outside model prompts. Paper success does not establish a profitable live strategy.
