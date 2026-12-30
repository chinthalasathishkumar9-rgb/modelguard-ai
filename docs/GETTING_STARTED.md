# ModelGuard AI — Beginner Run and GitHub Guide

ModelGuard AI is a **web application**. It has two parts that must run at the same time:

1. **Backend** — the Python scanner/API on port `8000`.
2. **Frontend dashboard** — the website you open in your browser on port `5173`.

It is not an Android or iPhone app.

## Before you start

Install these on your laptop:

- Python 3.10 or newer
- Node.js 18 or newer (the LTS version is recommended)
- Git, if you want to upload the project to GitHub

Download and extract `modelguard-ai.zip`, then open a terminal inside the extracted `modelguard-ai` folder.

## Run on Windows

### Terminal 1 — start the backend

Open PowerShell in the `modelguard-ai` folder and run:

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
$env:PYTHONPATH = "src;backend"
.venv\Scripts\uvicorn.exe app.main:app --port 8000
```

Keep this PowerShell window open.

### Terminal 2 — start the dashboard

Open a second PowerShell window in the same `modelguard-ai` folder and run:

```powershell
cd frontend
npm install
npm run dev
```

Keep this window open too.

### Open the website

Open this address in Chrome, Edge, or another browser:

```text
http://localhost:5173
```

You should see **API online** in the top-right corner. Click:

- **Demo: clean model** to see a `0/100` result.
- **Demo: suspicious model** to see a `100/100 · BLOCK` result.

To stop the project, press `Ctrl+C` in both terminal windows.

## Run on Mac or Linux

### Terminal 1 — start the backend

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
PYTHONPATH=src:backend .venv/bin/uvicorn app.main:app --port 8000
```

Keep this terminal open.

### Terminal 2 — start the dashboard

Open a second terminal in the same `modelguard-ai` folder:

```bash
cd frontend
npm install
npm run dev
```

Then open:

```text
http://localhost:5173
```

## Common problems

### The dashboard says “API offline”

The backend is not running. Check that Terminal 1 is still open and shows Uvicorn running on port `8000`.

### `python`, `py`, `node`, or `npm` is not recognized

Install Python or Node.js again. On Windows, enable **Add Python to PATH** during Python installation. Close and reopen PowerShell after installing.

### Port 8000 or 5173 is already in use

Another copy of the project may already be running. Stop the old terminal with `Ctrl+C`, then start it again.

## Put the project on GitHub

### 1. Create an empty GitHub repository

On GitHub, create a new repository named:

```text
modelguard-ai
```

Recommended description:

```text
Open-weight AI model security scanner for unsafe files, backdoor triggers, sensitive-data leakage, and AI Bill of Materials reports.
```

Do **not** add a README, `.gitignore`, or licence while creating the repository. The project already contains those files.

### 2. Upload from your laptop

Open a terminal in the extracted `modelguard-ai` folder. Replace `YOUR-USERNAME` with your GitHub username:

```bash
git init
git add .
git commit -m "Initial commit: ModelGuard AI security scanner"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/modelguard-ai.git
git push -u origin main
```

If Git asks for your name and email before the commit, run:

```bash
git config --global user.name "Your Name"
git config --global user.email "your-email@example.com"
```

Then repeat the `git commit` and following commands.

### 3. Check the upload

Refresh the GitHub repository page. You should see the README, dashboard screenshot, source code, tests, and documentation.

Suggested GitHub topics:

```text
artificial-intelligence, machine-learning, ai-security, model-security,
pytorch, transformers, fastapi, react, mlops, cybersecurity
```
