# Environment Variables

Copy `.env.example` to `.env` when customizing local or containerized runs.

| Variable | Default | Description |
| --- | --- | --- |
| `APP_NAME` | `Coding Task Factory` | Display name for FastAPI metadata and health responses |
| `APP_VERSION` | `0.1.0` | Application semantic version |
| `APP_ENV` | `development` | Runtime environment (`development`, `test`, `staging`, `production`) |
| `DEBUG` | `false` | Enables FastAPI debug mode |
| `API_V1_PREFIX` | `/api/v1` | URL prefix for versioned API routes |
| `HOST` | `0.0.0.0` | Uvicorn bind host |
| `PORT` | `8000` | Uvicorn bind port |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000` | Allowed CORS origins (comma-separated or JSON list) |
| `DATABASE_URL` | `sqlite:///./coding_task_factory.db` | SQLAlchemy connection string (SQLite or PostgreSQL) |
| `DATABASE_ECHO` | `false` | Log SQL statements emitted by SQLAlchemy |
| `LOG_LEVEL` | `INFO` | Logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`) |
| `LOG_FORMAT` | `text` | Log output format (`text` or `json`) |
| `AI_PROVIDER` | `unconfigured` | Selected AI provider (`unconfigured`, `local`, `openai`, `openai_compatible`) |
| `AI_MODEL` | `""` | Default model identifier for the AI provider (e.g. `gpt-4o-mini`) |
| `AI_API_KEY` | `""` | API key for the configured AI provider |
| `AI_BASE_URL` | `https://api.openai.com/v1` | Base URL for OpenAI-compatible Chat Completions providers |
| `AI_TIMEOUT_SECONDS` | `60` | HTTP request timeout in seconds for external AI calls |
| `CHALLENGES_OUTPUT_DIR` | `../generated_challenges` | Directory for generated challenge artifacts |
| `REPOSITORIES_STORAGE_DIR` | `./data/repositories` | Managed workspace directory for ingested repositories |
| `DOCKER_SANDBOX_IMAGE` | `coding-task-factory-sandbox:latest` | Docker image used for isolated test execution |
| `SANDBOX_CPU_LIMIT` | `1.0` | CPU core quota enforced on validation containers (`--cpus`) |
| `SANDBOX_MEMORY_LIMIT` | `512m` | RAM and swap cap enforced on validation containers (`--memory`) |
| `SANDBOX_PIDS_LIMIT` | `128` | Maximum processes allowed inside validation containers (`--pids-limit`) |
| `SANDBOX_TIMEOUT_SECONDS` | `60` | Execution timeout per container stage in seconds |
| `SANDBOX_USER` | `10001:10001` | Non-root UID:GID used inside sandbox containers (`--user`) |
| `ALLOW_LOCAL_REPO_IMPORT` | `true` | Enables importing repositories from authorized local directories |
| `ALLOWED_LOCAL_REPO_ROOTS` | `""` | Optional comma-separated root path allowlist for local repository imports |
| `MAX_UPLOAD_SIZE_BYTES` | `52428800` | Maximum ZIP upload size in bytes (50 MB) |
| `MAX_EXTRACTED_SIZE_BYTES` | `209715200` | Maximum extracted repository size in bytes (200 MB) |
| `MAX_ARCHIVE_FILES` | `5000` | Maximum number of files permitted in an archive or local copy |
| `GIT_CLONE_TIMEOUT_SECONDS` | `60` | Timeout in seconds for `git clone` operations |
| `VITE_API_BASE_URL` | `""` | Optional frontend API origin override; empty uses Vite dev proxy |
| `VITE_DEV_PROXY_TARGET` | `http://127.0.0.1:8000` | Backend target used by Vite dev server `/api` proxy |
