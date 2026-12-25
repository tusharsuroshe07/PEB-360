import type {
  AdminUserSummary,
  AnalysisResult,
  AuthUser,
  CodeMetadata,
  ColdFormedInput,
  ColdFormedResult,
  JoistInput,
  JoistResult,
  ModalAnalysisResult,
  OptimizationResult,
  PlateNestingResult,
  ProjectModel,
  ReviewLogItem,
  SavedProjectDetail,
  SavedProjectSummary,
  ValidationReport,
  WorkMode,
} from './types';

const BASE = '/api/v1';

let unauthorizedHandler: (() => void) | null = null;
export function setUnauthorizedHandler(fn: (() => void) | null): void {
  unauthorizedHandler = fn;
}

async function checkRes<T>(res: Response, suppressUnauthorized = false): Promise<T> {
  if (!res.ok) {
    if (res.status === 401 && !suppressUnauthorized && unauthorizedHandler) {
      unauthorizedHandler();
    }
    let msg = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) msg = String(body.detail);
    } catch {
      const text = await res.text();
      if (text) msg = text;
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export interface AuthResponse {
  user: AuthUser;
  expires_at?: string;
}

export async function fetchCurrentUserApi(): Promise<AuthUser | null> {
  const res = await fetch(`${BASE}/auth/me`, { credentials: 'same-origin' });
  if (res.status === 401) return null;
  const data = await checkRes<AuthResponse>(res, true);
  return data.user;
}

export async function loginApi(email: string, password: string): Promise<AuthUser> {
  const res = await fetch(`${BASE}/auth/login`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  });
  const data = await checkRes<AuthResponse>(res, true);
  return data.user;
}

export async function registerApi(email: string, password: string, full_name: string): Promise<AuthUser> {
  const res = await fetch(`${BASE}/auth/register`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password, full_name }),
  });
  const data = await checkRes<AuthResponse>(res, true);
  return data.user;
}

export async function logoutApi(): Promise<void> {
  const res = await fetch(`${BASE}/auth/logout`, {
    method: 'POST',
    credentials: 'same-origin',
  });
  await checkRes(res, true);
}

export async function updateProfileApi(full_name: string): Promise<AuthUser> {
  const res = await fetch(`${BASE}/auth/profile`, {
    method: 'PATCH',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ full_name }),
  });
  const data = await checkRes<AuthResponse>(res);
  return data.user;
}

export interface BrandingPayload {
  company_name: string;
  company_address: string;
  company_contact: string;
  company_footer: string;
  company_logo_data_url: string;
}

export async function updateBrandingApi(payload: BrandingPayload): Promise<AuthUser> {
  const res = await fetch(`${BASE}/auth/branding`, {
    method: 'PATCH',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await checkRes<AuthResponse>(res);
  return data.user;
}

export async function changePasswordApi(current_password: string, new_password: string): Promise<string> {
  const res = await fetch(`${BASE}/auth/change-password`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ current_password, new_password }),
  });
  const data = await checkRes<{ changed: boolean; message: string }>(res, true);
  return data.message;
}

export async function listProjectsApi(): Promise<SavedProjectSummary[]> {
  const res = await fetch(`${BASE}/projects`, { credentials: 'same-origin' });
  return checkRes<SavedProjectSummary[]>(res);
}

export async function listAdminProjectsApi(ownerFilter?: string): Promise<SavedProjectSummary[]> {
  const qs = ownerFilter && ownerFilter !== 'all' ? `?owner_id=${encodeURIComponent(ownerFilter)}` : '';
  const res = await fetch(`${BASE}/admin/projects${qs}`, { credentials: 'same-origin' });
  return checkRes<SavedProjectSummary[]>(res);
}

export async function listAdminUsersApi(): Promise<AdminUserSummary[]> {
  const res = await fetch(`${BASE}/admin/users`, { credentials: 'same-origin' });
  return checkRes<AdminUserSummary[]>(res);
}

export async function updateUserRoleApi(userId: number, role: 'admin' | 'engineer'): Promise<AuthUser> {
  const res = await fetch(`${BASE}/admin/users/${userId}/role`, {
    method: 'PATCH',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ role }),
  });
  const data = await checkRes<AuthResponse>(res);
  return data.user;
}

export async function saveProjectApi(
  name: string,
  mode: WorkMode,
  model: ProjectModel,
  project_id?: number | null
): Promise<SavedProjectSummary> {
  const res = await fetch(`${BASE}/projects`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, mode, model, project_id: project_id ?? null }),
  });
  return checkRes<SavedProjectSummary>(res);
}

export async function getProjectApi(id: number): Promise<SavedProjectDetail> {
  const res = await fetch(`${BASE}/projects/${id}`, { credentials: 'same-origin' });
  return checkRes<SavedProjectDetail>(res);
}

export interface ProjectDetailsPayload {
  name: string;
  client: string;
  location: string;
  engineer: string;
}

export async function updateProjectDetailsApi(
  id: number,
  payload: ProjectDetailsPayload
): Promise<SavedProjectSummary & { model: ProjectModel }> {
  const res = await fetch(`${BASE}/projects/${id}`, {
    method: 'PATCH',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return checkRes<SavedProjectSummary & { model: ProjectModel }>(res);
}

export async function deleteProjectApi(id: number): Promise<void> {
  const res = await fetch(`${BASE}/projects/${id}`, { method: 'DELETE', credentials: 'same-origin' });
  await checkRes(res);
}

export async function submitReviewApi(
  projectId: number,
  action: 'APPROVED' | 'REVISE',
  note: string
): Promise<ReviewLogItem> {
  const res = await fetch(`${BASE}/projects/${projectId}/review`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action, note }),
  });
  return checkRes<ReviewLogItem>(res);
}

export async function fetchCodes(): Promise<CodeMetadata[]> {
  const res = await fetch(`${BASE}/codes`);
  return checkRes<CodeMetadata[]>(res);
}

export async function checkColdFormedApi(inp: ColdFormedInput): Promise<ColdFormedResult> {
  const res = await fetch(`${BASE}/design/cold-formed`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(inp),
  });
  return checkRes<ColdFormedResult>(res);
}

export async function checkJoistApi(inp: JoistInput): Promise<JoistResult> {
  const res = await fetch(`${BASE}/design/joist`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(inp),
  });
  return checkRes<JoistResult>(res);
}

export async function fetchPresets(): Promise<Record<string, ProjectModel>> {
  const res = await fetch(`${BASE}/presets`);
  return checkRes<Record<string, ProjectModel>>(res);
}

export async function analyzeModelApi(model: ProjectModel): Promise<AnalysisResult> {
  const res = await fetch(`${BASE}/models/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(model),
  });
  return checkRes<AnalysisResult>(res);
}

export async function optimizeModelApi(model: ProjectModel): Promise<OptimizationResult> {
  const res = await fetch(`${BASE}/models/optimize?max_iterations=30`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(model),
  });
  return checkRes<OptimizationResult>(res);
}

export async function fetchValidationReportApi(model: ProjectModel): Promise<ValidationReport> {
  const res = await fetch(`${BASE}/validation/report`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(model),
  });
  return checkRes<ValidationReport>(res);
}

export async function fetchModalAnalysisApi(
  model: ProjectModel,
  maxModes = 6
): Promise<ModalAnalysisResult> {
  const res = await fetch(`${BASE}/analysis/modal?max_modes=${maxModes}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(model),
  });
  return checkRes<ModalAnalysisResult>(res);
}

export async function fetchPlateNestingApi(
  model: ProjectModel,
  stock_width_mm = 2500,
  stock_length_mm = 12000,
  kerf_mm = 6
): Promise<PlateNestingResult> {
  const res = await fetch(`${BASE}/exports/nesting`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ model, stock_width_mm, stock_length_mm, kerf_mm }),
  });
  return checkRes<PlateNestingResult>(res);
}

export async function downloadNestingCsvApi(
  model: ProjectModel,
  stock_width_mm = 2500,
  stock_length_mm = 12000,
  kerf_mm = 6
): Promise<void> {
  const res = await fetch(`${BASE}/exports/nesting-csv`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ model, stock_width_mm, stock_length_mm, kerf_mm }),
  });
  if (!res.ok) throw new Error(await res.text());
  const blob = await res.blob();
  const disp = res.headers.get('Content-Disposition') || '';
  const match = disp.match(/filename="([^"]+)"/);
  const filename = match ? match[1] : 'cut_list.csv';
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function downloadQuotePdfApi(
  model: ProjectModel,
  snapshot_data_url: string | null,
  stock_width_mm = 2500,
  stock_length_mm = 12000
): Promise<void> {
  const res = await fetch(`${BASE}/exports/quote-pdf`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ model, snapshot_data_url, stock_width_mm, stock_length_mm }),
  });
  if (!res.ok) {
    throw new Error(await res.text());
  }
  const blob = await res.blob();
  const disp = res.headers.get('Content-Disposition') || '';
  const match = disp.match(/filename="([^"]+)"/);
  const filename = match ? match[1] : 'quotation.pdf';

  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export interface StaadImportResponse {
  model: ProjectModel;
  summary: {
    job_name: string;
    unit_system: string;
    joints_parsed: number;
    members_parsed: number;
    frames_detected: number;
    supports_detected: number;
    tapered_cards_parsed: number;
    detected_code: string;
    base_condition: string;
    span_m: number;
    length_m: number;
    warnings: string[];
  };
}

export async function importStaadApi(content: string): Promise<StaadImportResponse> {
  const res = await fetch(`${BASE}/imports/staad`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ content }),
  });
  return checkRes<StaadImportResponse>(res);
}

export async function downloadExport(
  endpoint: 'bom?fmt=xlsx' | 'bom?fmt=csv' | 'dxf' | 'report' | 'staad' | 'ifc' | 'anchor-plan-dxf' | 'framing-plan-dxf' | 'shop-tickets-dxf' | 'nc1',
  model: ProjectModel,
  fallbackFilename: string
): Promise<void> {
  const res = await fetch(`${BASE}/exports/${endpoint}`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(model),
  });
  if (!res.ok) {
    throw new Error(await res.text());
  }
  const blob = await res.blob();
  const disp = res.headers.get('Content-Disposition') || '';
  const match = disp.match(/filename="([^"]+)"/);
  const filename = match ? match[1] : fallbackFilename;

  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
