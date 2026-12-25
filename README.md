# PEB 360

**PEB 360** is a web-based Pre-Engineered Building (PEB) structural design, 3D visualization, detailing, and commercial estimation workbench built with **Python (`peb_core` + FastAPI)** and **React + TypeScript + Three.js (`@react-three/fiber`)**.

> **Engineering Disclaimer:** PEB 360 produces preliminary and estimating structural outputs. Before fabrication or construction of any real building, cross-check reference frames against commercial FEA software (e.g., STAAD.Pro, SAP2000, OpenSees), verify applicable official code editions and National Annexes, and obtain review and stamp from a licensed structural engineer.

---

## Key Capabilities

### Structural Analysis & Design
- **2D Tapered Portal Frame FEA (`frame2d.py`)**: Direct stiffness solver with tapered built-up I-section discretization, iterative P-Δ analysis, linear buckling eigenvalue factor, 3-hinged ridge release (`release_ridge_hinge`), vertical flexible-base soil springs (`soil_spring_ky_kn_per_m`), and custom nodal loads.
- **3D 7-DOF Warping Solver (`frame3d_warping.py`)**: Thin-walled open-section torsional warping analysis with coupled 3D member checks (`coupled_3d_check.py`).
- **Dynamic Modal & Seismic Response (`modal2d.py`)**: Eigenvalue modal frequencies, mode shapes (animated in 3D), mass participation, and IS 1893 SRSS response-spectrum comparison.
- **6 Building Topologies**: `Gable`, `Mono-Slope`, `Lean-To`, `Multi-Gable` (twin ridge + central pinned valley column), `Saw-Tooth` (northlight glazing + interior columns), and `Curved Arch`.
- **11 Selectable Design Standards**:
  - **Primary Steel Design**: `IS 800:2007` (LSM), `AISC 360-22` (LRFD + DG25 taper + F4/F5 + H1-1), `EC3` (EN 1993-1-1 / 1-5 + Annex B with **`EU` / `UK` / `DE` National Annex selector**), `3ECP` (ECP 205-2001 ASD), `NSCP` (2015 Vol. 1), `BNBC` (2020 Part 6).
  - **Loading Codes**: `IS 800` / `IS 875` / `IS 1893` (Indian city table), `ASCE 7`, `IBC`, `EC3`, `3ECP`, `NSCP` (**Philippines city wind/seismic table** & `1.0W` ultimate factors), `BNBC` (**Bangladesh city wind/seismic table** & `1.6W` factors).
  - **Cold-Formed & Joists**: `IS 801`, `AISI`, and `SJI` (standalone calculators + joist DXF).
- **Analytical Validation Suite (`validation/benchmarks.py`)**: 11/11 internal structural mechanics benchmarks verified automatically.

### Warehouse Systems, Optimization & Costing
- **Connections (`connections/designer.py`)**: Bolted extended end-plate knee/splice/ridge connections (with thickness-dependent T-stub prying & plate bearing/tear-out), pinned/fixed base plates & anchor rods (with ACI 318-19 / EN 1992-4 concrete tension breakout & shear pryout), X-bracing gusset plates (`J_GUSSET`, Whitmore width & rupture), and optional crane runway corbel brackets (`J_CRANE_BRACKET`).
- **Lateral System (`lateral/bracing_endwall.py`)**: Roof & wall X-bracing rods, eave struts, and end-wall wind columns.
- **Foundations (`civil/foundations.py`)**: Isolated pad footing & pedestal sizing, soil bearing / uplift / overturning checks, concrete & rebar quantities.
- **Accessories (`modules/accessories.py`)**: Rolling shutter framed openings (with cladding deduction), ridge monitor ventilator, canopy, mezzanine, and EOT crane runway.
- **Plate Nesting (`outputs/plate_nesting.py`)**: Maximal-Rectangles Best-Short-Side-Fit (BSSF) 2D nesting with 90° rotation, head-to-tail tapered-web pairing, multi-sheet previews, and CNC cut-list CSV export.
- **Whole-Building Cost Optimizer (`optimizer/cost_optimizer.py`)**: Evaluates discrete tapered plate schedules across primary steel (including nesting scrap), connections, secondary purlins/girts, bracing, sheeting, and civil foundations.

### Interactive 3D Workbench (`apps/web`)
- `Real 3D`, `Cutaway`, and `Steel` render modes with true rectangular rolling-shutter wall cutouts and toggleable gable end walls.
- Click-to-inspect properties across frames, pedestals, secondary members, bracing, wind columns, and accessories via the **`Show Prop`** toggle.
- Live **BMD**, **SFD**, **Axial**, **Deflection** (animated 60 FPS sway), **D/C Map** across all frames, and animated **Modal Mode Shapes**.
- 25-step **Undo / Redo** (`Ctrl+Z` / `Ctrl+Shift+Z` / `Ctrl+Y`), clickable analysis notice diagnostics, 1-click **My Saved Projects** switcher (with unsaved-change `Save*` / `Save & Switch` protection and clean default view reset on project switch), and a **My Projects** drawer with **`+ New Project`**, Search, Duplicate, Update/Save As New, Open, Delete, and Approve/Revise review history.

### Authentication & Accounts
- **Email + Password Auth (`apps/api/auth.py`, `AuthPage.tsx`, `AccountModal.tsx`)**: Create Account (`POST /api/v1/auth/register`), explicit Sign In (`POST /api/v1/auth/login` — registration does **not** auto-login), Logout (`POST /api/v1/auth/logout`), session check (`GET /api/v1/auth/me`), **Update Profile** (`PATCH /api/v1/auth/profile`), and **Change Password** (`POST /api/v1/auth/change-password` — verifies old password, rotates cookie & revokes all other active sessions).
- **Security**: Salted `scrypt` password hashing with constant-time verification, opaque server-side sessions (only SHA-256 token hashes stored in DB), `HttpOnly; SameSite=Lax` cookie (`peb360_session`), session ID regeneration on login, immediate DB revocation on logout, and sliding-window rate limiting on auth routes.
- **Database Support**: Defaults to local SQLite (`data/peb_designer.db`); automatically switches to **PostgreSQL** (`psycopg[binary]`) when `DATABASE_URL=postgresql://...` is set.
- **Project Isolation**: Saved projects (`/api/v1/projects*`) require authentication and are scoped strictly by `owner_user_id`.
- **Optional Environment Variables**:
  - `DATABASE_URL` — PostgreSQL connection string (leave unset for SQLite).
  - `COOKIE_SECURE=true` — enable for production HTTPS deployments (defaults to `false` for local HTTP).
  - `CORS_ORIGINS` — comma-separated allowed origins (defaults to local Vite/Docker origins).
  - `SESSION_TTL_DAYS` — session lifetime in days (defaults to `7`).

### Exports & Interoperability
- **CAD / BIM / CNC**:
  - 4-view GA Elevation DXF (`POST /api/v1/exports/dxf`)
  - Anchor Bolt Plan DXF (`POST /api/v1/exports/anchor-plan-dxf`)
  - Roof Framing Plan DXF (`POST /api/v1/exports/framing-plan-dxf`)
  - Shop Tickets DXF (`POST /api/v1/exports/shop-tickets-dxf`)
  - Joist DXF, **IFC4 BIM** (`POST /api/v1/exports/ifc`), and **DSTV `.nc1` ZIP** with bolt holes (`POST /api/v1/exports/nc1`)
- **STAAD.Pro Round-Trip**: `.std` export (`POST /api/v1/exports/staad`) and `.std` import (`POST /api/v1/imports/staad`)
- **BOM, Nesting & Commercial Docs**:
  - Plate & Full-Building BOM (`XLSX` / `CSV`)
  - CNC Cut-List `CSV` (`POST /api/v1/exports/nesting-csv`)
  - Calculation Report PDF (`POST /api/v1/exports/report`)
  - Client-ready 2-page **Commercial Quotation PDF** with optional live 3D snapshot (`POST /api/v1/exports/quote-pdf`)

---

## Architecture

```text
peb-designer/
├── packages/peb_core/       # Pure Python engineering engine (no web/UI deps)
│   ├── peb_core/
│   │   ├── civil/           # Isolated footings & rebar
│   │   ├── codes/           # 11-code metadata registry
│   │   ├── connections/     # End-plates, base plates, bolts & anchors
│   │   ├── design/          # IS 800, AISC 360-22, EC3, 3ECP, NSCP, BNBC, coupled 3D
│   │   ├── geometry/        # 6 building topologies & tapered discretization
│   │   ├── io/              # STAAD .std importer & batch helpers
│   │   ├── lateral/         # X-bracing, eave struts & wind columns
│   │   ├── loads/           # IS 875/1893 & multi-code loads, custom nodal/crane/mezz
│   │   ├── model/           # Pydantic schema & standard warehouse presets
│   │   ├── modules/         # Cold-formed, open-web joists, LGSF & accessories
│   │   ├── optimizer/       # Plate schedule & whole-building cost optimizers
│   │   ├── outputs/         # DXF, IFC4, DSTV NC1, STAAD, BOM, nesting, Calc & Quote PDF
│   │   ├── solver/          # 2D FEA, 3D 7-DOF warping & modal eigenvalue solvers
│   │   └── validation/      # Analytical structural benchmark suite
│   └── tests/               # pytest suite (64 tests)
├── apps/api/                # FastAPI REST API wrapping peb_core (auth, sessions, projects)
│   └── tests/               # Auth, profile, password & Postgres adapter tests (4 tests)
├── apps/web/                # React 18 + TypeScript + Vite + Tailwind + Three.js UI
├── Dockerfile.api
├── Dockerfile.web
├── docker-compose.yml
└── docker-compose.postgres.yml
```

---

## Local Setup

### Prerequisites
- Python `>= 3.10`
- Node.js `>= 18`

### 1. Backend & Core Engine
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e packages/peb_core -r apps/api/requirements.txt
pip install pytest

# Run tests (68/68: 64 core + 4 auth/account API)
python -m pytest packages/peb_core/tests apps/api/tests

# Start API server (http://127.0.0.1:8000, Swagger docs at /docs)
uvicorn apps.api.main:app --reload --port 8000
```

### 2. Frontend Workbench
```powershell
cd apps/web
npm install
npm run dev
```
Open `http://127.0.0.1:5173`.

Production frontend build:
```powershell
cd apps/web
npm run build
```

---

## Docker Compose

```bash
docker compose up --build
```
- Frontend: `http://localhost:8080`
- API: `http://localhost:8000` (docs at `/docs`)

An optional PostgreSQL compose override is included in `docker-compose.postgres.yml`. Copy `.env.example` to `.env` and set strong credentials before deploying:

```bash
cp .env.example .env
docker compose -f docker-compose.yml -f docker-compose.postgres.yml up --build
```

---

## Current Roadmap / Known Gaps
- Fill commercial **STAAD.Pro / SAP2000** comparison values in [VALIDATION_PARITY.md](VALIDATION_PARITY.md) (PEB 360 baselines & `11/11` analytical benchmarks are documented).
- Production cloud deployment (PostgreSQL hosting + HTTPS `COOKIE_SECURE=true` + `CORS_ORIGINS`).

Automated CI (`.github/workflows/ci.yml`) runs backend `pytest` (**68/68**), frontend `tsc && vite build`, and a headless Chromium **Playwright E2E smoke test** (`e2e/smoke.spec.ts`) on every push and PR to `main`.

---

## License

Licensed under the [MIT License](LICENSE). Note the engineering disclaimer above — software is provided "as is", without warranty, and outputs must be reviewed by a licensed structural engineer before construction.
