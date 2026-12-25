import React, { useEffect, useState } from 'react';
import { CheckCircle2, Eye, EyeOff, KeyRound, ShieldCheck, User, X } from 'lucide-react';
import { changePasswordApi, updateProfileApi } from '../api';
import { useAppStore } from '../store';

interface Props {
  open: boolean;
  onClose: () => void;
}

export const AccountModal: React.FC<Props> = ({ open, onClose }) => {
  const { user, setUser } = useAppStore();
  const [tab, setTab] = useState<'profile' | 'security'>('profile');
  const [fullName, setFullName] = useState('');
  const [currentPw, setCurrentPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [confirmPw, setConfirmPw] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (open && user) {
      setFullName(user.full_name || '');
      setCurrentPw('');
      setNewPw('');
      setConfirmPw('');
      setMsg(null);
      setErr(null);
      setTab('profile');
    }
    // Reset only when the modal opens — not when `user` updates after saving profile.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  if (!open || !user) return null;

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    const clean = fullName.trim();
    if (!clean) {
      setErr('Display name cannot be empty.');
      return;
    }
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      const updated = await updateProfileApi(clean);
      setUser(updated);
      setMsg('Profile updated successfully.');
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : 'Failed to update profile.');
    } finally {
      setBusy(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    if (!currentPw) {
      setErr('Please enter your current password.');
      return;
    }
    if (newPw.length < 8) {
      setErr('New password must be at least 8 characters long.');
      return;
    }
    if (newPw !== confirmPw) {
      setErr('New password and confirmation do not match.');
      return;
    }
    setBusy(true);
    try {
      const notice = await changePasswordApi(currentPw, newPw);
      setCurrentPw('');
      setNewPw('');
      setConfirmPw('');
      setMsg(notice);
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : 'Failed to change password.');
    } finally {
      setBusy(false);
    }
  };

  const memberSince = (() => {
    try {
      return new Date(user.created_at).toLocaleDateString(undefined, { dateStyle: 'medium' });
    } catch {
      return user.created_at;
    }
  })();

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="fixed inset-0 bg-slate-950/70 backdrop-blur-[1px]" onClick={onClose} />
      <div className="relative z-10 w-full max-w-md bg-slate-900 border border-slate-700 rounded-xl shadow-2xl overflow-hidden">
        {/* Header */}
        <div className="px-5 py-3.5 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-full bg-sky-500/20 border border-sky-500/40 flex items-center justify-center text-sky-300 font-bold text-xs">
              {(user.full_name || user.email).slice(0, 2).toUpperCase()}
            </div>
            <div>
              <h2 className="text-sm font-bold text-white leading-tight">Account Settings</h2>
              <p className="text-[11px] text-slate-400">{user.email}</p>
            </div>
          </div>
          <button
            onClick={onClose}
            aria-label="Close account modal"
            className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-300"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>

        {/* Tabs */}
        <div className="px-5 pt-4">
          <div className="grid grid-cols-2 bg-slate-950 border border-slate-800 rounded-lg p-1 text-xs font-medium">
            <button
              type="button"
              onClick={() => {
                setTab('profile');
                setErr(null);
                setMsg(null);
              }}
              className={`py-1.5 rounded-md inline-flex items-center justify-center gap-1.5 transition ${
                tab === 'profile' ? 'bg-sky-500 text-slate-950 font-semibold' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <User className="w-3.5 h-3.5" /> Profile
            </button>
            <button
              type="button"
              onClick={() => {
                setTab('security');
                setErr(null);
                setMsg(null);
              }}
              className={`py-1.5 rounded-md inline-flex items-center justify-center gap-1.5 transition ${
                tab === 'security' ? 'bg-sky-500 text-slate-950 font-semibold' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <KeyRound className="w-3.5 h-3.5" /> Password
            </button>
          </div>
        </div>

        <div className="px-5 py-4 space-y-3">
          {msg && (
            <div className="text-xs text-emerald-200 bg-emerald-950/60 border border-emerald-700/70 rounded-lg px-3 py-2 flex items-start gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
              <span>{msg}</span>
            </div>
          )}
          {err && (
            <div className="text-xs text-red-200 bg-red-950/70 border border-red-800 rounded-lg px-3 py-2">
              {err}
            </div>
          )}

          {tab === 'profile' ? (
            <form onSubmit={handleSaveProfile} className="space-y-3 text-xs">
              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">Display Name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-slate-400 mb-1">Email Address (read-only)</label>
                <input
                  type="email"
                  disabled
                  value={user.email}
                  className="w-full bg-slate-950/60 border border-slate-800 rounded-lg px-3 py-2 text-xs text-slate-400"
                />
              </div>
              <div className="grid grid-cols-2 gap-2 text-[11px] bg-slate-950/50 border border-slate-800 rounded-lg p-2.5">
                <div>
                  <span className="text-slate-500">Role</span>
                  <div className="text-slate-200 font-semibold capitalize">{user.role}</div>
                </div>
                <div>
                  <span className="text-slate-500">Member Since</span>
                  <div className="text-slate-200 font-mono">{memberSince}</div>
                </div>
              </div>
              <button
                type="submit"
                disabled={busy}
                className="w-full py-2 rounded-lg bg-sky-500 hover:bg-sky-400 disabled:opacity-60 text-slate-950 font-semibold text-xs"
              >
                {busy ? 'Saving...' : 'Save Profile'}
              </button>
            </form>
          ) : (
            <form onSubmit={handleChangePassword} className="space-y-3 text-xs">
              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">Current Password</label>
                <div className="relative">
                  <input
                    type={showPw ? 'text' : 'password'}
                    required
                    autoComplete="current-password"
                    value={currentPw}
                    onChange={(e) => setCurrentPw(e.target.value)}
                    className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 pr-9 py-2 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPw((v) => !v)}
                    aria-label={showPw ? 'Hide passwords' : 'Show passwords'}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-300"
                  >
                    {showPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>
              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">New Password (min 8 chars)</label>
                <input
                  type={showPw ? 'text' : 'password'}
                  required
                  autoComplete="new-password"
                  value={newPw}
                  onChange={(e) => setNewPw(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">Confirm New Password</label>
                <input
                  type={showPw ? 'text' : 'password'}
                  required
                  autoComplete="new-password"
                  value={confirmPw}
                  onChange={(e) => setConfirmPw(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
                />
              </div>
              <div className="flex items-start gap-1.5 text-[10px] text-slate-400">
                <ShieldCheck className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                <span>Changing your password signs out all other active devices and rotates your session cookie.</span>
              </div>
              <button
                type="submit"
                disabled={busy}
                className="w-full py-2 rounded-lg bg-sky-500 hover:bg-sky-400 disabled:opacity-60 text-slate-950 font-semibold text-xs"
              >
                {busy ? 'Updating...' : 'Update Password'}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
};
