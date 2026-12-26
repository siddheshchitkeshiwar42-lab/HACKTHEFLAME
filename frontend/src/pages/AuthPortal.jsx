import { useState } from 'react';
import {
  Mail,
  Lock,
  User,
  Eye,
  EyeOff,
  ArrowRight,
  Sparkles,
  AlertCircle,
} from 'lucide-react';
import { AgentSeekLogo } from '../components/Layout';

const USERS_KEY = 'agentseek_demo_users_v1';

function getStoredUsers() {
  try {
    const raw = localStorage.getItem(USERS_KEY);
    if (raw) return JSON.parse(raw);
  } catch {
    // ignore storage errors
  }
  return [
    {
      name: 'AgentSeek Team',
      email: 'team@agentseek.dev',
      password: 'agentseek123',
      role: 'Hackathon Team',
    },
  ];
}

function saveStoredUsers(users) {
  localStorage.setItem(USERS_KEY, JSON.stringify(users));
}

export default function AuthPortal({ onAuthenticate }) {
  const [mode, setMode] = useState('signin'); // 'signin' | 'signup'
  const [name, setName] = useState('');
  const [email, setEmail] = useState('team@agentseek.dev');
  const [password, setPassword] = useState('agentseek123');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');

  function switchMode(nextMode) {
    setMode(nextMode);
    setError('');
    if (nextMode === 'signup') {
      setName('');
      setEmail('');
      setPassword('');
    } else {
      setEmail('team@agentseek.dev');
      setPassword('agentseek123');
    }
  }

  function handleSubmit(e) {
    e.preventDefault();
    setError('');

    const cleanEmail = email.trim().toLowerCase();
    if (!cleanEmail || !cleanEmail.includes('@')) {
      setError('Please enter a valid email address.');
      return;
    }
    if (password.length < 6) {
      setError('Password must be at least 6 characters.');
      return;
    }

    const users = getStoredUsers();

    if (mode === 'signup') {
      if (!name.trim()) {
        setError('Please enter your name.');
        return;
      }
      if (users.some((u) => u.email.toLowerCase() === cleanEmail)) {
        setError('An account with this email already exists. Try signing in.');
        return;
      }
      const newUser = {
        name: name.trim(),
        email: cleanEmail,
        password,
        role: 'Hackathon Member',
      };
      saveStoredUsers([...users, newUser]);
      onAuthenticate({
        name: newUser.name,
        email: newUser.email,
        role: newUser.role,
      });
      return;
    }

    const match = users.find(
      (u) => u.email.toLowerCase() === cleanEmail && u.password === password
    );
    if (!match) {
      setError('Invalid email or password. Try the default credentials below.');
      return;
    }

    onAuthenticate({
      name: match.name,
      email: match.email,
      role: match.role || 'Hackathon Member',
    });
  }

  function handleQuickDemo() {
    onAuthenticate({
      name: 'AgentSeek Team',
      email: 'team@agentseek.dev',
      role: 'Workspace Member',
    });
  }

  return (
    <div className="min-h-screen bg-black text-zinc-100 flex items-center justify-center p-5 relative overflow-hidden">
      {/* Ambient background glows */}
      <div
        className="pointer-events-none fixed -top-24 right-[-8%] w-[520px] h-[360px] rounded-full opacity-35 blur-3xl"
        style={{
          background:
            'radial-gradient(circle, rgba(249,115,22,0.22) 0%, rgba(148,163,184,0.08) 45%, transparent 72%)',
        }}
      />
      <div
        className="pointer-events-none fixed bottom-[-15%] left-[-6%] w-[440px] h-[320px] rounded-full opacity-25 blur-3xl"
        style={{
          background:
            'radial-gradient(circle, rgba(56,189,248,0.16) 0%, rgba(249,115,22,0.08) 45%, transparent 72%)',
        }}
      />

      <div className="w-full max-w-md relative z-10 space-y-5">
        {/* Brand Header */}
        <div className="flex flex-col items-center text-center">
          <div className="flex items-center gap-2.5 mb-2">
            <AgentSeekLogo />
            <span className="text-xl font-bold tracking-tight text-white">AgentSeek</span>
          </div>
          <p className="text-xs text-zinc-400">
            Intelligent search &amp; retrieval engine for AI agents
          </p>
        </div>

        {/* Glass Auth Card */}
        <div className="rounded-2xl glass-card p-6 space-y-5">
          {/* Workspace Banner */}
          <div className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-white/[0.03] border border-white/[0.08] text-[11px] text-zinc-300">
            <span className="flex items-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5 text-orange-400" />
              Workspace Access
            </span>
            <span className="text-zinc-500">Local Session</span>
          </div>

          {/* Mode Tabs */}
          <div className="grid grid-cols-2 gap-1 p-1 rounded-xl bg-black/60 border border-white/[0.08]">
            <button
              type="button"
              onClick={() => switchMode('signin')}
              className={`py-2 rounded-lg text-xs font-semibold transition ${
                mode === 'signin'
                  ? 'bg-orange-500 text-white shadow-sm'
                  : 'text-zinc-400 hover:text-white'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => switchMode('signup')}
              className={`py-2 rounded-lg text-xs font-semibold transition ${
                mode === 'signup'
                  ? 'bg-orange-500 text-white shadow-sm'
                  : 'text-zinc-400 hover:text-white'
              }`}
            >
              Sign Up
            </button>
          </div>

          {error && (
            <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-300 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-3.5">
            {mode === 'signup' && (
              <div>
                <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                  Full Name
                </label>
                <div className="relative">
                  <User className="w-4 h-4 text-zinc-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Alex Rivera"
                    className="w-full bg-white/[0.03] border border-white/[0.09] rounded-xl pl-10 pr-4 py-2.5 text-sm text-white placeholder:text-zinc-500 focus:outline-none focus:border-white/35 transition"
                  />
                </div>
              </div>
            )}

            <div>
              <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                Email Address
              </label>
              <div className="relative">
                <Mail className="w-4 h-4 text-zinc-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full bg-white/[0.03] border border-white/[0.09] rounded-xl pl-10 pr-4 py-2.5 text-sm text-white placeholder:text-zinc-500 focus:outline-none focus:border-white/35 transition"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-zinc-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full bg-white/[0.03] border border-white/[0.09] rounded-xl pl-10 pr-10 py-2.5 text-sm text-white placeholder:text-zinc-500 focus:outline-none focus:border-white/35 transition"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((s) => !s)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-zinc-500 hover:text-zinc-200"
                  aria-label="Toggle password visibility"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              className="w-full inline-flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-orange-500 hover:bg-orange-400 text-white text-sm font-semibold transition shadow-lg shadow-orange-500/20"
            >
              {mode === 'signin' ? 'Sign In to Workspace' : 'Create Account'}
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>

          <div className="relative flex items-center py-1">
            <div className="flex-grow border-t border-white/[0.08]" />
            <span className="shrink mx-3 text-[11px] text-zinc-500 uppercase tracking-wider">
              or
            </span>
            <div className="flex-grow border-t border-white/[0.08]" />
          </div>

          <button
            type="button"
            onClick={handleQuickDemo}
            className="w-full py-2.5 px-4 rounded-xl glass-subcard text-xs font-medium text-zinc-200 hover:text-white transition"
          >
            Continue instantly as AgentSeek Team
          </button>

          {mode === 'signin' && (
            <p className="text-[11px] text-center text-zinc-500">
              Team login: <code className="text-zinc-300">team@agentseek.dev</code> /{' '}
              <code className="text-zinc-300">agentseek123</code>
            </p>
          )}
        </div>
      </div>
    </div>
  );
}

