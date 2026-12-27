import { useState } from 'react';
import {
  Search,
  Layers,
  FileText,
  ExternalLink,
  Loader2,
  AlertCircle,
  CheckCircle2,
  Sparkles,
  ArrowRight,
  ShieldCheck,
  Zap,
  Globe,
} from 'lucide-react';
import { findPages, inspectPage, openSlice } from '../services/api';

const TOKEN_BUDGETS = [300, 500, 800, 1000];

export default function Playground({ settings, initialQuery = '' }) {
  const [query, setQuery] = useState(initialQuery || 'React Hooks documentation');
  const [directUrl, setDirectUrl] = useState('');
  const [role, setRole] = useState(settings.defaultRole || 'answer a technical question');
  const [freshness, setFreshness] = useState(settings.defaultFreshness || 'any');
  const [maxTokens, setMaxTokens] = useState(settings.defaultMaxTokens || 500);

  const [findResult, setFindResult] = useState(null);
  const [inspectResult, setInspectResult] = useState(null);
  const [openResult, setOpenResult] = useState(null);
  const [selectedUrl, setSelectedUrl] = useState('');
  const [selectedSliceId, setSelectedSliceId] = useState('');

  const [loadingStep, setLoadingStep] = useState(null);
  const [error, setError] = useState('');
  const [isFallback, setIsFallback] = useState(false);

  async function handleFind(e) {
    e?.preventDefault();
    if (!query.trim()) return;
    setError('');
    setLoadingStep('find');
    setInspectResult(null);
    setOpenResult(null);
    setSelectedUrl('');
    setSelectedSliceId('');
    try {
      const res = await findPages(
        { query: query.trim(), role, freshness, max_results: 5 },
        settings
      );
      setFindResult(res.data);
      setIsFallback(res.isDemo);
    } catch (err) {
      setError(err.message || 'Failed to run /api/find');
    } finally {
      setLoadingStep(null);
    }
  }

  async function handleInspect(url) {
    const cleanUrl = (url || '').trim();
    if (!cleanUrl) return;
    setError('');
    setLoadingStep('inspect');
    setSelectedUrl(cleanUrl);
    setOpenResult(null);
    setSelectedSliceId('');
    try {
      const res = await inspectPage({ url: cleanUrl, query: query.trim() }, settings);
      setInspectResult(res.data);
      setIsFallback(res.isDemo);
    } catch (err) {
      setError(err.message || 'Failed to run /api/inspect');
    } finally {
      setLoadingStep(null);
    }
  }

  async function handleOpen(sliceId) {
    setError('');
    setLoadingStep('open');
    setSelectedSliceId(sliceId);
    try {
      const res = await openSlice(
        {
          url: selectedUrl,
          slice_id: sliceId,
          snapshot_id: inspectResult?.snapshot_id,
          query: query.trim(),
          max_tokens: Number(maxTokens) || 500,
        },
        settings
      );
      setOpenResult(res.data);
      setIsFallback(res.isDemo);
    } catch (err) {
      setError(err.message || 'Failed to run /api/open');
    } finally {
      setLoadingStep(null);
    }
  }

  // Pipeline-wide token accounting across find -> inspect -> open
  const findTokens = findResult?.response_tokens ?? 0;
  const inspectTokens = inspectResult?.response_tokens ?? 0;
  const openTokens = openResult?.returned_tokens ?? openResult?.token_count ?? 0;
  const totalReadTokens = findTokens + inspectTokens + openTokens;
  const rawPageTokens = inspectResult?.raw_tokens ?? openResult?.original_tokens ?? 0;
  const netSavedPercent =
    rawPageTokens > 0 && openResult
      ? Math.max(0, Number(((1 - totalReadTokens / rawPageTokens) * 100).toFixed(2)))
      : 0;

  const sectionList = inspectResult?.sections?.length
    ? inspectResult.sections
    : inspectResult?.outline || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">Retrieval Playground</h1>
          <p className="text-sm text-zinc-400 mt-1">
            End-to-end token optimization: <code className="text-orange-400">find</code> →{' '}
            <code className="text-orange-400">inspect</code> →{' '}
            <code className="text-orange-400">open</code>
          </p>
        </div>

        {isFallback && (
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium bg-white/[0.05] border border-white/15 text-zinc-300 self-start">
            <Sparkles className="w-3.5 h-3.5 text-orange-400" />
            Local Sample Fallback (backend offline)
          </span>
        )}
      </div>

      {/* Query Form */}
      <form
        onSubmit={handleFind}
        className="rounded-2xl glass-panel p-5 space-y-4"
      >
        <div className="flex flex-col md:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-zinc-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask a technical question..."
              className="w-full bg-[#0E1015] border border-white/[0.08] rounded-xl pl-10 pr-4 py-2.5 text-sm text-white placeholder:text-zinc-500 focus:outline-none focus:border-white/40"
            />
          </div>

          <button
            type="submit"
            disabled={loadingStep === 'find'}
            className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-orange-500 hover:bg-orange-400 disabled:opacity-60 text-white text-sm font-semibold transition shrink-0"
          >
            {loadingStep === 'find' ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Search className="w-4 h-4" />
            )}
            Run Find
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 pt-1">
          <div>
            <label className="block text-xs text-zinc-400 mb-1">Agent Role</label>
            <input
              type="text"
              value={role}
              onChange={(e) => setRole(e.target.value)}
              className="w-full bg-[#0E1015] border border-white/[0.08] rounded-xl px-3 py-2 text-xs text-zinc-200 focus:outline-none focus:border-white/35"
            />
          </div>

          <div>
            <label className="block text-xs text-zinc-400 mb-1">Freshness</label>
            <select
              value={freshness}
              onChange={(e) => setFreshness(e.target.value)}
              className="w-full bg-[#0E1015] border border-white/[0.08] rounded-xl px-3 py-2 text-xs text-zinc-200 focus:outline-none focus:border-white/35"
            >
              <option value="any">Any time</option>
              <option value="day">Past 24 hours</option>
              <option value="week">Past week</option>
              <option value="month">Past month</option>
              <option value="year">Past year</option>
            </select>
          </div>

          <div>
            <label className="block text-xs text-zinc-400 mb-1">Token Budget</label>
            <div className="flex items-center gap-1.5">
              {TOKEN_BUDGETS.map((b) => (
                <button
                  key={b}
                  type="button"
                  onClick={() => setMaxTokens(b)}
                  className={`flex-1 py-2 rounded-xl text-xs font-mono border transition ${
                    Number(maxTokens) === b
                      ? 'bg-orange-500/20 border-orange-500/50 text-orange-300'
                      : 'bg-[#0E1015] border-white/[0.08] text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  {b}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs text-zinc-400 mb-1">Or Inspect Direct URL</label>
            <div className="flex gap-1.5">
              <div className="relative flex-1 min-w-0">
                <Globe className="w-3.5 h-3.5 text-zinc-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
                <input
                  type="url"
                  value={directUrl}
                  onChange={(e) => setDirectUrl(e.target.value)}
                  placeholder="https://..."
                  className="w-full bg-[#0E1015] border border-white/[0.08] rounded-xl pl-8 pr-2.5 py-2 text-xs text-zinc-200 placeholder:text-zinc-600 focus:outline-none focus:border-white/35"
                />
              </div>
              <button
                type="button"
                disabled={!directUrl.trim() || loadingStep === 'inspect'}
                onClick={() => handleInspect(directUrl)}
                className="px-3 py-2 rounded-xl bg-white/[0.06] border border-white/[0.1] hover:border-white/35 disabled:opacity-40 text-xs font-medium text-white shrink-0 transition"
              >
                Inspect
              </button>
            </div>
          </div>
        </div>
      </form>

      {/* Pipeline-Wide Token Accounting Bar */}
      {(findResult || inspectResult || openResult) && (
        <div className="rounded-2xl glass-card p-4 grid grid-cols-2 sm:grid-cols-5 gap-3 items-center">
          <div>
            <div className="text-[11px] text-zinc-500 uppercase tracking-wider">Find Tokens</div>
            <div className="text-lg font-bold font-mono text-white mt-0.5">{findTokens}</div>
          </div>
          <div>
            <div className="text-[11px] text-zinc-500 uppercase tracking-wider">Inspect Tokens</div>
            <div className="text-lg font-bold font-mono text-white mt-0.5">{inspectTokens}</div>
          </div>
          <div>
            <div className="text-[11px] text-zinc-500 uppercase tracking-wider">Open Tokens</div>
            <div className="text-lg font-bold font-mono text-white mt-0.5">{openTokens}</div>
          </div>
          <div>
            <div className="text-[11px] text-zinc-500 uppercase tracking-wider">
              Total vs Full Page
            </div>
            <div className="text-sm font-mono text-zinc-200 mt-1">
              <span className="font-bold text-white">{totalReadTokens}</span>
              {rawPageTokens > 0 && <span className="text-zinc-500"> / {rawPageTokens}</span>}
            </div>
          </div>
          <div className="col-span-2 sm:col-span-1 flex items-center sm:justify-end gap-2">
            <Zap className="w-4 h-4 text-emerald-400 shrink-0" />
            <div className="sm:text-right">
              <div className="text-[11px] text-zinc-500 uppercase tracking-wider">Net Saved</div>
              <div className="text-lg font-bold font-mono text-emerald-400">
                {openResult ? `${netSavedPercent}%` : '—'}
              </div>
            </div>
          </div>
        </div>
      )}

      {error && (
        <div className="rounded-xl bg-red-500/10 border border-red-500/30 p-4 flex items-center gap-3 text-sm text-red-300">
          <AlertCircle className="w-5 h-5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* 3-Column Results Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Step 1: Find Results */}
        <div className="rounded-2xl glass-panel p-4 flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400 flex items-center gap-2">
              <Search className="w-3.5 h-3.5 text-orange-400" />
              1. Find Results
            </span>
            {findResult && (
              <span className="text-[11px] font-mono text-zinc-500">
                {findResult.provider ? `${findResult.provider} · ` : ''}
                {findResult.results?.length || 0} pages
              </span>
            )}
          </div>

          {!findResult ? (
            <div className="flex-1 flex items-center justify-center text-xs text-zinc-500 py-12 text-center">
              Run a query above to discover relevant webpages.
            </div>
          ) : (
            <div className="space-y-2.5">
              {findResult.warnings?.length > 0 && (
                <div className="p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/30 text-xs text-amber-300">
                  {findResult.warnings.join(' ')}
                </div>
              )}
              {findResult.results.map((item) => {
                const active = selectedUrl === item.url;
                return (
                  <button
                    key={item.url}
                    type="button"
                    onClick={() => handleInspect(item.url)}
                    className={`w-full text-left p-3 rounded-xl transition ${
                      active
                        ? 'bg-orange-500/15 border border-orange-500/45 shadow-[0_8px_24px_-8px_rgba(249,115,22,0.3)]'
                        : 'glass-subcard'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="text-sm font-semibold text-white line-clamp-1">
                        {item.title}
                      </div>
                      {item.trust_score != null && (
                        <span className="shrink-0 inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md bg-emerald-500/15 text-emerald-400 text-[10px] font-mono">
                          <ShieldCheck className="w-3 h-3" />
                          {Number(item.trust_score).toFixed(2)}
                        </span>
                      )}
                    </div>
                    <div className="text-[11px] text-orange-400/90 truncate mt-0.5 font-mono">
                      {item.url}
                    </div>
                    <p className="text-xs text-zinc-400 mt-1.5 line-clamp-2">{item.snippet}</p>
                    {item.why_it_fits && (
                      <p className="text-[11px] text-zinc-500 mt-1.5 italic line-clamp-1">
                        {item.why_it_fits}
                      </p>
                    )}
                    <div className="mt-2 flex items-center justify-between text-[11px]">
                      <span className="font-medium text-zinc-300 flex items-center gap-1">
                        Inspect sections <ArrowRight className="w-3 h-3" />
                      </span>
                      {(item.published_date || item.source_date) && (
                        <span className="text-zinc-500 font-mono">
                          {item.published_date || item.source_date}
                        </span>
                      )}
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Step 2: Inspect Sections */}
        <div className="rounded-2xl glass-panel p-4 flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400 flex items-center gap-2">
              <Layers className="w-3.5 h-3.5 text-orange-400" />
              2. Page Sections
            </span>
            {loadingStep === 'inspect' ? (
              <Loader2 className="w-4 h-4 animate-spin text-orange-400" />
            ) : (
              inspectResult && (
                <span className="text-[11px] font-mono text-zinc-500">
                  {inspectResult.clean_tokens} clean / {inspectResult.raw_tokens} raw
                </span>
              )
            )}
          </div>

          {!inspectResult ? (
            <div className="flex-1 flex items-center justify-center text-xs text-zinc-500 py-12 text-center">
              Select a webpage from Step 1 (or enter a direct URL) to inspect its ranked sections.
            </div>
          ) : (
            <div className="space-y-2.5">
              {inspectResult.warnings?.length > 0 && (
                <div className="p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/30 text-xs text-amber-300">
                  {inspectResult.warnings.join(' ')}
                </div>
              )}
              {sectionList.map((sec) => {
                const active = selectedSliceId === sec.slice_id;
                const score = sec.relevance_score ?? sec.score ?? 0;
                return (
                  <button
                    key={sec.slice_id}
                    type="button"
                    onClick={() => handleOpen(sec.slice_id)}
                    className={`w-full text-left p-3 rounded-xl transition ${
                      active
                        ? 'bg-orange-500/15 border border-orange-500/45 shadow-[0_8px_24px_-8px_rgba(249,115,22,0.3)]'
                        : 'glass-subcard'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] font-mono text-zinc-500">
                        {sec.slice_id}
                        {sec.token_count ? ` · ${sec.token_count} tok` : ''}
                      </span>
                      <span className="px-2 py-0.5 rounded-full text-[11px] font-mono bg-emerald-500/15 text-emerald-400">
                        score {Number(score).toFixed(2)}
                      </span>
                    </div>
                    <div className="text-sm font-semibold text-white mt-1">{sec.heading}</div>
                    {sec.heading_path?.length > 1 && (
                      <div className="text-[10px] text-zinc-500 truncate mt-0.5">
                        {sec.heading_path.join(' › ')}
                      </div>
                    )}
                    {sec.summary && (
                      <p className="text-xs text-zinc-400 mt-1 line-clamp-2">{sec.summary}</p>
                    )}
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Step 3: Open Evidence */}
        <div className="rounded-2xl glass-panel p-4 flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400 flex items-center gap-2">
              <FileText className="w-3.5 h-3.5 text-orange-400" />
              3. Compact Evidence
            </span>
            {loadingStep === 'open' && <Loader2 className="w-4 h-4 animate-spin text-orange-400" />}
          </div>

          {!openResult ? (
            <div className="flex-1 flex items-center justify-center text-xs text-zinc-500 py-12 text-center">
              Choose a section from Step 2 to extract its bounded context slice.
            </div>
          ) : (
            <div className="space-y-3 flex-1 flex flex-col">
              {openResult.warnings?.length > 0 && (
                <div className="p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/30 text-xs text-amber-300">
                  {openResult.warnings.join(' ')}
                </div>
              )}

              {/* Token Savings Card */}
              <div className="p-3 rounded-xl bg-[#0E1015] border border-white/[0.07] space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-zinc-400">Slice Token Reduction</span>
                  <span className="text-emerald-400 font-bold font-mono">
                    {openResult.token_reduction_percent}% saved
                  </span>
                </div>
                <div className="flex items-center justify-between text-[11px] font-mono text-zinc-400">
                  <span>Original: {openResult.original_tokens}</span>
                  <span>Returned: {openResult.returned_tokens ?? openResult.token_count}</span>
                </div>
                <div className="h-1.5 rounded-full bg-zinc-800 overflow-hidden">
                  <div
                    className="h-full bg-emerald-500 rounded-full"
                    style={{ width: `${Math.min(100, openResult.token_reduction_percent)}%` }}
                  />
                </div>
                <div className="flex items-center justify-between pt-1 flex-wrap gap-2">
                  <span className="inline-flex items-center gap-1 text-[11px] text-emerald-400 font-medium">
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    Status: {openResult.evidence_status}
                    {openResult.kept_conditions > 0
                      ? ` · ${openResult.kept_conditions} conditions kept`
                      : ''}
                  </span>
                  <a
                    href={openResult.url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-[11px] text-orange-400 hover:underline"
                  >
                    Source <ExternalLink className="w-3 h-3" />
                  </a>
                </div>
              </div>

              {/* Extracted Content */}
              <div className="p-3.5 rounded-xl bg-[#0E1015] border border-white/[0.07] flex-1 overflow-y-auto max-h-80">
                <div className="text-xs font-semibold text-orange-400 mb-1.5">
                  {openResult.heading || openResult.heading_path?.join(' › ')}
                </div>
                <pre className="text-xs text-zinc-200 whitespace-pre-wrap font-sans leading-relaxed">
                  {openResult.content || openResult.text}
                </pre>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
