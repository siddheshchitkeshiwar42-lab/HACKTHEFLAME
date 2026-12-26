import { useState } from 'react';
import { Save, RefreshCw, CheckCircle2, AlertCircle } from 'lucide-react';
import { checkBackendHealth } from '../services/api';

export default function Settings({ settings, onSaveSettings, onHealthUpdate }) {
  const [form, setForm] = useState(settings);
  const [savedToast, setSavedToast] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState(null);

  function handleSave(e) {
    e.preventDefault();
    onSaveSettings(form);
    setSavedToast(true);
    setTimeout(() => setSavedToast(false), 2000);
  }

  async function handleTest() {
    setTesting(true);
    const res = await checkBackendHealth(form.apiBaseUrl);
    setTestResult(res);
    onHealthUpdate(res);
    setTesting(false);
  }

  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h1 className="text-2xl font-bold text-white tracking-tight">Settings</h1>
        <p className="text-sm text-zinc-400 mt-1">
          Configure backend connection, search provider preference, and default token budget.
        </p>
      </div>

      <form
        onSubmit={handleSave}
        className="rounded-2xl glass-panel p-6 space-y-5"
      >
        <div>
          <label className="block text-xs font-medium text-zinc-300 mb-1.5">
            FastAPI Backend URL
          </label>
          <div className="flex gap-2">
            <input
              type="url"
              value={form.apiBaseUrl}
              onChange={(e) => setForm({ ...form, apiBaseUrl: e.target.value })}
              className="flex-1 bg-[#0E1015] border border-white/[0.08] rounded-xl px-3.5 py-2 text-sm text-white font-mono focus:outline-none focus:border-orange-500/50"
            />
            <button
              type="button"
              onClick={handleTest}
              disabled={testing}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#0E1015] border border-white/[0.1] text-xs font-medium text-zinc-200 hover:border-white/20"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${testing ? 'animate-spin' : ''}`} />
              Test
            </button>
          </div>
          {testResult && (
            <div
              className={`mt-2 text-xs flex items-center gap-1.5 ${
                testResult.online ? 'text-emerald-400' : 'text-amber-300'
              }`}
            >
              {testResult.online ? (
                <>
                  <CheckCircle2 className="w-3.5 h-3.5" /> Connected ({testResult.latencyMs}ms)
                </>
              ) : (
                <>
                  <AlertCircle className="w-3.5 h-3.5" /> Backend unreachable — Local sample fallback will be used
                </>
              )}
            </div>
          )}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-medium text-zinc-300 mb-1.5">
              Search Provider
            </label>
            <select
              value={form.searchProvider}
              onChange={(e) => setForm({ ...form, searchProvider: e.target.value })}
              className="w-full bg-[#0E1015] border border-white/[0.08] rounded-xl px-3.5 py-2 text-sm text-white focus:outline-none focus:border-orange-500/50"
            >
              <option value="tavily">Tavily</option>
              <option value="exa">Exa</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-zinc-300 mb-1.5">
              Default Context Budget (Tokens)
            </label>
            <select
              value={form.defaultMaxTokens}
              onChange={(e) => setForm({ ...form, defaultMaxTokens: Number(e.target.value) })}
              className="w-full bg-[#0E1015] border border-white/[0.08] rounded-xl px-3.5 py-2 text-sm text-white focus:outline-none focus:border-orange-500/50"
            >
              <option value={300}>300 tokens</option>
              <option value={500}>500 tokens</option>
              <option value={1000}>1,000 tokens</option>
            </select>
          </div>
        </div>

        <label className="flex items-center justify-between p-3.5 rounded-xl bg-[#0E1015] border border-white/[0.06] cursor-pointer">
          <div>
            <div className="text-sm font-medium text-white">Enable Sample Fallback</div>
            <div className="text-xs text-zinc-400">
              Use local sample payloads when the FastAPI server is offline.
            </div>
          </div>
          <input
            type="checkbox"
            checked={form.useDemoFallback}
            onChange={(e) => setForm({ ...form, useDemoFallback: e.target.checked })}
            className="w-4 h-4 accent-orange-500"
          />
        </label>

        <div className="flex items-center justify-between pt-2">
          <button
            type="submit"
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-orange-500 hover:bg-orange-400 text-white text-sm font-semibold transition"
          >
            <Save className="w-4 h-4" />
            Save Settings
          </button>

          {savedToast && (
            <span className="text-xs text-emerald-400 flex items-center gap-1">
              <CheckCircle2 className="w-4 h-4" /> Settings saved
            </span>
          )}
        </div>
      </form>
    </div>
  );
}

