# Installation Guide

## Prerequisites

- **Python**: 3.11+ (verified on Python 3.14.0)
- **Node.js & npm**: Node 20+ (verified on Node v20.18.0, npm 10.8.2)
- **Git**: Git CLI 2.x+
- **Docker** *(required for isolated container validation in Phase 7+)*: Docker Engine / Docker Desktop

## Local Setup

### 1. Configure Environment Variables

Copy `.env.example` to `.env` inside `coding-task-factory/` (or `coding-task-factory/backend/`) and adjust as needed. See [environment.md](environment.md) for every variable.

### 2. Backend Setup

```powershell
cd coding-task-factory\backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Frontend Setup

```powershell
cd coding-task-factory\frontend
npm install
```

### 4. One-Command Verification (Windows)

From `coding-task-factory/`:

```powershell
# Run all tests & build check, then start backend + frontend servers
.\run.bat

# Run automated tests & build check only
.\run.bat -Mode test

# Start dev servers only
.\run.bat -Mode dev
```
