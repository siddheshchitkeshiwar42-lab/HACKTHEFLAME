import { useState } from 'react';
import {
  Search,
  Zap,
  Clock,
  Bot,
  TrendingUp,
  TrendingDown,
  BarChart2,
  HeartPulse,
  CheckCircle2,
  Rocket,
  ArrowRight,
  Server,
  Plug,
  Database,
} from 'lucide-react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from 'recharts';
import {
  OVERVIEW_KPIS,
  SEARCH_ACTIVITY_SERIES,
  RECENT_ACTIVITY,
} from '../data/mockData';

const KPI_ICONS = {
  searches: Search,
  tokens: Zap,
  latency: Clock,
  agents: Bot,
};

const TIMEFRAMES = ['24H', '7D', '30D', '90D'];

export default function Overview({ backendHealth, onNavigate }) {
  const [timeframe, setTimeframe] = useState('7D');
  const chartData = SEARCH_ACTIVITY_SERIES[timeframe];

  const healthItems = [
    {
      label: 'API Services',
      percent: backendHealth.online ? 100 : 100,
      statusText: backendHealth.online ? '100%' : 'Local',
      icon: Server,
      barColor: 'bg-emerald-500',
    },
    {
      label: 'MCP Server',
      percent: 100,
      statusText: backendHealth.online ? '100%' : 'Ready',
      icon: Plug,
      barColor: 'bg-emerald-500',
    },
    {
      label: 'Cache Performance',
      percent: 98,
      statusText: '98%',
      icon: Database,
      barColor: 'bg-orange-500',
    },
  ];

  return (
    <div className="space-y-6">
      {/* Hero Banner */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl md:text-3xl font-bold tracking-tight text-white flex items-center gap-2.5">
            <span>👋</span>
            <span>
              Welcome back, <span className="text-orange-500">Team!</span>
            </span>
          </h1>
          <p className="text-sm text-zinc-400 mt-1">
            Your intelligent search and retrieval engine for AI agents.
          </p>
        </div>

        {!backendHealth.online && (
          <span className="inline-flex items-center gap-1.5 self-start sm:self-auto px-3 py-1 rounded-full text-xs font-medium bg-zinc-800/80 border border-white/10 text-zinc-300">
            Sample Telemetry · Connect FastAPI for live metrics
          </span>
        )}
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {OVERVIEW_KPIS.map((kpi) => {
          const Icon = KPI_ICONS[kpi.id];
          const sparkData = kpi.sparkline.map((v, idx) => ({ idx, v }));
          return (
            <div
              key={kpi.id}
              className="rounded-2xl glass-card p-4"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div
                    className="w-10 h-10 rounded-xl flex items-center justify-center border border-white/[0.07]"
                    style={{ backgroundColor: `${kpi.accent}18` }}
                  >
                    <Icon className="w-5 h-5" style={{ color: kpi.accent }} />
                  </div>
                  <div>
                    <div className="text-xs font-medium text-zinc-400">{kpi.label}</div>
                    <div className="text-2xl font-bold text-white mt-0.5 tracking-tight">
                      {kpi.value}
                    </div>
                  </div>
                </div>
              </div>

              <div className="mt-3 flex items-end justify-between">
                <div
                  className={`inline-flex items-center gap-1 text-xs font-medium ${
                    kpi.id === 'latency' ? 'text-emerald-400' : 'text-emerald-400'
                  }`}
                >
                  {kpi.trendUp ? (
                    <TrendingUp className="w-3.5 h-3.5" />
                  ) : (
                    <TrendingDown className="w-3.5 h-3.5" />
                  )}
                  <span>{kpi.trend}</span>
                </div>

                <div className="w-20 h-8">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={sparkData}>
                      <Line
                        type="monotone"
                        dataKey="v"
                        stroke={kpi.accent}
                        strokeWidth={2}
                        dot={false}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Middle Row: Search Activity + System Health */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Search Activity Chart */}
        <div className="lg:col-span-2 rounded-2xl glass-card p-5">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
            <div className="flex items-center gap-2.5">
              <BarChart2 className="w-5 h-5 text-orange-400" />
              <h2 className="text-base font-semibold text-white">Search Activity</h2>
            </div>

            <div className="flex items-center gap-1 bg-[#0E1015] p-1 rounded-xl border border-white/[0.07]">
              {TIMEFRAMES.map((tf) => (
                <button
                  key={tf}
                  type="button"
                  onClick={() => setTimeframe(tf)}
                  className={`px-2.5 py-1 rounded-lg text-xs font-medium transition ${
                    timeframe === tf
                      ? 'bg-orange-500 text-white shadow-sm'
                      : 'text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  {tf}
                </button>
              ))}
            </div>
          </div>

          <div className="flex items-center gap-5 text-xs text-zinc-400 mb-3 justify-center">
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-orange-500" />
              Searches
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-emerald-500" />
              Tokens Saved
            </span>
          </div>

          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid stroke="rgba(255,255,255,0.05)" strokeDasharray="3 3" vertical={false} />
                <XAxis
                  dataKey="label"
                  stroke="#64748B"
                  fontSize={12}
                  tickLine={false}
                  axisLine={false}
                />
                <YAxis
                  stroke="#64748B"
                  fontSize={12}
                  tickLine={false}
                  axisLine={false}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#14171F',
                    border: '1px solid rgba(255,255,255,0.1)',
                    borderRadius: '12px',
                    fontSize: '12px',
                    color: '#F4F4F5',
                  }}
                />
                <Line
                  type="monotone"
                  dataKey="searches"
                  name="Searches"
                  stroke="#F97316"
                  strokeWidth={2.5}
                  dot={{ r: 3.5, fill: '#F97316', strokeWidth: 0 }}
                  activeDot={{ r: 5 }}
                />
                <Line
                  type="monotone"
                  dataKey="tokensSaved"
                  name="Tokens Saved (k)"
                  stroke="#22C55E"
                  strokeWidth={2.5}
                  dot={{ r: 3.5, fill: '#22C55E', strokeWidth: 0 }}
                  activeDot={{ r: 5 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* System Health */}
        <div className="rounded-2xl glass-card p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-5">
              <div className="flex items-center gap-2.5">
                <HeartPulse className="w-5 h-5 text-orange-400" />
                <h2 className="text-base font-semibold text-white">System Health</h2>
              </div>
              <span
                className={`px-2.5 py-0.5 rounded-full text-xs font-medium ${
                  backendHealth.online
                    ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/25'
                    : 'bg-amber-500/15 text-amber-300 border border-amber-500/25'
                }`}
              >
                {backendHealth.online ? 'Healthy' : 'Standby'}
              </span>
            </div>

            <div className="space-y-5">
              {healthItems.map((item) => {
                const ItemIcon = item.icon;
                return (
                  <div key={item.label} className="space-y-2">
                    <div className="flex items-center justify-between text-xs">
                      <span className="flex items-center gap-2 text-zinc-200 font-medium">
                        <ItemIcon className="w-4 h-4 text-sky-400" />
                        {item.label}
                      </span>
                      <span className="text-zinc-400 font-mono">{item.statusText}</span>
                    </div>
                    <div className="h-2 rounded-full bg-[#0E1015] overflow-hidden border border-white/[0.04]">
                      <div
                        className={`h-full rounded-full ${item.barColor}`}
                        style={{ width: `${item.percent}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="mt-6 pt-4 border-t border-white/[0.07] text-xs text-zinc-500 flex items-center justify-between">
            <span>Retrieval pipeline: BM25 + Context Expansion</span>
            <button
              type="button"
              onClick={() => onNavigate('settings')}
              className="text-orange-400 hover:text-orange-300 font-medium"
            >
              Configure
            </button>
          </div>
        </div>
      </div>

      {/* Bottom Row: Recent Activity + CTA */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 rounded-2xl glass-card p-5">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Zap className="w-4 h-4 text-orange-400" />
              <h2 className="text-base font-semibold text-white">Recent Activity</h2>
            </div>
            <button
              type="button"
              onClick={() => onNavigate('playground')}
              className="text-xs font-medium text-orange-400 hover:text-orange-300 flex items-center gap-1"
            >
              View All <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="divide-y divide-white/[0.06]">
            {RECENT_ACTIVITY.map((act) => (
              <div key={act.id} className="py-3 first:pt-0 last:pb-0 flex items-center justify-between gap-4">
                <div className="flex items-center gap-3 min-w-0">
                  <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
                  <div className="min-w-0">
                    <div className="text-sm text-zinc-200 font-medium truncate">{act.title}</div>
                    <div className="text-xs text-zinc-500 truncate">{act.detail}</div>
                  </div>
                </div>
                <span className="text-xs text-zinc-500 shrink-0">{act.time}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Smarter Search CTA Card */}
        <div className="rounded-2xl glass-card border-orange-500/25 p-5 flex flex-col justify-between relative overflow-hidden">
          <div
            className="pointer-events-none absolute -right-10 -bottom-10 w-44 h-44 rounded-full blur-2xl opacity-40"
            style={{ background: 'radial-gradient(circle, #F97316 0%, transparent 70%)' }}
          />
          <div className="relative z-10">
            <div className="w-10 h-10 rounded-xl bg-orange-500/15 border border-orange-500/30 flex items-center justify-center mb-3">
              <Rocket className="w-5 h-5 text-orange-400" />
            </div>
            <h3 className="text-lg font-bold text-white leading-snug">
              Smarter Search.
              <br />
              Smaller Context.
            </h3>
            <p className="text-xs text-zinc-400 mt-2 leading-relaxed">
              AgentSeek reduces unnecessary content while preserving what matters for accurate answers.
            </p>
          </div>

          <button
            type="button"
            onClick={() => onNavigate('playground')}
            className="relative z-10 mt-5 inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-orange-500 hover:bg-orange-400 text-white text-sm font-semibold transition shadow-lg shadow-orange-500/20 self-start"
          >
            Try Playground <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
}

