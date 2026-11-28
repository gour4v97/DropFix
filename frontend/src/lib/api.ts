import type { LangCode } from "../i18n/langs";

const API_BASE = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");

export interface HealthResponse {
  status: string;
  database: string;
  demo_mode: boolean;
  complaints_count: number;
}

export type Category = "leaking_pipe" | "overflowing_tank" | "broken_tap" | "other_water";
export type Urgency = "low" | "medium" | "high";

export interface NlpExtraction {
  category: Category;
  description: string;
  landmark: string;
  landmark_en: string;
  urgency: Urgency;
  language: LangCode;
  confidence: number;
  missing: string[];
  simulated: boolean;
}

export async function getHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE}/health`);
  if (!res.ok) {
    throw new Error(`HTTP ${res.status}`);
  }
  return res.json() as Promise<HealthResponse>;
}

export async function extractNlp(text: string, lang: LangCode): Promise<NlpExtraction> {
  const res = await fetch(`${API_BASE}/nlp/extract`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, lang }),
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = (await res.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail)) {
        detail = body.detail.map((d: { msg?: string }) => d.msg ?? "").filter(Boolean).join("; ") || detail;
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(detail);
  }
  return res.json() as Promise<NlpExtraction>;
}

/* ── Complaint types ── */

export interface Complaint {
  id: number; category: Category; description: string; language: string;
  lat: number; lng: number; landmark: string; landmark_en: string;
  urgency: Urgency; created_at: string; confidence: number;
  report_count: number; verification_count: number; priority_score: number;
  status: string;
}

export interface StatusHistoryEntry { status: string; changed_at: string; changed_by: string; note: string; }

export interface ComplaintDetail extends Complaint { history: StatusHistoryEntry[]; }

export interface CreateComplaintPayload {
  category: Category; description: string; language: string;
  lat: number; lng: number; landmark: string; landmark_en: string;
  urgency: Urgency; confidence: number; confirmed?: boolean;
}

export interface CreateComplaintResponse extends Complaint { merged: boolean; }

/* ── Complaint API ── */

async function jsonOrThrow<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = (await res.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail)) {
        detail = body.detail.map((d: { msg?: string }) => d.msg ?? "").filter(Boolean).join("; ") || detail;
      }
    } catch { /* ignore */ }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export async function getComplaints(params?: { category?: string; status?: string }): Promise<Complaint[]> {
  const q = new URLSearchParams();
  if (params?.category) q.set("category", params.category);
  if (params?.status) q.set("status", params.status);
  const qs = q.toString();
  return jsonOrThrow<Complaint[]>(await fetch(`${API_BASE}/complaints${qs ? `?${qs}` : ""}`));
}

export async function getComplaint(id: number): Promise<ComplaintDetail> {
  return jsonOrThrow<ComplaintDetail>(await fetch(`${API_BASE}/complaints/${id}`));
}

export async function createComplaint(payload: CreateComplaintPayload): Promise<CreateComplaintResponse> {
  return jsonOrThrow<CreateComplaintResponse>(await fetch(`${API_BASE}/complaints`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  }));
}

export async function updateComplaintStatus(
  id: number, status: string, changed_by?: string, note?: string,
): Promise<Complaint> {
  return jsonOrThrow<Complaint>(await fetch(`${API_BASE}/complaints/${id}/status`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status, changed_by: changed_by ?? "admin", note: note ?? "" }),
  }));
}

export async function verifyComplaint(
  id: number, user_id: string, vote: string,
): Promise<{ verification_count: number; status: string }> {
  return jsonOrThrow<{ verification_count: number; status: string }>(await fetch(`${API_BASE}/complaints/${id}/verify`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_id, vote }),
  }));
}
