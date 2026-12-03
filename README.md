# Smart SIS

AI-Assisted Student Information System for Antonine University (HMH-SIS).
Web rebuild of the earlier mobile app. Team: Hussein Najdi, Hussein Haydar, Mahdi Marmar.

**Start here:** [`docs/PROJECT.md`](docs/PROJECT.md) (scope, rules, database, architecture) and
[`docs/conventions.md`](docs/conventions.md) (how we work). Claude reads [`CLAUDE.md`](CLAUDE.md).

| Part | Stack | Folder |
|---|---|---|
| API | ASP.NET Core (.NET 10), EF Core 10, SQL Server | `backend/` |
| Web | React 19 + Vite + TypeScript, TanStack Query, Tailwind 4 | `frontend/` |
| AI | Python, FastAPI | `ai-service/` |
| SQL | SSMS scripts generated from migrations | `database/` |

## Run with Docker (easiest)

Start Docker Desktop and run the following in PowerShell. On a fresh checkout, create the root `.env` from `.env.example` and set `SA_PASSWORD`, `JWT_KEY` and a private `AI_SERVICE_KEY`. On an existing installation, keep the current file and SQL volume.

```powershell
Set-Location C:\dev\smart-sis
docker compose --profile ai up -d --build
docker compose --profile ai ps
```

Open [Smart SIS](http://localhost:3000). Default ports are 3000 for the web app, 5080 for the API, 8000 for AI health and 14333 for SQL Server. The API applies the committed migrations and seeds simulated data in Development. Stop with `docker compose --profile ai stop`.

### December 4 presentation on the prepared workstation

Use the separate, seeded presentation database on the existing SQL volume. Keep the following commands in the same PowerShell session. The built local images are sufficient on presentation day.

```powershell
Set-Location C:\dev\smart-sis
docker desktop start
$env:SIS_DATABASE = 'SmartSisDemo20261204'
docker compose --profile ai up -d --no-build --pull never
docker compose --profile ai ps
(Invoke-WebRequest -UseBasicParsing http://localhost:5080/health).StatusCode
(Invoke-WebRequest -UseBasicParsing http://localhost:8000/health).StatusCode
```

Open [the web app](http://localhost:3000). On a fresh workstation build the images first with `docker compose --profile ai build`. For a newly seeded demonstration database, use Admin → Terms to set non-overlapping enrollment and add/drop windows, with add/drop open during the presentation. Both API and AI use the database selected by `SIS_DATABASE`. Its default is `SmartSis`.

### Gemini for the presentation

Chat, course tutoring and career explanations use the Gemini Developer API through Google's Python SDK. The assessment, ranking and roadmap run in Smart SIS. With generation disabled, recommendations still display the standard explanation. Demo accounts contain simulated academic records.

1. In AI Studio, select a project showing **Free** in the billing tier column. Use a project without a linked billing account. Google lists standard text input and output for `gemini-3.1-flash-lite` on the free tier. [Projects](https://aistudio.google.com/projects) | [Model pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.1-flash-lite)
2. Select that same project in **Rate limits** and find **Gemini 3.1 Flash-Lite**. Check that the model has a positive available allocation and that current usage is below the applicable RPM, TPM and daily limits. If the model is missing, the allocation is zero or you cannot verify it, leave generation disabled. [Active limits](https://aistudio.google.com/rate-limit) | [Regional availability](https://ai.google.dev/gemini-api/docs/available-regions)
3. Choose **Create API key** for that exact project. Edit the existing root `.env` locally, add `GEMINI_API_KEY` with the key, then set `GEMINI_FREE_TIER_CONFIRMED=true`. Run `docker compose --profile ai up -d ai` to apply the configuration. Native Python runs use `ai-service/.env`. [API keys](https://aistudio.google.com/apikey)
4. Sign in as a student. Ask the assistant about your schedule, then choose an enrolled course in Tutor mode and ask for a concept explanation. On the career page, an AI-written explanation has its own label.

The confirmation records the operator's check. Google controls the project's tier and remaining quota. Set the flag back to `false` when changing projects or billing status, and recreate the AI container. Chat and tutoring share a limit of two extra attempts per student message across all tool rounds, only for a Gemini HTTP 503. The delays start at one and two seconds, each with up to half a second of random jitter. Career explanations keep their single attempt and standard fallback. The browser calls the authenticated ASP.NET API. Only the Python service receives the Gemini key.

## Run natively (Windows)

**Prerequisites:** .NET 10 SDK, SQL Server (Express/Developer) + SSMS, Node 20+, Python 3.12+.

### 1. Database + API
```powershell
cd backend
dotnet tool restore
dotnet restore
dotnet run --project src/SmartSis.Api
```
The API applies migrations and seeds simulated data on start (Development). API docs: http://localhost:5080/scalar

The connection string in `appsettings.Development.json` uses `Server=localhost` with Windows auth.
For SQL Express use `Server=localhost\SQLEXPRESS`. Override without editing the file:
```powershell
dotnet user-secrets set "ConnectionStrings:Sis" "Server=...;Database=SmartSis;..." --project src/SmartSis.Api
```

### 2. Web
```powershell
cd frontend
npm install
npm run dev
```
Open http://localhost:5173 and sign in with a seeded account (password `Pass@1234`):

| Role | University ID |
|---|---|
| Admin | 1001 |
| Instructor | 2001 |
| Student | 3001 |

### 3. AI service
```powershell
cd ai-service
python -m venv .venv; .venv\Scripts\activate
pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# Set SERVICE_KEY to match the API's AiService__ServiceKey.
uvicorn app.main:app --reload --port 8000
```

## Tests
```powershell
cd backend; dotnet test
cd frontend; npm run build
cd ai-service; pytest
```
