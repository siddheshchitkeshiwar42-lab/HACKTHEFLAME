import {
  LayoutGrid,
  Search,
  Plug,
  BarChart3,
  Settings,
  Bell,
  Users,
  LogOut,
  X,
} from 'lucide-react';
import { useState } from 'react';

const NAV_ITEMS = [
  { id: 'overview', label: 'Overview', icon: LayoutGrid },
  { id: 'playground', label: 'Playground', icon: Search },
  { id: 'api-mcp', label: 'API & MCP', icon: Plug },
  { id: 'benchmark', label: 'Benchmark', icon: BarChart3 },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export function AgentSeekLogo() {
  return (
    <svg width="26" height="26" viewBox="0 0 28 28" fill="none" aria-hidden="true">
      <rect x="11.5" y="2.5" width="5" height="5" rx="1.2" transform="rotate(45 14 5)" fill="#F97316" />
      <rect x="18.5" y="9.5" width="5" height="5" rx="1.2" transform="rotate(45 21 12)" fill="#FB923C" />
      <rect x="11.5" y="16.5" width="5" height="5" rx="1.2" transform="rotate(45 14 19)" fill="#F97316" />
      <rect x="4.5" y="9.5" width="5" height="5" rx="1.2" transform="rotate(45 7 12)" fill="#EA580C" />
    </svg>
  );
}

export default function Layout({
  activePage,
  onNavigate,
  backendHealth,
  globalSearch,
  onGlobalSearchChange,
  onGlobalSearchSubmit,
  user,
  onSignOut,
  children,
}) {
  const [mobileSearchOpen, setMobileSearchOpen] = useState(false);

  const initials = (user?.name || 'AT')
    .split(' ')
    .map((w) => w[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();
  return (
    <div className="min-h-screen bg-black text-zinc-100 flex flex-col relative overflow-x-hidden">
      {/* Ambient background orbs for glassmorphism depth on pure black */}
      <div
        className="pointer-events-none fixed -top-24 right-[-6%] w-[540px] h-[360px] rounded-full opacity-35 blur-3xl z-0"
        style={{
          background:
            'radial-gradient(circle, rgba(249,115,22,0.22) 0%, rgba(148,163,184,0.08) 45%, transparent 72%)',
        }}
      />
      <div
        className="pointer-events-none fixed bottom-[-12%] left-[12%] w-[420px] h-[320px] rounded-full opacity-25 blur-3xl z-0"
        style={{
          background:
            'radial-gradient(circle, rgba(56,189,248,0.14) 0%, rgba(249,115,22,0.08) 45%, transparent 72%)',
        }}
      />

      {/* Top Header */}
      <header className="border-b border-white/[0.08] bg-black/75 backdrop-blur-2xl shadow-[0_8px_32px_rgba(0,0,0,0.65)] sticky top-0 z-30">
        <div className="h-16 px-4 sm:px-6 flex md:grid md:grid-cols-[1fr_minmax(300px,520px)_1fr] items-center justify-between gap-4">
          {/* Left: Brand */}
          <div className="flex items-center min-w-0">
            <button
              type="button"
              onClick={() => onNavigate('overview')}
              className="flex items-center gap-2.5 text-left focus:outline-none group shrink-0"
            >
              <div className="p-1.5 rounded-xl bg-white/[0.04] border border-white/[0.08] group-hover:border-white/30 group-hover:bg-white/[0.08] transition">
                <AgentSeekLogo />
              </div>
              <span className="text-[17px] font-semibold tracking-tight text-white group-hover:text-orange-400 transition-colors">
                AgentSeek
              </span>
            </button>
          </div>

          {/* Center: Attractive Glass Search Bar */}
          <form
            onSubmit={onGlobalSearchSubmit}
            className="hidden md:flex items-center relative w-full group"
          >
            <Search className="w-4 h-4 text-zinc-400 group-focus-within:text-white absolute left-4 pointer-events-none transition-colors z-10" />
            <input
              type="text"
              value={globalSearch}
              onChange={(e) => onGlobalSearchChange(e.target.value)}
              placeholder="Search anything in AgentSeek..."
              className="w-full bg-white/[0.045] backdrop-blur-xl border border-white/[0.11] rounded-2xl pl-11 pr-16 py-2.5 text-sm text-zinc-100 placeholder:text-zinc-500 shadow-[inset_0_1px_0_rgba(255,255,255,0.08),0_6px_24px_rgba(0,0,0,0.45)] hover:border-white/30 hover:bg-white/[0.06] focus:outline-none focus:border-white/45 focus:bg-white/[0.08] focus:shadow-[inset_0_1px_0_rgba(255,255,255,0.14),0_0_24px_-4px_rgba(255,255,255,0.18)] transition-all"
            />
            <kbd className="absolute right-3 px-2 py-0.5 rounded-lg bg-white/[0.06] border border-white/[0.1] text-[10px] font-mono text-zinc-400 pointer-events-none">
              Enter
            </kbd>
          </form>

          {/* Right: Notifications, Account */}
          <div className="flex items-center justify-end gap-4 sm:gap-6 pr-3 sm:pr-10 shrink-0">
            <button
              type="button"
              onClick={() => setMobileSearchOpen((v) => !v)}
              className="md:hidden p-2 rounded-xl bg-white/[0.04] border border-white/[0.08] text-zinc-400 hover:text-white hover:border-white/30 transition"
              aria-label="Toggle search"
            >
              {mobileSearchOpen ? <X className="w-4 h-4" /> : <Search className="w-4 h-4" />}
            </button>

            <button
              type="button"
              onClick={() => onNavigate('api-mcp')}
              className="relative p-2 rounded-xl bg-white/[0.04] border border-white/[0.08] text-zinc-400 hover:text-white hover:border-white/30 hover:bg-white/[0.08] transition"
              title="API & MCP Status"
            >
              <Bell className="w-4 h-4" />
              <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-orange-500 text-[10px] font-semibold text-white flex items-center justify-center shadow">
                2
              </span>
            </button>

            <div
              className="w-8 h-8 rounded-full bg-gradient-to-br from-orange-500 to-amber-600 flex items-center justify-center text-xs font-bold text-white ring-2 ring-white/15 hover:ring-white/45 transition cursor-pointer"
              title={user?.email || 'AgentSeek Team'}
            >
              {initials}
            </div>

            <button
              type="button"
              onClick={onSignOut}
              title="Sign out"
              className="sm:hidden p-2 rounded-xl bg-white/[0.04] border border-white/[0.08] text-zinc-400 hover:text-white hover:border-white/30 transition"
              aria-label="Sign out"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Mobile expandable search bar */}
        {mobileSearchOpen && (
          <form
            onSubmit={(e) => {
              onGlobalSearchSubmit(e);
              setMobileSearchOpen(false);
            }}
            className="md:hidden px-4 pb-3"
          >
            <div className="relative">
              <Search className="w-4 h-4 text-zinc-500 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                value={globalSearch}
                onChange={(e) => onGlobalSearchChange(e.target.value)}
                placeholder="Search anything in AgentSeek..."
                autoFocus
                className="w-full bg-white/[0.05] border border-white/[0.12] rounded-xl pl-10 pr-4 py-2 text-sm text-zinc-100 placeholder:text-zinc-500 focus:outline-none focus:border-white/40"
              />
            </div>
          </form>
        )}
      </header>

      {/* Body */}
      <div className="flex flex-1 min-h-0">
        {/* Sidebar */}
        <aside className="w-60 shrink-0 border-r border-white/[0.08] bg-black/60 backdrop-blur-xl flex flex-col justify-between p-4 hidden sm:flex relative z-20">
          <div>
            <div className="px-3 mb-2 text-[11px] font-semibold tracking-wider text-zinc-500 uppercase">
              Workspace
            </div>
            <nav className="space-y-1">
              {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
                const active = activePage === id;
                return (
                  <button
                    key={id}
                    type="button"
                    onClick={() => onNavigate(id)}
                    className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-all ${
                      active
                        ? 'bg-gradient-to-r from-orange-500/20 via-orange-500/10 to-transparent text-white border border-orange-500/35 shadow-[inset_0_1px_0_rgba(255,255,255,0.06)]'
                        : 'text-zinc-400 hover:text-zinc-100 hover:bg-white/[0.04] border border-transparent'
                    }`}
                  >
                    <Icon className={`w-4 h-4 ${active ? 'text-orange-400' : 'text-zinc-500'}`} />
                    {label}
                  </button>
                );
              })}
            </nav>
          </div>

          {/* Team card */}
          <div className="p-3 rounded-xl glass-card flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="w-8 h-8 rounded-full bg-zinc-800 border border-white/10 flex items-center justify-center text-zinc-300 shrink-0">
                <Users className="w-4 h-4" />
              </div>
              <div className="min-w-0">
                <div className="text-xs font-semibold text-zinc-100 truncate">
                  {user?.name || 'AgentSeek Team'}
                </div>
                <div className="text-[11px] text-zinc-500 truncate">
                  {user?.role || 'Hackathon Project'}
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={onSignOut}
              title="Sign out"
              className="p-1.5 rounded-lg text-zinc-500 hover:text-white hover:bg-white/10 transition shrink-0"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </aside>

        {/* Mobile Nav */}
        <div className="sm:hidden fixed bottom-0 inset-x-0 z-30 bg-black/85 backdrop-blur-xl border-t border-white/[0.08] flex justify-around py-2 px-1">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const active = activePage === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => onNavigate(id)}
                className={`flex flex-col items-center gap-1 px-2 py-1 rounded-lg text-[11px] ${
                  active ? 'text-orange-400' : 'text-zinc-500'
                }`}
              >
                <Icon className="w-4 h-4" />
                <span>{label}</span>
              </button>
            );
          })}
        </div>

        {/* Main Content */}
        <main className="flex-1 min-w-0 p-4 sm:p-5 md:p-7 pb-24 sm:pb-8 overflow-y-auto relative z-10">
          <div className="relative z-10 max-w-6xl mx-auto">{children}</div>
        </main>
      </div>
    </div>
  );
}

