# Review artifacts

Notes produced by the agent review team. Each file is an independent
end-to-end review of one surface of the repository:

| File | Scope |
| --- | --- |
| `backend.md` | Django apps, API, auth, payments, migrations, tests |
| `frontend.md` | Next.js app, auth flow, API client, components |
| `docs-ops.md` | README, SECURITY, CONTRIBUTING, env, Docker, CI, scripts |
| `architecture.md` | Module boundaries, dead code, agentic readiness |

Findings use the format `ID | severity | file:line | evidence | fix`.
The consolidated, prioritized list lives in `MASTER-FINDINGS.md`.
