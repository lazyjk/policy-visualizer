![Policy Visualizer](docs/assets/policy_visualizer_icon_package/policy_visualizer_github_banner_fixed_v2.svg)

Policy Visualizer turns an **Aruba ClearPass** or **Cisco ISE** policy export, or a **ClearPass DB backup**, into interactive flow diagrams. You can see how each service matches, authenticates, assigns roles and enforces.

It's built for network administrators who need to understand, review or document NAC policy. It runs **entirely offline** on your own machine: it never connects to a live ClearPass or ISE system and never sends your data anywhere.

**Status:** the `main` branch holds the latest release (v4.0.0-beta.3 pre-release; last stable release v3.3.3). The `develop` branch contains the work heading for 4.0.0. See the [release notes](docs/releases/4.0.0-beta.3.md) for what's changed.

![Policy Visualizer showing a ClearPass 802.1X wireless service as a flow diagram, with the service picker on the left and the Policy Inspector on the right](docs/assets/main-screenshot.png)

## What it does

- Reads **ClearPass** XML exports and DB backups (`tipsdb`), and **Cisco ISE** XML exports (alpha), for RADIUS and TACACS. The file type is detected automatically.
- Draws each service as an interactive diagram: service match, authentication, role mapping and enforcement, in evaluation order.
- **Policy Details panel**: click any decision or action to see the full rule condition, the action, and each enforcement profile's attributes (e.g. Aruba-User-Role, VLAN). With nothing selected, it shows a service summary.
- Shows key profile attributes (role, VLAN, filter) directly under enforcement actions.
- **Search** across labels, conditions, profile names and attribute values.
- **Service picker** that shows disabled services and templates. With a DB backup, services are listed in ClearPass evaluation order.
- **Configuration report**: where each policy, profile, role, auth method and source is used, and which objects nothing uses. This is complete only for DB backups, because XML exports leave out unreferenced objects.
- **Coverage report**: anonymous feature counts with no names or values, safe to share when asking for support.
- **Notes**: add rich-text sticky notes to a diagram.
- **Export**: PNG, SVG, PDF (optionally with a policy-details appendix) and Draw.io (beta), or every service at once as a ZIP.
- **CLI** for scripted, static diagrams (ClearPass only).

<table>
  <tr>
    <td align="center" valign="top"><img src="docs/assets/details-panel.png" width="240" alt="Policy Details panel showing a rule's condition, action and enforcement profile attributes"><br><sub>Policy Details: condition, action, profile attributes and where used</sub></td>
    <td align="center" valign="top"><img src="docs/assets/service-picker.png" width="220" alt="Service picker listing services in evaluation order with type and template badges and a disabled service"><br><sub>Service picker: evaluation order, types, templates, disabled services</sub></td>
    <td align="center" valign="top"><img src="docs/assets/export-panel.png" width="200" alt="Export menu with PNG, SVG, PDF and Draw.io options and Export All"><br><sub>Export: one diagram or all of them as a ZIP</sub></td>
  </tr>
  <tr>
    <td align="center" valign="top" colspan="2"><img src="docs/assets/search.png" width="440" alt="Search highlighting matching nodes with a 2 of 3 counter"><br><sub>Search: matches highlighted, everything else dimmed</sub></td>
    <td align="center" valign="top"><img src="docs/assets/configuration-report.png" width="300" alt="Configuration report showing objects in use and objects no service uses"><br><sub>Configuration report: what's used and what isn't</sub></td>
  </tr>
</table>

## Quick start

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker Engine with Compose).

```bash
git clone https://github.com/lazyjk/policy-visualizer.git
cd policy-visualizer
docker compose up --build
```

Open **http://localhost:8080**.

**Try it with a sample file** before using your own data. The repository includes sanitized lab exports:

- ClearPass: [`tests/fixtures/LabKitchenSink.xml`](tests/fixtures/LabKitchenSink.xml), a lab appliance with many service types
- Cisco ISE: [`tests/fixtures/ISEPolicyConfig.xml`](tests/fixtures/ISEPolicyConfig.xml)

Upload one, pick a service, and click around the diagram.

## Getting your files

### ClearPass XML export

In ClearPass Policy Manager, go to **Configuration › Services**, select the services you want, and click **Export**. **Export without a password**: that keeps secrets (shared secrets, passwords and similar) out of the file. Save the `.xml` file and upload it.

An XML export doesn't record the order ClearPass evaluates services in, and it leaves out objects no exported service uses. For both of those, use a DB backup.

### Cisco ISE XML export

> **ISE support is alpha.** It has only had limited testing so far. Expect gaps and rough edges compared with ClearPass, and please [report](#reporting-problems) anything that looks wrong. Bringing it up to the ClearPass level is planned.

In Cisco ISE, export your policy sets as XML with **Policy Export** (**Administration › System › Backup & Restore › Policy Export**). Upload the `.xml` file. Both RADIUS and TACACS policy sets are read.

### ClearPass DB backup (`tipsdb`)

A ClearPass configuration backup contains the policy database (`tipsdb`). Compared with an XML export it adds:

- **Evaluation order**: services listed in the order ClearPass evaluates them.
- **Every configured object**, including profiles and roles no service uses.
- Profile types an XML export can't carry: **SNMP** and **Agent** enforcement profiles and **Downloadable User Role** settings.

To get it:

1. In ClearPass, take a backup (**Administration › Server Manager › Server Configuration**, select the server, **Back Up**). Back up **only the configuration**, with no other options ticked. Download the backup.
2. Open the downloaded archive with any archive tool and go into the **Policy Manager** folder.
3. Upload the **`tipsdb.pgdump`** file from that folder.

Don't upload the backup archive itself: it isn't recognised.

### Supported versions

Developed and tested with exports and backups from **ClearPass 6.11** and with policy exports from **Cisco ISE 3.4** (ISE support is alpha; see above). Other versions will often work. If yours doesn't, please [report it](#reporting-problems), without attaching your file.

Upload limits: 10 MB for XML exports, 100 MB for DB backups.

## Your data and privacy

Policy exports and backups describe your network and can contain sensitive details.

- **Nothing leaves your machine.** The app makes no outbound network connections. It loads no web fonts, CDNs or analytics, and never contacts ClearPass, ISE or any other system.
- **Nothing is stored.** Each upload is processed and then discarded. There's no database and no saved history. Closing the browser tab discards your diagram and notes.
- **Only reachable from your own computer by default.** See [Sharing on a network](#sharing-on-a-network) before changing that.
- **DB backups are read selectively.** Only an allow-list of policy tables and columns is extracted (`src/pgdump_reader.py`). Secret-bearing tables (local and admin users, NAD shared secrets, certificates, auth-source credentials) are never read. Profile attributes that look like secrets (passphrases, passwords, PSKs, keys) are shown as `(hidden)`.
- **Treat your exports as sensitive.** Diagrams and PDF appendices contain whatever the policy contains: names, conditions, IP addresses and attribute values. ClearPass blanks secrets in its own XML exports, but check before sharing.
- **Logs:** service and policy names can appear in the Docker container logs (`docker compose logs`).

## Running with Docker

`docker compose up --build` builds and starts two containers: the web app (nginx) and the API. Only the web app is published; it reaches the API internally.

Optional settings go in a file named `.env` next to `docker-compose.yml`, or on the command line:

| Setting | Default | Meaning |
|---------|---------|---------|
| `PV_PORT` | `8080` | Port the web app listens on |
| `PV_BIND_ADDRESS` | `127.0.0.1` | `127.0.0.1` = this computer only; `0.0.0.0` = other devices can connect (see below) |

Example: `PV_PORT=9000 docker compose up --build`

To stop the app: `docker compose down`. To check it's up: http://localhost:8080/api/health

### Sharing on a network

If you want to run the container on one machine and use it from others, set
`PV_BIND_ADDRESS=0.0.0.0`, for example by putting this line in `.env`:

```
PV_BIND_ADDRESS=0.0.0.0
```

Then browse to `http://<that-machine's-address>:8080`. Before doing this,
understand what you're exposing:

- **There is no login.** Anyone who can reach that address can use the app
  and upload files.
- **There is no HTTPS.** Uploaded policy exports and backups cross the
  network unencrypted. Only share on a network you trust.

For anything beyond a trusted network, put the app behind a reverse proxy you
already run that adds HTTPS and authentication, and keep `PV_BIND_ADDRESS` at
its default so only the proxy can reach it.

### Installing on an offline (air-gapped) machine

Building the images needs internet access, but running them doesn't. Build on a connected machine and copy the images across:

1. **On a connected machine**, from the project folder:

   ```bash
   docker compose build
   docker save policy-visualizer-api policy-visualizer-frontend | gzip > policy-visualizer-images.tar.gz
   ```

   Build on the same kind of processor as the offline machine. To build for an Intel/AMD machine from an Apple Silicon Mac, run `DOCKER_DEFAULT_PLATFORM=linux/amd64 docker compose build` instead.

2. **Copy** `policy-visualizer-images.tar.gz` and the project folder to the offline machine.

3. **On the offline machine**, from the project folder:

   ```bash
   docker load -i policy-visualizer-images.tar.gz
   docker compose up --no-build
   ```

## Troubleshooting

| Problem | What to do |
|---------|------------|
| `port is already allocated` / `address already in use` when starting | Something else uses port 8080. Pick another: `PV_PORT=9000 docker compose up`. |
| Page won't load at http://localhost:8080 | Check both containers are running with `docker compose ps`. If you changed `PV_PORT`, use that port. |
| "Unrecognized file" | The file isn't a ClearPass/ISE XML export or a `tipsdb` dump. A common cause is uploading the whole backup archive instead of `tipsdb.pgdump` from its Policy Manager folder. |
| "Only .xml exports and .pgdump/.dump … are accepted" | You uploaded a different file type, such as the backup archive. Upload the `.xml` export or `tipsdb.pgdump`. |
| "pg_restore could not read the file" | The file isn't a valid `tipsdb` dump, or it was damaged while copying. Extract it from the backup again. |
| "Upload exceeds the … MB limit" | The limits are 10 MB for XML and 100 MB for DB backups. For XML, export fewer services at a time. |
| "Bad Gateway" or "Gateway Timeout" | The API container isn't running or is still starting. Check `docker compose ps` and `docker compose logs api`. Very large DB backups can take longer than the 60-second web-server timeout. |
| After an upgrade, buttons do nothing (e.g. "Export All") | Your browser is using a cached copy of the old version. Reload with **Ctrl+Shift+R** (Windows/Linux) or **Cmd+Shift+R** (Mac). |
| A diagram is wrong or a setting is missing | Please [report it](#reporting-problems). In the details panel, the "Other settings — not interpreted" sections list settings the tool reads but doesn't interpret yet. |

## Reporting problems

Bug reports and feature requests are welcome as [GitHub issues](https://github.com/lazyjk/policy-visualizer/issues).

**Never attach a real policy export or DB backup to an issue.** Instead:

- Describe what you expected and what you saw. Screenshots are fine if they show nothing sensitive.
- For ClearPass files, attach the **Coverage report** (button in the service picker). It contains only anonymous counts, no names or values. For ISE, say which ISE version the export came from.

To report a privacy problem (for example, a secret that wasn't hidden), see [SECURITY.md](SECURITY.md).

## Run locally (without Docker)

For development. Requirements: Python 3.11+ (the Docker image uses 3.12), Node.js 20.19+ or 22.12+, and `pg_restore` for DB backups (`brew install libpq` or `apt install postgresql-client`, or point the `PG_RESTORE` environment variable at the binary).

### 1) Backend/API

From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn api.main:app --reload --host 127.0.0.1 --port 8000
```

### 2) Frontend

In a separate terminal:

```bash
cd frontend
npm install
npm run dev
```

Then open http://localhost:5173. The dev server forwards `/api` requests to port 8000.

## CLI usage (offline / scripted, ClearPass only)

The CLI renders static diagrams from ClearPass XML exports or DB backups without the web app. It needs Graphviz installed and on your PATH.

```bash
# List services
python -m src.cli path/to/service.xml --list-services

# Render a service (SVG, PNG or PDF)
python -m src.cli path/to/service.xml --service "My Service Name" --output diagram.svg
python -m src.cli path/to/service.xml --output diagram.png --format png
python -m src.cli path/to/service.xml --output diagram.pdf --format pdf

# ClearPass DB backup: services listed in evaluation order (needs pg_restore)
python -m src.cli path/to/tipsdb.pgdump --list-services

# Anonymous coverage report (JSON on stdout)
python -m src.cli path/to/service.xml --coverage > coverage.json
```

## For developers

### How it works

Each input goes through a compiler pipeline: **parse** the XML or DB backup → **normalize** conditions into canonical Boolean expressions → build a deterministic **Policy IR** → compile a **Flow IR** graph → render it in the browser (React Flow + dagre). The same input always produces the same graph.

- **Backend/API:** Python, FastAPI, defusedxml
- **Pipelines:** ClearPass (`src/parser.py`, `src/normalizer.py`, `src/policy_ir.py`, `src/flow_ir.py`), Cisco ISE (`src/ise_parser.py`, `src/ise_normalizer.py`, `src/ise_policy_ir.py`, `src/ise_flow_ir.py`), DB backups (`src/pgdump_reader.py`, `src/pgdump_rules.py`, `src/pgdump_parser.py`, feeding the ClearPass pipeline)
- **Frontend:** React + TypeScript + Vite + React Flow + dagre + Tiptap
- **Packaging:** Docker Compose (nginx serving the frontend and proxying `/api` to the API container)

### API endpoints

- `GET /api/health`: liveness check
- `POST /api/services`: upload a file and list its services
- `POST /api/flow`: upload a file and compile the selected (or first) service to Flow IR
- `POST /api/xref`: where-used / unused-object report (ClearPass)
- `POST /api/coverage`: anonymous coverage report (ClearPass)

Error statuses: `413` (too large), `415` (wrong extension), `422` (invalid or unrecognized file, or no services), `404` (unknown service), `500` (processing error, or `pg_restore` not installed). Unresolved object references don't fail the request: it returns `200` with a `warnings` list.

### Test suite

From the repository root:

```bash
pip install -r requirements-dev.txt   # once: adds pytest and httpx
.venv/bin/pytest tests/
```

There are currently **513 tests**. The DB-backup tests use a sanitized extract (`tests/fixtures/pgdump/`), so they don't need `pg_restore`. One integration test runs only when a local backup and `pg_restore` are present.

The frontend has no unit tests. Check it with `npm run build` and `npm run lint` in `frontend/`.

### Project structure

- `src/`: compiler pipelines (ClearPass, ISE, DB backup), reports (`xref.py`, `coverage.py`), Graphviz renderer, CLI
- `api/`: FastAPI app and routes (`api/routes/flow.py`)
- `frontend/`: React app (upload, service picker, diagram, details panel, export)
- `tests/`: tests and sanitized fixtures
- `tools/`: fixture tooling, `sanitize_fixture.py` (replace identifying lab values) and `extract_pgdump_fixture.py` (build a committable extract from a backup)
- `docs/`: feature specs and per-version release notes (`docs/releases/`)

### History

The Policy Builder tab from v4.0.0-beta.1/beta.2, which connected to a live ClearPass appliance, was removed to keep the tool strictly offline. Its code remains in git history; see the 4.0.0-beta release notes.

## License

MIT © 2026 James Jackson
