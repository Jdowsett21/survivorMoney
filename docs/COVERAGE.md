# Blueprint coverage and remaining integrations

| Blueprint component | Implementation | Limit |
| --- | --- | --- |
| Six roles / single ledger | Role-specific stages, SQLite events, cards, trials, jobs and orders | One deterministic service, not six autonomous model identities or a Grok group chat |
| Scout web/X/filings | Optional xAI web/X tool adapter; sourced Alpaca news | Credentials/model required; no SEC-specific parser; API adapters not account-tested |
| Analyst hypothesis cards | Up to ten known strategy-template cards | Model research is retained separately as unreviewed; does not automatically compile new alpha |
| Quant strategy files | Three reviewed templates with at most three parameters | No arbitrary code generation/execution; add templates through reviewed commits |
| Skeptic | Five-year history checks, 70/30 rolling tests, DSR approximation, t-stat, drawdown and trade gates | Statistical assumptions and data provenance require independent review |
| Point-in-time/delisted universe | Checksum manifests and fail-closed attestations | Vendor dataset and dynamic historical universe engine are not supplied |
| Risk | Volatility target, regimes, sizing, cash/capacity limits and persistent stops | Sampled risk checks; gaps and outages can exceed limits |
| Paper orders | Local simulation and Alpaca paper bracket orders | No credentials present; no external orders tested or placed |
| Thirty-day paper qualification | Paper start timestamp and age in brief | Automatic per-strategy paper/OOS reconciliation and promotion are not implemented |
| Live approval cards | No live execution exists | Future live orders require a separate reviewed approval workflow |
| Routines and morning brief | DST-aware worker, persistent jobs, dashboard | No external notification delivery; host uptime must be supplied |
| Vault and withdrawal restrictions | Environment-variable references; no transfer endpoints | Configure secrets/permissions in account and host settings |

This is a usable paper research foundation. It is not a claim that the entire promotional vision is already connected, validated, profitable, or hosted continuously.
