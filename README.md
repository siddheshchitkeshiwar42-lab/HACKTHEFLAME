# AgentSeek
### An intelligent search and retrieval engine for AI agents

> **Mission:** Help AI agents find the information they need without sending entire webpages into their context.

AgentSeek is a search and retrieval service that finds relevant webpages, extracts useful sections, and returns compact evidence to AI agents through a REST API or an MCP server.

---

## 1. The problem

When an AI agent searches the web, it can receive large amounts of webpage content even when only a small section is needed. This can waste tokens, increase processing time, and bury useful information in irrelevant text.

### Our first target: Problem 1 — Whole Page Comes Back

AgentSeek will:

1. Find relevant webpages.
2. Extract and clean webpage content.
3. Divide pages into meaningful sections.
4. Rank sections based on the agent's question.
5. Return the smallest **sufficient** context while preserving important details.

**Important:** We will not remove information just to achieve a high token-reduction number. The returned content must still support a correct answer.

### Future extensions

Only after Problem 1 works reliably, we will consider:

- **Problem 2 — Link Doesn't Back Claim:** check whether retrieved evidence actually supports a claim.
- **Problem 5 — Old Pages Win:** use dates and freshness signals to avoid ranking outdated information too highly.

---

## 2. What are we building?

AgentSeek has four main parts:

| Part | Purpose |
|---|---|
| Search and retrieval engine | Finds relevant pages and extracts useful context. |
| REST API | Lets applications and AI agents call AgentSeek over HTTP. |
| MCP server | Exposes AgentSeek functions as tools to MCP-compatible AI applications. |
| Web dashboard | Lets the team and judges test the system and view measured results. |

### How it works

```text
User question
     |
     v
Other AI agent / application
     |
     +-------------------------+
     |                         |
     v                         v
REST API                  AgentSeek MCP server
     |                         |
     +------------+------------+
                  |
                  v
        Shared AgentSeek services
                  |
          +-------+--------+
          |                |
          v                v
    Search provider   Page fetch/cache
                           |
                           v
                 Clean and structure page
                           |
                           v
                    Split into sections
                           |
                           v
                  Rank relevant sections
                           |
                           v
              Expand context when necessary
                           |
                           v
               Return useful evidence + source
                           |
                           v
                Other AI agent creates answer
```

**Key idea:** The REST API and MCP server must call the same backend services. Do not build two separate retrieval engines.

---

## 3. Technology stack

Start with these technologies. Keep the first version simple and use one search provider initially.

| Area | Technology | Why we use it |
|---|---|---|
| Language | Python | Backend and retrieval logic |
| Backend API | FastAPI | Build REST endpoints |
| Agent integration | MCP Python SDK | Expose retrieval functions as MCP tools |
| Web search | Tavily **or** Exa | Find relevant webpages |
| Page fetching | HTTPX | Download webpage content |
| Content extraction | Trafilatura | Extract main webpage text |
| HTML processing | BeautifulSoup | Inspect and clean HTML when needed |
| Initial retrieval | BM25 (`rank-bm25`) | Rank relevant sections using query terms |
| Token measurement | `tiktoken` or target-model tokenizer | Measure input/output token counts consistently |
| Cache | SQLite | Store fetched and processed page data |
| Frontend | React + Vite | Build the dashboard |
| Styling | Tailwind CSS | Style the dashboard |
| Charts | Recharts | Show benchmark results |
| Icons | Lucide React | Dashboard icons |
| Version control | Git + GitHub | Two-person collaboration |

We can add embeddings or an LLM-based verifier later if testing shows that BM25 is not enough. Do not add extra infrastructure before the basic retrieval flow works.

---

## 4. Core features to build

### A. Search

- Accept a natural-language query.
- Call the selected search provider.
- Return relevant page URLs, titles and available metadata.
- Keep the provider behind a small service/interface so it can be changed later.

### B. Page extraction and structure

- Fetch the selected webpage.
- Extract the main content and remove irrelevant page clutter.
- Preserve headings, paragraphs, lists, code blocks and table structure where possible.
- Store the processed page in the cache.

### C. Retrieval engine — our main technical focus

- Split each page into sections using headings and content boundaries.
- Rank sections with BM25.
- Select the strongest candidate sections for the question.
- Add nearby context when a sentence depends on a definition, condition, exception, heading or table header.
- Stop when enough evidence is available, or return an insufficient-evidence warning.

### D. Token measurement and budget

- Measure the original content and returned content with the same tokenizer.
- Allow a requested context budget, for example 300, 500 or 1,000 tokens.
- Report actual token counts and token reduction.
- Prefer correctness and completeness over a smaller response.

### E. REST API and MCP server

Expose three core operations:

| Operation | Purpose |
|---|---|
| `find(query, role, freshness)` | Search for relevant pages and return ranked results. |
| `inspect(url, query)` | Inspect a page's structure and identify useful sections. |
| `open(url, slice_id)` | Return the selected section or slice, not the whole page. |

The `role` and `freshness` inputs should follow the hackathon's required API contract. In the first Problem 1 version, freshness ranking can remain basic; do not let it delay the core retrieval work.

---

## 5. API contract — agree before coding separately

Both members must use the same request and response fields. Keep the agreed contract in `docs/api-contract.md` and update it when a change is approved.

### `POST /api/find`

Example request:

```json
{
  "query": "React Hooks documentation",
  "role": "answer a technical question",
  "freshness": "any",
  "max_results": 5
}
```

Example response shape:

```json
{
  "query": "React Hooks documentation",
  "results": [
    {
      "title": "React documentation",
      "url": "https://react.dev/",
      "snippet": "Relevant search result text",
      "source_date": null,
      "trust_score": null
    }
  ]
}
```

### `POST /api/inspect`

Example request:

```json
{
  "url": "https://react.dev/",
  "query": "Which Hooks are available?"
}
```

Example response shape:

```json
{
  "url": "https://react.dev/",
  "sections": [
    {
      "slice_id": "section-001",
      "heading": "Built-in React Hooks",
      "summary": "Overview of the available built-in Hooks",
      "relevance_score": 0.91
    }
  ],
  "warnings": []
}
```

### `POST /api/open`

Example request:

```json
{
  "url": "https://react.dev/",
  "slice_id": "section-001",
  "max_tokens": 500
}
```

Example response shape:

```json
{
  "url": "https://react.dev/",
  "slice_id": "section-001",
  "heading": "Built-in React Hooks",
  "content": "The selected section content...",
  "original_tokens": 4800,
  "returned_tokens": 420,
  "token_reduction_percent": 91.25,
  "evidence_status": "sufficient"
}
```

These are example payloads, not hard-coded results. The backend must calculate the real scores and token counts. Use `null` or omit a field when its value is not available; do not invent dates, trust scores or verification results.

### Shared contract rules

- Use consistent field names and data types.
- Return clear error responses for invalid URLs, unavailable pages and missing slice IDs.
- Include the source URL and selected heading with extracted content.
- Keep the same response shape for the REST API and the corresponding MCP tool results where practical.
- Define response models with Pydantic in the backend.

---

## 6. MCP integration

AgentSeek should work as an MCP server so MCP-compatible AI applications can discover and call its tools.

Expose these tools:

| MCP tool | Inputs | What it does |
|---|---|---|
| `find` | `query`, `role`, `freshness` | Finds relevant webpages. |
| `inspect` | `url`, `query` | Returns page outline and useful section IDs. |
| `open` | `url`, `slice_id`, optional token budget | Returns the selected content slice. |

### MCP implementation rules

1. Implement the retrieval logic in shared backend service functions.
2. Make FastAPI endpoints call those service functions.
3. Make MCP tools call those same service functions.
4. Test the MCP server with a separate MCP-compatible client/AI application.
5. For remote use, deploy the MCP server with a supported remote transport and publish its actual connection details. For local development, use the transport supported by the chosen MCP SDK/client.

**MCP is the connection method, not the search engine itself.** The retrieval engine is AgentSeek's core product.

---

## 7. Frontend dashboard

Build a professional developer-tool dashboard. The dashboard demonstrates the product; it is not the product's only interface.

### Pages

1. **Overview:** total searches, tokens saved, average latency and service status.
2. **Playground:** enter a question, run retrieval, inspect selected evidence and compare token counts.
3. **API & MCP:** show endpoint documentation, available tools, setup steps and the real deployed connection information.
4. **Benchmark:** compare baseline retrieval with AgentSeek using measured token reduction, answer accuracy, evidence completeness and latency.
5. **Settings:** configure the selected search provider and context/token budget where applicable.

### Important UI rules

- Clearly label sample/demo data until connected to the real backend.
- Show source URLs and headings beside extracted evidence.
- Show original and returned token counts using the same tokenizer.
- Do not display fabricated accuracy, token savings or MCP connection status.
- Include loading, empty, error and success states.

---

## 8. Two-member team responsibilities

We will build **one project in one GitHub repository**. Each member owns a separate area, and both members collaborate on architecture, integration and final testing.

### Member 1 — Backend, retrieval and MCP

**Main ownership: `backend/`**

- Set up Python and FastAPI.
- Integrate one search provider (Tavily or Exa).
- Fetch pages using HTTPX.
- Extract and structure content.
- Split pages into sections.
- Implement BM25 ranking.
- Implement context selection and expansion.
- Measure token counts.
- Implement `find`, `inspect` and `open` API endpoints.
- Implement the MCP server using the shared backend services.
- Add backend tests and deployment configuration.

**Deliverable:** A working retrieval backend, REST API and MCP server.

### Member 2 — Frontend and evaluation

**Main ownership: `frontend/` and `benchmarks/`**

- Set up React, Vite and Tailwind CSS.
- Build the overview dashboard.
- Build the Search Playground using agreed sample JSON first.
- Build the API & MCP documentation page.
- Connect the dashboard to the real FastAPI endpoints.
- Display extracted evidence and source links.
- Display original versus returned token counts.
- Prepare a repeatable benchmark question set.
- Compare answers, evidence completeness and latency.
- Prepare the final demo flow and visuals.

**Deliverable:** A working dashboard connected to the backend, plus benchmark results.

### Both members together

- Agree on architecture and API contract before parallel coding.
- Review each other's pull requests.
- Integrate frontend and backend early, not only at the end.
- Test the MCP connection with another AI application.
- Debug end-to-end failures together.
- Prepare and rehearse the final demonstration.

---

## 9. GitHub collaboration — one repository, two branches

### Repository layout

```text
AgentSeek/
├── backend/                 # Member 1
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   │   ├── find.py
│   │   │   ├── inspect.py
│   │   │   └── open.py
│   │   ├── search/
│   │   ├── extraction/
│   │   ├── retrieval/
│   │   ├── mcp/
│   │   ├── metrics/
│   │   └── database/
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
│
├── frontend/                # Member 2
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/
│   │   │   └── api.js
│   │   └── App.jsx
│   ├── package.json
│   └── .env.example
│
├── benchmarks/              # Shared; Member 2 leads evaluation
│   ├── test_queries.json
│   └── evaluation.py
│
├── docs/
│   ├── architecture.md
│   └── api-contract.md
│
├── .gitignore
└── README.md
```

### Step 1 — Create the repository

One member creates a GitHub repository named `AgentSeek` and invites the second member as a collaborator with permission to push branches and create pull requests.

### Step 2 — Both members clone the same repository

```bash
git clone https://github.com/YOUR-USERNAME/AgentSeek.git
cd AgentSeek
```

### Step 3 — Create separate feature branches

Member 1:

```bash
git checkout -b feature/backend-mcp
```

Member 2:

```bash
git checkout -b feature/frontend-benchmarks
```

### Step 4 — Work in separate folders

- Member 1 mainly changes `backend/`.
- Member 2 mainly changes `frontend/` and `benchmarks/`.
- Both coordinate before editing shared files such as `README.md`, `docs/api-contract.md` or root configuration.

### Step 5 — Commit and push work

Member 1:

```bash
git add backend/
git commit -m "Build backend retrieval and MCP"
git push -u origin feature/backend-mcp
```

Member 2:

```bash
git add frontend/ benchmarks/
git commit -m "Build dashboard and benchmarks"
git push -u origin feature/frontend-benchmarks
```

### Step 6 — Create pull requests

On GitHub:

1. Open a pull request from each feature branch into `main`.
2. Ask the other member to review it.
3. Check that the code runs and does not contain secrets.
4. Merge the pull request into `main`.

### Step 7 — Keep feature branches updated

Before starting new work, each member should update their local `main` branch and merge it into their feature branch:

```bash
git checkout main
git pull origin main
git checkout feature/YOUR-BRANCH
git merge main
```

Replace `feature/YOUR-BRANCH` with that member's branch name. Resolve any conflicts together, test the project, and then continue.

### Git collaboration rules

- Do not commit directly to `main` during active development.
- Do not work on the same file at the same time unless coordinated.
- Make small commits with clear messages.
- Pull the latest `main` before starting a new task.
- Use pull requests to review and merge work.
- Never commit `.env`, API keys, passwords or other secrets.

---

## 10. How the frontend connects to the backend

The frontend calls the backend through the REST API. Member 2 can build the UI using sample JSON while Member 1 is still implementing the retrieval engine.

### Frontend environment variable

Create `frontend/.env` locally:

```env
VITE_API_BASE_URL=http://localhost:8000
```

Add only the placeholder to `frontend/.env.example`:

```env
VITE_API_BASE_URL=http://localhost:8000
```

### Example frontend API helper

`frontend/src/services/api.js`:

```javascript
const API_URL = import.meta.env.VITE_API_BASE_URL;

export async function findWithAgentSeek(payload) {
  const response = await fetch(`${API_URL}/api/find`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(`AgentSeek request failed: ${response.status}`);
  }

  return response.json();
}
```

Use the same pattern for `inspect` and `open`.

### Backend CORS configuration

The FastAPI backend must allow requests from the frontend development origin (normally `http://localhost:5173`) and the deployed frontend origin. Configure the allowed origins explicitly; do not allow every origin in production unless there is a specific reason.

### Integration checklist

- The backend is running and its API docs can be opened.
- The frontend uses `VITE_API_BASE_URL`, not a hard-coded production URL.
- The frontend request body matches `docs/api-contract.md`.
- The backend returns the agreed JSON response shape.
- CORS allows the frontend origin.
- Loading, empty and error states work.
- API keys remain on the backend and are never exposed in frontend code.

---

## 11. How to run the project locally

The exact commands may be adjusted to match the final folder and server configuration.

### Backend

```bash
cd backend
python -m venv .venv
```

Activate the environment:

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

macOS/Linux:

```bash
source .venv/bin/activate
```

Install dependencies and start FastAPI:

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Create `backend/.env` locally and add the selected search provider's API key. Use `backend/.env.example` to document required variable names without real secrets.

### Frontend

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the local Vite URL shown in the terminal, normally `http://localhost:5173`.

### MCP server

Run the MCP server using the command and transport configured by the backend developer and documented in `docs/architecture.md`. Test it with a separate MCP-compatible client. Do not publish a connection URL until the remote MCP server is actually deployed and tested.

---

## 12. Benchmark and evaluation plan

We must prove that AgentSeek reduces unnecessary context without making answers worse.

### Baselines

1. Full webpage extraction.
2. Fixed-size text chunking.
3. Search provider highlights or extraction, where available.
4. AgentSeek adaptive retrieval.

### Metrics

| Metric | What it tells us |
|---|---|
| Token reduction | How many tokens were avoided compared with the baseline |
| Answer accuracy | Whether the answer is correct |
| Evidence completeness | Whether required details, conditions and exceptions remain |
| Latency | How long retrieval takes |
| Cost per query | Approximate service cost for each query |

### Token reduction formula

```text
Token reduction (%) =
(1 - returned_tokens / baseline_tokens) * 100
```

### Fair testing rules

- Use the same questions and source pages for all methods.
- Use the same tokenizer for the baseline and AgentSeek.
- Measure the actual content sent to the answering model, not just downloaded page size.
- Prepare expected answers and supporting evidence before testing.
- Check accuracy and completeness, not just token reduction.
- Report real measured results. Never invent benchmark numbers.

**Target:** Aim for at least 70% fewer tokens while maintaining answer accuracy and evidence completeness, in line with the challenge goal. This is a target, not a guaranteed result.

---

## 13. Development roadmap

### Phase 1 — Joint setup

- Create the GitHub repository and invite both members.
- Create the folder structure and branches.
- Agree on API request and response formats.
- Build minimal backend and frontend skeletons.

### Phase 2 — Parallel development

- Member 1 builds search, extraction and retrieval.
- Member 2 builds the dashboard using sample JSON.
- Both push work to their own branches.

### Phase 3 — Prove Problem 1

- Implement section-based retrieval and BM25.
- Add context expansion for conditions and exceptions.
- Measure tokens with a consistent tokenizer.
- Evaluate answer quality against a baseline.

### Phase 4 — API and MCP integration

- Complete `find`, `inspect` and `open` endpoints.
- Expose the same functions through MCP tools.
- Connect the dashboard to the real backend.
- Test AgentSeek with another MCP-compatible AI application.

### Phase 5 — End-to-end testing

- Run the benchmark set.
- Fix extraction, retrieval and integration issues.
- Check that the answer remains correct with less context.
- Test the complete demo from question to final answer.

### Phase 6 — Deployment and submission

- Deploy the backend and frontend.
- Configure production environment variables and CORS.
- Test the deployed REST API and remote MCP connection.
- Prepare the demo, architecture explanation and benchmark evidence.

### Phase 7 — Future extensions

Only after Problem 1 is reliable, add evidence verification for Problem 2 and freshness-aware ranking for Problem 5.

---

## 14. Final demo flow

1. Ask an AI agent a question that requires web information.
2. Show the baseline method and how much content it returns.
3. Connect the agent to AgentSeek through MCP (or demonstrate the REST API).
4. Show the pages and sections AgentSeek selects.
5. Show the compact evidence returned to the agent.
6. Compare token counts using the same tokenizer.
7. Compare the final answers and supporting evidence.
8. Explain how AgentSeek preserves important context while reducing unnecessary content.

The judges should be able to see the problem, use the tool, and understand the measured improvement.

---

## 15. Definition of done

### Core retrieval

- [ ] Search provider integration works.
- [ ] Webpage fetching and extraction work.
- [ ] Page sections preserve useful structure.
- [ ] BM25 retrieval works.
- [ ] Context expansion preserves necessary details.
- [ ] Insufficient evidence is reported instead of pretending the answer is complete.

### API and MCP

- [ ] `find` endpoint works.
- [ ] `inspect` endpoint works.
- [ ] `open` endpoint works.
- [ ] MCP server exposes all three tools.
- [ ] A separate MCP-compatible AI application connects successfully.

### Frontend and evaluation

- [ ] Dashboard is connected to the real backend.
- [ ] Search results and source links are visible.
- [ ] Extracted evidence is visible.
- [ ] Original and returned token counts are measured.
- [ ] Benchmark results include accuracy and evidence completeness.
- [ ] Demo data is clearly distinguished from real results.

### Team and submission

- [ ] Both members' branches are merged into `main`.
- [ ] Setup instructions work on a fresh clone.
- [ ] No secrets are committed.
- [ ] Deployed services are tested.
- [ ] Final demo is rehearsed.

---

## Our final goal

**AgentSeek is search infrastructure for AI agents:** it finds relevant sources and returns the minimum sufficient evidence needed to answer a question, helping agents use fewer tokens without sacrificing correctness.

**One repository. Two members. One integrated product.**
