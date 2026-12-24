import React, { useState } from 'react';
import { CheckCircle2, Eye, EyeOff, Lock, LogIn, Mail, User, UserPlus } from 'lucide-react';
import { useAppStore } from '../store';

export const AuthPage: React.FC = () => {
  const { login, register, authBusy, authError, authNotice, clearAuthError, clearAuthNotice } = useAppStore();
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  const switchMode = (next: 'login' | 'register') => {
    setMode(next);
    setLocalError(null);
    clearAuthError();
    if (next === 'register') clearAuthNotice();
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLocalError(null);
    clearAuthError();
    clearAuthNotice();

    const trimmedEmail = email.trim();
    if (!trimmedEmail || !trimmedEmail.includes('@')) {
      setLocalError('Please enter a valid email address.');
      return;
    }
    if (mode === 'register' && password.length < 8) {
      setLocalError('Password must be at least 8 characters long.');
      return;
    }
    if (!password) {
      setLocalError('Please enter your password.');
      return;
    }

    if (mode === 'login') {
      await login(trimmedEmail, password);
    } else {
      const ok = await register(trimmedEmail, password, fullName.trim());
      if (ok) {
        setPassword('');
        setFullName('');
        setMode('login');
      }
    }
  };

  const displayedError = localError || authError;

  return (
    <div className="min-h-screen w-screen bg-slate-950 text-slate-100 flex items-center justify-center p-4 relative overflow-hidden">
      {/* Subtle architectural grid backdrop */}
      <div
        className="pointer-events-none absolute inset-0 opacity-[0.07]"
        style={{
          backgroundImage:
            'linear-gradient(to right, #38bdf8 1px, transparent 1px), linear-gradient(to bottom, #38bdf8 1px, transparent 1px)',
          backgroundSize: '40px 40px',
        }}
      />
      <div className="pointer-events-none absolute -top-40 left-1/2 -translate-x-1/2 w-[620px] h-[360px] rounded-full bg-sky-500/15 blur-3xl" />

      <div className="relative z-10 w-full max-w-md bg-slate-900/95 border border-slate-800 rounded-xl shadow-2xl overflow-hidden">
        {/* Brand Header */}
        <div className="px-7 pt-7 pb-5 border-b border-slate-800/80 flex items-center gap-3">
          <div className="px-2.5 h-9 rounded-lg bg-gradient-to-br from-sky-500 to-blue-700 flex items-center justify-center font-black text-xs tracking-tight text-white shadow-lg whitespace-nowrap">
            P 360
          </div>
          <div>
            <h1 className="text-lg font-bold tracking-wide text-white leading-tight">PEB 360</h1>
            <p className="text-[11px] text-slate-400">
              Structural Design, 3D Detailing &amp; Estimation Workbench
            </p>
          </div>
        </div>

        {/* Mode Switcher */}
        <div className="px-7 pt-5">
          <div className="grid grid-cols-2 bg-slate-950 border border-slate-800 rounded-lg p-1 text-xs font-medium">
            <button
              type="button"
              onClick={() => switchMode('login')}
              className={`py-1.5 rounded-md transition ${
                mode === 'login'
                  ? 'bg-sky-500 text-slate-950 font-semibold shadow'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => switchMode('register')}
              className={`py-1.5 rounded-md transition ${
                mode === 'register'
                  ? 'bg-sky-500 text-slate-950 font-semibold shadow'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Create Account
            </button>
          </div>
        </div>

        {/* Form */}
        <form onSubmit={handleSubmit} className="px-7 py-5 space-y-4">
          {mode === 'register' && (
            <div>
              <label htmlFor="auth-fullname" className="block text-[11px] font-medium text-slate-300 mb-1">
                Full Name
              </label>
              <div className="relative">
                <User className="w-4 h-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  id="auth-fullname"
                  type="text"
                  autoComplete="name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Engineer Name"
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg pl-9 pr-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-sky-500"
                />
              </div>
            </div>
          )}

          <div>
            <label htmlFor="auth-email" className="block text-[11px] font-medium text-slate-300 mb-1">
              Email Address
            </label>
            <div className="relative">
              <Mail className="w-4 h-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                id="auth-email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
                className="w-full bg-slate-950 border border-slate-700 rounded-lg pl-9 pr-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-sky-500"
              />
            </div>
          </div>

          <div>
            <label htmlFor="auth-password" className="block text-[11px] font-medium text-slate-300 mb-1">
              Password
            </label>
            <div className="relative">
              <Lock className="w-4 h-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                id="auth-password"
                type={showPassword ? 'text' : 'password'}
                required
                autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={mode === 'register' ? 'Minimum 8 characters' : 'Enter password'}
                className="w-full bg-slate-950 border border-slate-700 rounded-lg pl-9 pr-9 py-2 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-sky-500"
              />
              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-300"
              >
                {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>

          {authNotice && !displayedError && (
            <div
              role="status"
              className="text-xs text-emerald-200 bg-emerald-950/60 border border-emerald-700/70 rounded-lg px-3 py-2 flex items-start gap-2"
            >
              <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
              <span>{authNotice}</span>
            </div>
          )}

          {displayedError && (
            <div
              role="alert"
              className="text-xs text-red-200 bg-red-950/70 border border-red-800/80 rounded-lg px-3 py-2"
            >
              {displayedError}
            </div>
          )}

          <button
            type="submit"
            disabled={authBusy}
            className="w-full py-2.5 rounded-lg bg-sky-500 hover:bg-sky-400 disabled:opacity-60 text-slate-950 font-semibold text-xs inline-flex items-center justify-center gap-1.5 transition shadow"
          >
            {mode === 'login' ? (
              <>
                <LogIn className="w-4 h-4" />
                {authBusy ? 'Signing in...' : 'Sign In to Workbench'}
              </>
            ) : (
              <>
                <UserPlus className="w-4 h-4" />
                {authBusy ? 'Creating account...' : 'Create Account'}
              </>
            )}
          </button>
        </form>

        <div className="px-7 py-3 bg-slate-950/70 border-t border-slate-800/80 text-[10px] text-slate-500 text-center leading-relaxed">
          Session secured with HttpOnly cookie &amp; scrypt password hashing. Saved projects are isolated per account.
        </div>
      </div>
    </div>
  );
};
