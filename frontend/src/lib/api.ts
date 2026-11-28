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
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(detail);
  }
  return res.json() as Promise<NlpExtraction>;
}
