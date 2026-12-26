import { useEffect, useState } from 'react';
import Layout from './components/Layout';
import Overview from './pages/Overview';
import Playground from './pages/Playground';
import ApiMcp from './pages/ApiMcp';
import Benchmark from './pages/Benchmark';
import Settings from './pages/Settings';
import AuthPortal from './pages/AuthPortal';
import {
  loadSettings,
  saveSettings,
  checkBackendHealth,
} from './services/api';

const SESSION_KEY = 'agentseek_demo_session_v1';

function loadSession() {
  try {
    const raw = localStorage.getItem(SESSION_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export default function App() {
  const [user, setUser] = useState(() => loadSession());
  const [activePage, setActivePage] = useState('overview');
  const [settings, setSettings] = useState(() => loadSettings());
  const [backendHealth, setBackendHealth] = useState({ online: false, latencyMs: null });
  const [globalSearch, setGlobalSearch] = useState('');
  const [playgroundQuery, setPlaygroundQuery] = useState('');

  useEffect(() => {
    let mounted = true;
    checkBackendHealth(settings.apiBaseUrl).then((res) => {
      if (mounted) setBackendHealth(res);
    });
    return () => {
      mounted = false;
    };
  }, [settings.apiBaseUrl]);

  function handleAuthenticate(sessionUser) {
    setUser(sessionUser);
    localStorage.setItem(SESSION_KEY, JSON.stringify(sessionUser));
  }

  function handleSignOut() {
    setUser(null);
    localStorage.removeItem(SESSION_KEY);
  }

  function handleSaveSettings(next) {
    setSettings(next);
    saveSettings(next);
  }

  function handleGlobalSearchSubmit(e) {
    e.preventDefault();
    if (!globalSearch.trim()) return;
    setPlaygroundQuery(globalSearch.trim());
    setActivePage('playground');
  }

  if (!user) {
    return <AuthPortal onAuthenticate={handleAuthenticate} />;
  }

  return (
    <Layout
      activePage={activePage}
      onNavigate={setActivePage}
      backendHealth={backendHealth}
      globalSearch={globalSearch}
      onGlobalSearchChange={setGlobalSearch}
      onGlobalSearchSubmit={handleGlobalSearchSubmit}
      user={user}
      onSignOut={handleSignOut}
    >
      {activePage === 'overview' && (
        <Overview backendHealth={backendHealth} onNavigate={setActivePage} />
      )}
      {activePage === 'playground' && (
        <Playground
          key={playgroundQuery || 'default'}
          settings={settings}
          initialQuery={playgroundQuery}
        />
      )}
      {activePage === 'api-mcp' && (
        <ApiMcp settings={settings} backendHealth={backendHealth} />
      )}
      {activePage === 'benchmark' && <Benchmark />}
      {activePage === 'settings' && (
        <Settings
          settings={settings}
          onSaveSettings={handleSaveSettings}
          onHealthUpdate={setBackendHealth}
        />
      )}
    </Layout>
  );
}
