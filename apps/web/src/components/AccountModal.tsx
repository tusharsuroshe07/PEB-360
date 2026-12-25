import React, { useEffect, useRef, useState } from 'react';
import { Building2, CheckCircle2, Eye, EyeOff, KeyRound, ShieldCheck, Trash2, Upload, User, X } from 'lucide-react';
import { changePasswordApi, updateBrandingApi, updateProfileApi } from '../api';
import { useAppStore } from '../store';

interface Props {
  open: boolean;
  onClose: () => void;
}

export const AccountModal: React.FC<Props> = ({ open, onClose }) => {
  const { user, setUser } = useAppStore();
  const [tab, setTab] = useState<'profile' | 'branding' | 'security'>('profile');
  const [fullName, setFullName] = useState('');
  const [companyName, setCompanyName] = useState('');
  const [companyAddress, setCompanyAddress] = useState('');
  const [companyContact, setCompanyContact] = useState('');
  const [companyFooter, setCompanyFooter] = useState('');
  const [companyLogo, setCompanyLogo] = useState('');
  const [currentPw, setCurrentPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [confirmPw, setConfirmPw] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const logoInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (open && user) {
      setFullName(user.full_name || '');
      setCompanyName(user.company_name || '');
      setCompanyAddress(user.company_address || '');
      setCompanyContact(user.company_contact || '');
      setCompanyFooter(user.company_footer || '');
      setCompanyLogo(user.company_logo_data_url || '');
      setCurrentPw('');
      setNewPw('');
      setConfirmPw('');
      setMsg(null);
      setErr(null);
      setTab('profile');
    }
    // Reset only when the modal opens — not when `user` updates after saving profile/branding.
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

  const handleLogoPick = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) {
      setErr('Logo must be a PNG, JPG, or WebP image.');
      return;
    }
    if (file.size > 512 * 1024) {
      setErr('Logo image must be 512 KB or smaller.');
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      setErr(null);
      setMsg(null);
      setCompanyLogo(String(reader.result || ''));
    };
    reader.readAsDataURL(file);
  };

  const handleSaveBranding = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      const updated = await updateBrandingApi({
        company_name: companyName.trim(),
        company_address: companyAddress.trim(),
        company_contact: companyContact.trim(),
        company_footer: companyFooter.trim(),
        company_logo_data_url: companyLogo,
      });
      setUser(updated);
      setCompanyLogo(updated.company_logo_data_url || '');
      setMsg('PDF branding saved successfully.');
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : 'Failed to save branding.');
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
          <div className="grid grid-cols-3 bg-slate-950 border border-slate-800 rounded-lg p-1 text-xs font-medium">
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
                setTab('branding');
                setErr(null);
                setMsg(null);
              }}
              className={`py-1.5 rounded-md inline-flex items-center justify-center gap-1.5 transition ${
                tab === 'branding' ? 'bg-sky-500 text-slate-950 font-semibold' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <Building2 className="w-3.5 h-3.5" /> Branding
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
          ) : tab === 'branding' ? (
            <form onSubmit={handleSaveBranding} className="space-y-2.5 text-xs">
              {/* Live PDF Letterhead Preview */}
              <div className="rounded-lg overflow-hidden border border-slate-700 shadow-sm">
                <div className="bg-white px-3 py-2 flex items-center justify-between gap-2 border-b-2 border-sky-600">
                  <div className="flex items-center gap-2.5 min-w-0">
                    {companyLogo && (
                      <div className="pr-2.5 border-r border-slate-300 shrink-0 flex items-center">
                        <img src={companyLogo} alt="Company logo preview" className="h-7 max-w-[78px] object-contain" />
                      </div>
                    )}
                    <div className="min-w-0 leading-tight">
                      <div className="text-[9.5px] font-bold text-slate-900 truncate">
                        {(companyName.trim() || 'PEB 360').toUpperCase()}
                      </div>
                      <div className="text-[7.5px] text-slate-600 truncate">
                        {companyAddress.trim() || 'Company address appears here'}
                      </div>
                      {companyContact.trim() && (
                        <div className="text-[7.5px] text-slate-500 truncate">{companyContact.trim()}</div>
                      )}
                    </div>
                  </div>
                  <div className="text-right shrink-0 leading-tight text-[7.5px] text-slate-600">
                    <div>Ref: <b className="text-slate-800">PEB360</b></div>
                    <div className="text-emerald-700 font-bold">PASS</div>
                  </div>
                </div>
                <div className="bg-slate-950 border-l-[3px] border-sky-500 px-3 py-1.5">
                  <div className="text-[9px] font-bold tracking-wide text-white">COMMERCIAL PROPOSAL &amp; QUOTATION</div>
                </div>
              </div>

              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">Company Logo (PNG / JPG / WebP, max 512 KB)</label>
                <div className="flex items-center gap-2">
                  <input ref={logoInputRef} type="file" accept="image/png,image/jpeg,image/webp" onChange={handleLogoPick} className="hidden" />
                  <button
                    type="button"
                    onClick={() => logoInputRef.current?.click()}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-600 text-slate-200 text-[11px] font-medium"
                  >
                    <Upload className="w-3.5 h-3.5 text-sky-400" /> {companyLogo ? 'Replace Logo' : 'Upload Logo'}
                  </button>
                  {companyLogo && (
                    <button
                      type="button"
                      onClick={() => setCompanyLogo('')}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-900 hover:bg-red-950/70 border border-slate-700 hover:border-red-700/70 text-slate-400 hover:text-red-200 text-[11px]"
                    >
                      <Trash2 className="w-3.5 h-3.5" /> Remove
                    </button>
                  )}
                </div>
              </div>

              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">Company Name</label>
                <input
                  type="text"
                  maxLength={120}
                  value={companyName}
                  onChange={(e) => setCompanyName(e.target.value)}
                  placeholder="e.g. Apex PEB Structures Pvt. Ltd."
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
                />
              </div>

              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">Address</label>
                <input
                  type="text"
                  maxLength={220}
                  value={companyAddress}
                  onChange={(e) => setCompanyAddress(e.target.value)}
                  placeholder="e.g. Plot 12, MIDC Industrial Area, Pune"
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
                />
              </div>

              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">Contact (Phone / Email / Website)</label>
                <input
                  type="text"
                  maxLength={160}
                  value={companyContact}
                  onChange={(e) => setCompanyContact(e.target.value)}
                  placeholder="e.g. +91 98765 43210 | sales@company.com"
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
                />
              </div>

              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1">PDF Footer Note (GSTIN / Registration)</label>
                <input
                  type="text"
                  maxLength={180}
                  value={companyFooter}
                  onChange={(e) => setCompanyFooter(e.target.value)}
                  placeholder="e.g. GSTIN: 27ABCDE1234F1Z5 | ISO 9001:2015"
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
                />
              </div>

              <button
                type="submit"
                disabled={busy}
                className="w-full py-2 rounded-lg bg-sky-500 hover:bg-sky-400 disabled:opacity-60 text-slate-950 font-semibold text-xs"
              >
                {busy ? 'Saving...' : 'Save Branding'}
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
