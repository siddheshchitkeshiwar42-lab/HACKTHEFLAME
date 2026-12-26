import {
  DEMO_FIND_RESPONSE,
  DEMO_INSPECT_RESPONSE,
  DEMO_OPEN_RESPONSE,
} from '../data/mockData';

const DEFAULT_SETTINGS = {
  apiBaseUrl: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000',
  searchProvider: 'tavily',
  defaultMaxTokens: 500,
  defaultRole: 'answer a technical question',
  defaultFreshness: 'any',
  useDemoFallback: true,
};

const STORAGE_KEY = 'agentseek_settings_v1';

export function loadSettings() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return DEFAULT_SETTINGS;
    return { ...DEFAULT_SETTINGS, ...JSON.parse(raw) };
  } catch {
    return DEFAULT_SETTINGS;
  }
}

export function saveSettings(settings) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
}

export async function checkBackendHealth(apiBaseUrl) {
  const base = (apiBaseUrl || DEFAULT_SETTINGS.apiBaseUrl).replace(/\/+$/, '');
  const started = performance.now();
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 2500);
    const res = await fetch(`${base}/health`, { signal: controller.signal });
    clearTimeout(timer);
    if (!res.ok) {
      return { online: false, latencyMs: null };
    }
    return { online: true, latencyMs: Math.round(performance.now() - started) };
  } catch {
    return { online: false, latencyMs: null };
  }
}

async function postJson(apiBaseUrl, path, body) {
  const base = (apiBaseUrl || DEFAULT_SETTINGS.apiBaseUrl).replace(/\/+$/, '');
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 15000);
  try {
    const res = await fetch(`${base}${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: controller.signal,
    });
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const errJson = await res.json();
        detail = errJson?.detail || JSON.stringify(errJson);
      } catch {
        const errText = await res.text().catch(() => '');
        if (errText) detail = errText;
      }
      throw new Error(`API ${res.status}: ${detail}`);
    }
    return await res.json();
  } finally {
    clearTimeout(timer);
  }
}

export async function findPages(payload, settings) {
  try {
    const data = await postJson(settings.apiBaseUrl, '/api/find', payload);
    return { data, isDemo: false };
  } catch (err) {
    if (!settings.useDemoFallback) throw err;
    await new Promise((r) => setTimeout(r, 350));
    return { data: DEMO_FIND_RESPONSE(payload.query), isDemo: true, fallbackReason: err.message };
  }
}

export async function inspectPage(payload, settings) {
  try {
    const data = await postJson(settings.apiBaseUrl, '/api/inspect', payload);
    return { data, isDemo: false };
  } catch (err) {
    if (!settings.useDemoFallback) throw err;
    await new Promise((r) => setTimeout(r, 350));
    return { data: DEMO_INSPECT_RESPONSE(payload.url), isDemo: true, fallbackReason: err.message };
  }
}

export async function openSlice(payload, settings) {
  try {
    const data = await postJson(settings.apiBaseUrl, '/api/open', payload);
    return { data, isDemo: false };
  } catch (err) {
    if (!settings.useDemoFallback) throw err;
    await new Promise((r) => setTimeout(r, 300));
    return {
      data: DEMO_OPEN_RESPONSE(payload.url, payload.slice_id, payload.max_tokens),
      isDemo: true,
      fallbackReason: err.message,
    };
  }
}

