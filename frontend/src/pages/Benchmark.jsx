import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Legend,
} from 'recharts';
import { Award, Target } from 'lucide-react';
import { BENCHMARK_COMPARISON } from '../data/mockData';

export default function Benchmark() {
  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">Benchmark Suite</h1>
          <p className="text-sm text-zinc-400 mt-1">
            Baseline retrieval vs. AgentSeek adaptive section retrieval (Problem 1).
          </p>
        </div>

        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium bg-amber-500/15 border border-amber-500/30 text-amber-300 self-start">
          Sample Benchmark Data · Replace with measured runs
        </span>
      </div>

      {/* Target Callout */}
      <div className="rounded-2xl glass-card border-orange-500/25 p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center gap-3.5">
          <div className="w-10 h-10 rounded-xl bg-orange-500/15 border border-orange-500/30 flex items-center justify-center shrink-0">
            <Target className="w-5 h-5 text-orange-400" />
          </div>
          <div>
            <div className="text-sm font-semibold text-white">
              Hackathon Target: ≥ 70% Token Reduction without losing answer accuracy
            </div>
            <div className="text-xs text-zinc-400 mt-0.5">
              Formula: <code className="text-zinc-200">(1 - returned_tokens / baseline_tokens) × 100</code>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2 text-emerald-400 text-sm font-semibold shrink-0">
          <Award className="w-4 h-4" />
          82% Achieved (Sample)
        </div>
      </div>

      {/* Comparison Chart */}
      <div className="rounded-2xl glass-card p-5">
        <h2 className="text-base font-semibold text-white mb-4">
          Token Reduction vs. Answer Accuracy & Completeness (%)
        </h2>
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={BENCHMARK_COMPARISON} margin={{ top: 10, right: 16, left: -12, bottom: 0 }}>
              <CartesianGrid stroke="rgba(255,255,255,0.05)" strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="method" stroke="#94A3B8" fontSize={12} tickLine={false} axisLine={false} />
              <YAxis stroke="#94A3B8" fontSize={12} tickLine={false} axisLine={false} unit="%" />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#14171F',
                  border: '1px solid rgba(255,255,255,0.1)',
                  borderRadius: '12px',
                  fontSize: '12px',
                  color: '#F4F4F5',
                }}
              />
              <Legend wrapperStyle={{ fontSize: '12px' }} />
              <Bar dataKey="tokenReduction" name="Token Reduction %" fill="#F97316" radius={[6, 6, 0, 0]} />
              <Bar dataKey="accuracy" name="Answer Accuracy %" fill="#22C55E" radius={[6, 6, 0, 0]} />
              <Bar dataKey="completeness" name="Evidence Completeness %" fill="#38BDF8" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Table */}
      <div className="rounded-2xl glass-panel overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-[#0E1015] text-xs uppercase text-zinc-400 border-b border-white/[0.07]">
              <tr>
                <th className="px-5 py-3.5">Method</th>
                <th className="px-5 py-3.5">Avg Tokens</th>
                <th className="px-5 py-3.5">Token Reduction</th>
                <th className="px-5 py-3.5">Accuracy</th>
                <th className="px-5 py-3.5">Completeness</th>
                <th className="px-5 py-3.5">Latency</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.06]">
              {BENCHMARK_COMPARISON.map((row) => (
                <tr
                  key={row.method}
                  className={
                    row.method === 'AgentSeek Adaptive' ? 'bg-orange-500/[0.06]' : 'hover:bg-white/[0.02]'
                  }
                >
                  <td className="px-5 py-3.5 font-medium text-white">{row.method}</td>
                  <td className="px-5 py-3.5 font-mono text-zinc-300">{row.avgTokens}</td>
                  <td className="px-5 py-3.5 font-mono text-orange-400">{row.tokenReduction}%</td>
                  <td className="px-5 py-3.5 font-mono text-emerald-400">{row.accuracy}%</td>
                  <td className="px-5 py-3.5 font-mono text-sky-400">{row.completeness}%</td>
                  <td className="px-5 py-3.5 font-mono text-zinc-300">{row.latency}s</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

