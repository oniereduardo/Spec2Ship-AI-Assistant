<h1><picture><source media="(prefers-color-scheme: dark)" srcset="docs/brand/spec2ship-logo-dark.svg"><img alt="Spec2Ship Project Assistant" src="docs/brand/spec2ship-logo-light.svg" width="295"></picture></h1>

> [Leer en español](README.md) · [Enterprise Architecture & Licensing](docs/ENTERPRISE.md) · [Getting Started (EN)](docs/getting-started.en.md) · [Guía de inicio (ES)](docs/getting-started.es.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Community License](LICENSE) · [Commercial License](LICENSE-COMMERCIAL.md)

**Spec2Ship Project Assistant** is an **AI-managed software project assistant**: it turns specifications into planned tasks, assigns them to AI agents (Claude Code, Antigravity, OpenCode, Cursor, Codex CLI, Gemini CLI, Windsurf, GitHub Copilot, or custom agents) and follows each one through to delivery, with plan approval, QA, and traceability across one or more interconnected repositories.

Key capabilities implemented today:
- **Cross-Project Relational Memory Graph (PostgreSQL 16 + SQLAlchemy 2 + Alembic):** connects projects, modules, operational rules, skills, and API contracts via canonical identities (`canonical_key`) and typed edges (`EXPOSES`, `CONSUMES`, `IMPLEMENTS`, `GOVERNED_BY`, `DEPENDS_ON`).
- **Polyglot Ingestion & API Managers / Swaggers:** Tree-sitter AST extractors, OpenAPI/Swagger/WSO2 integration with multi-IdP authentication stored in your OS credential store, breaking-change detection, live endpoint probing, and automatic task planning for missing endpoints.
- **Memory-First Local MCP Server (`/api/mcp`):** HTTP JSON-RPC 2.0 and stdio MCP server exposing 9 tools (`ContextBuilder` 1–3 hop context with guaranteed mandatory rules, hybrid RRF search, contract inspection, live endpoint testing, and node reading).
- **Mission Control Dashboard (React 18 + Vite 6 + SSE):** 2D Neural Memory Graph (`react-force-graph-2d` + `d3-force`) with real-time selective agent traffic pulses, radial SVG view, Kanban/Gantt board, plan approval, 5-section QA reports, multi-agent chat/handoffs, and configurable methodologies (`spec_driven`, `scrum`, `kanban`, `enterprise_hybrid`).

---

## Editions: Community Edition vs. Enterprise Edition

Spec2Ship strictly separates the individual **Community Edition** core from the commercial **Enterprise Edition** boundary controlled by `ORCH_EDITION` (`community` default | `enterprise`).

| Capability | Community Edition (Free · Individual / Noncommercial) | Enterprise Edition (Commercial · Teams & Organizations) |
| :--- | :--- | :--- |
| **License** | [PolyForm Noncommercial 1.0.0](LICENSE) | [Commercial License](LICENSE-COMMERCIAL.md) ([`backend/app/enterprise/LICENSE`](backend/app/enterprise/LICENSE)) |
| **Deployment** | Local-first on `127.0.0.1` with no login (`workspace_id='default'`, `user_id='default'`) | Centralized deployment (Docker / Kubernetes in VPC or Cloud) `[Roadmap / Enterprise]` |
| **Database** | Local PostgreSQL 16 (with SQLite rollback via `ORCH_USE_SQLITE=1`) | Centralized PostgreSQL 16 with per-workspace retention & secret-free multi-tenant export/import (foundations in `backend/app/enterprise/analytics/`) |
| **Multi-Workspace & RBAC** | Single local workspace (`default`) linking multiple local repositories; 7 role profiles (`architect`, `pm`, `backend_dev`, `frontend_dev`, `mobile_dev`, `qa_engineer`, `devops`) | **Preview, not functional yet:** multi-workspace isolation (`EnterpriseWorkspaceContextProvider`), PostgreSQL Row-Level Security (RLS) & full RBAC enforcement middleware `[Roadmap / Enterprise]` (see [docs/ENTERPRISE.md](docs/ENTERPRISE.md)) |
| **Authentication & SSO** | Local loopback middleware (`LocalOnlyMiddleware`), `X-Orchestrator-Client`, local Bearer token & browser pairing | OIDC/SAML config & local HS256 JWT verification (`/api/enterprise/auth/*`); session issuing disabled until the IdP ID token is validated (JWKS) `[Roadmap / Enterprise]` |
| **Memory Graph & Extensions** | 2D Neural Graph (`react-force-graph-2d` + `d3-force`), radial SVG view, `ContextBuilder` & portable RRF hybrid search | Extensions evaluation gate (`/api/enterprise/federation/extensions-gate`); native Apache AGE & `pgvector` HNSW `[Roadmap / Enterprise]` |
| **MCP & Contract Sync** | Local MCP server (`/api/mcp`, 9 tools), local Git `HEAD` watcher & on-demand API Manager/Swagger sync | Authenticated remote TLS/mTLS federated MCP server & Git push/PR webhooks `[Roadmap / Enterprise]` |
| **Audit & Support** | Local activity logs, task logs & QA reports | Immutable Audit Logs UI `[Roadmap / Enterprise]` & priority SLA support |

See [docs/ENTERPRISE.md](docs/ENTERPRISE.md) for full details on implemented Enterprise foundations vs. `[Roadmap / Enterprise]`.

---

## Quick Installation (Community Edition — Local)

### Prerequisites
- **macOS** or **Linux**. **Windows 10 22H2 / 11** is in testing: automatic or manual install, your choice (see below and [docs/windows-install.md](docs/windows-install.md), in Spanish). PostgreSQL 16 on Windows or WSL2: [docs/windows-postgresql-wsl2.md](docs/windows-postgresql-wsl2.md).
- **Git**, **Python 3.11+** (with `venv`), **Node.js 18+** (`npm`), and **PostgreSQL 16** on `localhost:5432` (optional SQLite fallback via `ORCH_USE_SQLITE=1`).

### One-line installer

**macOS & Linux** (Terminal):

```bash
curl -fsSL https://raw.githubusercontent.com/oniereduardo/Spec2Ship-Project-Assistant/main/install.sh | bash
```

**Windows** (PowerShell 5.1+; no need to run it as administrator):

```powershell
irm https://raw.githubusercontent.com/oniereduardo/Spec2Ship-Project-Assistant/main/install.ps1 | iex
```

It checks Python, Node.js, Git, PostgreSQL and WSL 2 and offers to install whatever is missing with `winget`. If something fails, it shows a link to [report the error](https://github.com/oniereduardo/Spec2Ship-Project-Assistant/issues/new?template=error-instalacion.yml) with the message already filled in, and another to the manual install. Prefer to install by hand on Windows? Follow the [step-by-step manual install](docs/windows-install.md#instalación-manual).

Options: `ORCH_ROOT=<folder>`, `ORCH_REPO=<git-url>`, `ORCH_PORT=<port>` (default `8000`), `--branch <branch>`, `--no-start`, `--no-path`.

### Manual setup with PostgreSQL 16 & Alembic (macOS & Linux)

> On Windows, follow the [manual install for Windows](docs/windows-install.md#instalación-manual).

```bash
git clone https://github.com/oniereduardo/Spec2Ship-Project-Assistant.git
cd Spec2Ship-Project-Assistant

python3 -m venv backend/.venv
backend/.venv/bin/pip install --upgrade pip
backend/.venv/bin/pip install -r backend/requirements.txt
(cd frontend && npm ci --no-audit --no-fund && npm run build)

psql -d postgres -c "CREATE DATABASE spec2ship;"
(cd backend && ORCH_DATABASE_URL="postgresql+psycopg://localhost:5432/spec2ship" .venv/bin/alembic upgrade head)

./start.sh         # backend + compiled dashboard on http://127.0.0.1:8000
./bin/orch-test    # full backend (isolated PG16) + frontend + i18n EN test suite
```

### Uninstall

Removes Spec2Ship from this machine: the `~/.ai-orchestrator` folder (code and data), autostart, the hooks and instructions it installed in your agents, its `spec2ship-memory-graph` MCP, the commit-protection git hooks (your own hooks are never touched), stored secrets, and what the installer left outside the folder. On Windows that is the `PATH` entry, the shortcuts and the scheduled task. On macOS and Linux it is the app or launcher, the `org`/`orch` links in `/usr/local/bin` and the `PATH` line in `~/.zshrc` or `~/.bashrc`. It asks for confirmation before deleting anything.

```powershell
# Windows (PowerShell)
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\.ai-orchestrator\app\uninstall.ps1"
```

```bash
# macOS and Linux
~/.ai-orchestrator/app/uninstall.sh
```

| Option (Windows · macOS/Linux) | What it does |
| :--- | :--- |
| `-DryRun` · `--dry-run` | Shows what would be removed, without touching anything |
| `-KeepData` · `--keep-data` | Keeps `~/.ai-orchestrator`: your projects, tasks, artifacts and backups. Reinstalling brings them back |
| `-DropDatabase` · `--drop-database` | Also drops the `spec2ship` PostgreSQL database (asks separately). Without it, the database is kept |
| `-Yes` · `--yes` | Does not ask |

`orch uninstall` does the same from any terminal (`--dry-run`, `--keep-data`, `--drop-database`, `--yes`). Python, Node.js, Git and PostgreSQL are never uninstalled. If you no longer need them, remove them from *Installed apps* (Windows), with `brew uninstall` (macOS) or with your package manager (Linux).

### Complexity, priority and plan approval

Every task has two independent axes:

| Axis | Decides |
| :--- | :--- |
| **Complexity** (low ≤ 2 h · medium 2–6 h · high 6–16 h · critical 16–40 h) | The time allotted and whether the plan needs your approval (Settings → "Require plan approval": high and critical complexity by default). |
| **Priority** (low · medium · high · critical) | The implementation order: critical → high → medium → low; at equal priority, higher complexity first (`orch next`). |

Tasks written by an agent always come with a plan, complexity and priority (`orch task new "Title" -f plan.md --complexity high --priority medium`), and no task starts without a plan. Agents classify them with `core-rules/05-task-classification-standard.md` and the `task-classification` skill.

Each task also has a **required role** (`developer`, `docs`, `devops`, `tester`…) and is assigned automatically to the **active** agent with that role; if that agent is inactive, to the available active agent, and never to a disabled one (whose tasks move to another agent). Several agents can work at once: a task in progress reserves its files and other agents check them with `orch files check` before modifying them (`core-rules/06-multi-agent-coordination-standard.md`).

---

## Dual Licensing

Spec2Ship Project Assistant operates under a **Dual Licensing** model (replacing its prior open-source license):

- **Community Edition:** Licensed under **[PolyForm Noncommercial License 1.0.0](LICENSE)** for individual, local-first, strictly noncommercial use.
- **Enterprise Edition:** Any corporate, commercial, organizational, multi-user, or centralized/VPC deployment—and any use of `ORCH_EDITION=enterprise`, [`backend/app/enterprise/`](backend/app/enterprise/LICENSE), or `frontend/src/enterprise/`—requires a valid **Commercial Enterprise License** under **[LICENSE-COMMERCIAL.md](LICENSE-COMMERCIAL.md)**.
- **Third-Party Notices:** See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
