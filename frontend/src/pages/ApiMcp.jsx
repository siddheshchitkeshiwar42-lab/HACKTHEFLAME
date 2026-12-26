import { useState } from 'react';
import { Copy, Check, Server, Plug, Terminal } from 'lucide-react';

const ENDPOINTS = [
  {
    method: 'POST',
    path: '/api/find',
    description: 'Search for relevant webpages and return ranked URLs, titles, and snippets.',
    request: `{
  "query": "React Hooks documentation",
  "role": "answer a technical question",
  "freshness": "any",
  "max_results": 5
}`,
    response: `{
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
}`,
  },
  {
    method: 'POST',
    path: '/api/inspect',
    description: 'Fetch, clean, and split a webpage into ranked sections with slice IDs.',
    request: `{
  "url": "https://react.dev/",
  "query": "Which Hooks are available?"
}`,
    response: `{
  "url": "https://react.dev/",
  "snapshot_id": "snap-01",
  "sections": [
    {
      "slice_id": "section-001",
      "heading": "Built-in React Hooks",
      "summary": "Overview of the available built-in Hooks",
      "relevance_score": 0.91
    }
  ],
  "warnings": []
}`,
  },
  {
    method: 'POST',
    path: '/api/open',
    description: 'Return only the selected slice within the token budget and report token savings.',
    request: `{
  "url": "https://react.dev/",
  "slice_id": "section-001",
  "max_tokens": 500
}`,
    response: `{
  "url": "https://react.dev/",
  "slice_id": "section-001",
  "heading": "Built-in React Hooks",
  "content": "The selected section content...",
  "original_tokens": 4800,
  "returned_tokens": 420,
  "token_reduction_percent": 91.25,
  "evidence_status": "sufficient"
}`,
  },
];

export default function ApiMcp({ settings, backendHealth }) {
  const [copiedId, setCopiedId] = useState('');

  const mcpConfig = `{
  "mcpServers": {
    "agentseek": {
      "command": "python",
      "args": ["-m", "app.mcp.server"]
    }
  }
}`;

  function handleCopy(id, text) {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(''), 1500);
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white tracking-tight">API & MCP Reference</h1>
        <p className="text-sm text-zinc-400 mt-1">
          Shared retrieval engine exposed over FastAPI REST endpoints and the MCP Python SDK.
        </p>
      </div>

      {/* Connection Banner */}
      <div className="rounded-2xl glass-card p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-orange-500/15 border border-orange-500/30 flex items-center justify-center">
            <Server className="w-5 h-5 text-orange-400" />
          </div>
          <div>
            <div className="text-sm font-semibold text-white">Backend Base URL</div>
            <div className="text-xs font-mono text-zinc-400 mt-0.5">{settings.apiBaseUrl}</div>
          </div>
        </div>

        <span
          className={`px-3 py-1 rounded-full text-xs font-medium self-start sm:self-auto ${
            backendHealth.online
              ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/25'
              : 'bg-amber-500/15 text-amber-300 border border-amber-500/25'
          }`}
        >
          {backendHealth.online
            ? `Connected (${backendHealth.latencyMs}ms)`
            : 'Offline (start with uvicorn app.main:app --port 8000)'}
        </span>
      </div>

      {/* REST Endpoints */}
      <div className="space-y-4">
        <h2 className="text-base font-semibold text-white flex items-center gap-2">
          <Terminal className="w-4 h-4 text-orange-400" />
          REST API Endpoints
        </h2>

        {ENDPOINTS.map((ep) => (
          <div
            key={ep.path}
            className="rounded-2xl glass-card p-5 space-y-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="px-2.5 py-0.5 rounded-lg bg-orange-500/20 text-orange-300 text-xs font-mono font-semibold">
                  {ep.method}
                </span>
                <code className="text-sm font-mono text-white">{ep.path}</code>
              </div>
              <span className="text-xs text-zinc-400">{ep.description}</span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div className="rounded-xl bg-[#0E1015] border border-white/[0.06] p-3">
                <div className="flex items-center justify-between text-[11px] text-zinc-500 mb-2">
                  <span>Request Body</span>
                  <button
                    type="button"
                    onClick={() => handleCopy(`${ep.path}-req`, ep.request)}
                    className="text-zinc-400 hover:text-white flex items-center gap-1"
                  >
                    {copiedId === `${ep.path}-req` ? (
                      <Check className="w-3.5 h-3.5 text-emerald-400" />
                    ) : (
                      <Copy className="w-3.5 h-3.5" />
                    )}
                    Copy
                  </button>
                </div>
                <pre className="text-xs text-zinc-300 font-mono overflow-x-auto">{ep.request}</pre>
              </div>

              <div className="rounded-xl bg-[#0E1015] border border-white/[0.06] p-3">
                <div className="text-[11px] text-zinc-500 mb-2">Response Shape</div>
                <pre className="text-xs text-emerald-300/90 font-mono overflow-x-auto">
                  {ep.response}
                </pre>
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* MCP Server Setup */}
      <div className="rounded-2xl glass-card p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <Plug className="w-4 h-4 text-orange-400" />
            MCP Server Configuration
          </h2>
          <button
            type="button"
            onClick={() => handleCopy('mcp-cfg', mcpConfig)}
            className="text-xs text-zinc-400 hover:text-white flex items-center gap-1"
          >
            {copiedId === 'mcp-cfg' ? (
              <Check className="w-3.5 h-3.5 text-emerald-400" />
            ) : (
              <Copy className="w-3.5 h-3.5" />
            )}
            Copy Config
          </button>
        </div>
        <p className="text-xs text-zinc-400">
          Exposes <code className="text-zinc-200">find</code>,{' '}
          <code className="text-zinc-200">inspect</code>, and{' '}
          <code className="text-zinc-200">open</code> tools backed by{' '}
          <code className="text-zinc-200">services/pipeline.py</code>.
        </p>
        <pre className="rounded-xl bg-[#0E1015] border border-white/[0.06] p-3.5 text-xs font-mono text-zinc-200 overflow-x-auto">
          {mcpConfig}
        </pre>
      </div>
    </div>
  );
}

