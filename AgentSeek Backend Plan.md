# AgentSeek Backend Plan

Member 1 · Backend, retrieval and MCP

## Goal

Give an agent only the parts of a page it needs to answer correctly.

Stack: Python, FastAPI, HTTPX, Trafilatura, rank-bm25, tiktoken, SQLite, MCP Python SDK, and Tavily or Exa. No embeddings in the first version.

## Structure

```
backend/
├── app/
│   ├── main.py            # starts FastAPI, CORS
│   ├── models.py          # Pydantic request/response models
│   ├── api/               # find.py, inspect.py, open.py
│   ├── services/          # pipeline.py: shared by API and MCP
│   ├── search/            # provider.py
│   ├── extraction/        # fetcher.py, cleaner.py
│   ├── retrieval/         # splitter.py, ranker.py, selector.py
│   ├── metrics/           # tokens.py
│   ├── database/          # cache.py (SQLite)
│   └── mcp/               # server.py
├── tests/
├── requirements.txt
└── .env.example
```

The flow is: search → fetch → clean → split → rank → select → return evidence with its source.

## Operations

| Operation | Input | Output |
| --- | --- | --- |
| find | query, role, freshness, max\_results | Titles, URLs, short snippets |
| inspect | url, query | Section IDs, headings, scores, snapshot\_id, warnings |
| open | url, slice\_id, snapshot\_id, query, max\_tokens | Section text, token counts, evidence\_status |

`snapshot_id` and `query` on `open` are proposed changes to your contract. Agree them with Member 2 before coding the API.

## Build order

| Step | Build | Done when |
| --- | --- | --- |
| 1 | Fetch and clean one page | Main text and headings print with a token count |
| 2 | Split by heading | Each section keeps its heading path |
| 3 | Rank with BM25 | The right section ranks near the top |
| 4 | Select within a token budget, adding exceptions | Output fits the budget and keeps needed conditions |
| 5 | Test on 10 pages with known answers | Each failure is traced to extraction, splitting or ranking |
| 6 | inspect and open endpoints, SQLite cache | Both work from the FastAPI docs page |
| 7 | find with Tavily or Exa | A query returns real URLs |
| 8 | MCP server calling the same services | A separate MCP client uses all three tools |
| 9 | Tests, safety checks, deployment | Deployed API and MCP are tested |

## Rules

- API and MCP code only call `services/pipeline.py`; retrieval logic is written once.
- Allow only HTTP and HTTPS URLs, block private and local addresses (including after redirects), and limit response size and time.
- Return a clear warning when a page cannot be extracted or evidence may be incomplete.
- Keep API keys in `.env` and never commit it.
- Count every token the agent reads across find, inspect and open.
- For MCP SDK version 2, use `MCPServer`, not the version 1 `FastMCP` class.

## Next step

Finish step 1 in `backend/try_pipeline.py`, then move it into `extraction/`.

## Terminal commands

These are for Windows PowerShell, run in the Antigravity terminal.

### One-time setup

From the `AgentSeek` repository folder:

```powershell
git checkout -b feature/backend-mcp
mkdir backend -Force
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install fastapi "uvicorn[standard]" httpx trafilatura beautifulsoup4 rank-bm25 tiktoken python-dotenv "mcp[cli]" pytest
pip freeze > requirements.txt
```

If the branch already exists, use `git checkout feature/backend-mcp`. On macOS or Linux, use `mkdir -p backend` and `source .venv/bin/activate`.

### Create the folders

```powershell
"api","services","search","extraction","retrieval","metrics","database","mcp" | ForEach-Object {
  New-Item -ItemType File -Force -Path "app/$_/__init__.py"
}
New-Item -ItemType Directory -Force -Path tests
```

### Run

The server command works once `app/main.py` exists (step 6), and the MCP command once `app/mcp/server.py` exists (step 8).

```powershell
# Step 1
python try_pipeline.py "https://docs.python.org/3/library/venv.html"

# API, with docs at http://localhost:8000/docs
uvicorn app.main:app --reload --port 8000

# MCP server
python -m app.mcp.server

# Tests
python -m pytest
```

### Save your work

Before the first commit, make sure `.gitignore` lists `.env` and `.venv/`. Run these from inside `backend`.

```powershell
git status
git add .
git commit -m "Add backend step"
git push -u origin feature/backend-mcp
```
