import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { t } from "../i18n";
import type { LangCode } from "../i18n/langs";
import { ApiError, getComplaints, verifyComplaint, type Complaint } from "../lib/api";

interface Props { lang: LangCode; }

function getUserId(): string {
  let uid = localStorage.getItem("dropfix_user_id");
  if (!uid) { uid = "citizen_demo_1"; localStorage.setItem("dropfix_user_id", uid); }
  return uid;
}

const DEMO_VOTERS = ["citizen_demo_1", "citizen_1", "citizen_2", "citizen_3", "citizen_4"] as const;

export default function VerifyPage({ lang }: Props) {
  const [complaints, setComplaints] = useState<Complaint[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [userId, setUserId] = useState(getUserId);
  const [feedback, setFeedback] = useState<Record<number, { ok: boolean; msg: string; auth?: boolean }>>({});
  const [busy, setBusy] = useState<Record<number, boolean>>({});

  useEffect(() => {
    setLoading(true);
    setError(null);
    getComplaints({ status: "submitted" })
      .then(setComplaints)
      .catch((err) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setLoading(false));
  }, []);

  async function handleVote(id: number, vote: string) {
    setBusy((p) => ({ ...p, [id]: true }));
    try {
      const res = await verifyComplaint(id, userId, vote);
      setFeedback((p) => ({ ...p, [id]: { ok: true, msg: t(lang, "verifySuccess", { count: res.verification_count }) } }));
      // Update local list if status changed
      if (res.status !== "submitted") {
        setComplaints((prev) => prev.filter((c) => c.id !== id));
      } else {
        setComplaints((prev) => prev.map((c) => c.id === id ? { ...c, verification_count: res.verification_count } : c));
      }
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        setFeedback((p) => ({ ...p, [id]: { ok: false, msg: t(lang, "authRequired"), auth: true } }));
      } else {
        const msg = err instanceof Error ? err.message : String(err);
        const is409 = (err instanceof ApiError && err.status === 409) || msg.toLowerCase().includes("already");
        setFeedback((p) => ({ ...p, [id]: { ok: false, msg: is409 ? t(lang, "verifyAlreadyDone") : t(lang, "verifyError", { message: msg }) } }));
      }
    } finally {
      setBusy((p) => ({ ...p, [id]: false }));
    }
  }

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">{t(lang, "verifyTitle")}</h1>
          <p className="mt-1 text-sm text-slate-600">{t(lang, "verifySubtitle")}</p>
        </div>
        <select
          value={userId}
          onChange={(e) => { setUserId(e.target.value); localStorage.setItem("dropfix_user_id", e.target.value); }}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700"
        >
          {(DEMO_VOTERS.includes(userId as (typeof DEMO_VOTERS)[number]) ? [...DEMO_VOTERS] : [userId, ...DEMO_VOTERS]).map((u) => <option key={u} value={u}>{u}</option>)}
        </select>
      </div>

      {loading && <p className="text-sm text-slate-500">{t(lang, "mapLoading")}</p>}
      {error && <p className="text-sm text-red-700">{error}</p>}
      {!loading && !error && complaints.length === 0 && (
        <p className="text-sm text-slate-500">{t(lang, "verifyEmpty")}</p>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        {complaints.map((c) => (
          <div key={c.id} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
            <div className="flex items-start justify-between gap-2">
              <h3 className="font-semibold text-slate-900">{t(lang, `category_${c.category}`)}</h3>
              <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-800">
                {t(lang, "verifyVerifications", { count: c.verification_count })}
              </span>
            </div>
            <p className="text-sm text-slate-700">{c.description}</p>
            {(c.landmark || c.landmark_en) && (
              <p className="inline-flex items-center gap-1.5 text-xs text-slate-500">
                <svg className="h-3.5 w-3.5 shrink-0 text-teal-700" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M12 21s6.5-5.6 6.5-11a6.5 6.5 0 1 0-13 0c0 5.4 6.5 11 6.5 11Z" />
                  <circle cx="12" cy="10" r="2.25" />
                </svg>
                <span>{c.landmark || c.landmark_en}</span>
              </p>
            )}

            {feedback[c.id] && (
              <p className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
                feedback[c.id].ok ? "bg-green-50 text-green-800 border border-green-200" : "bg-red-50 text-red-800 border border-red-200"
              }`}>
                {feedback[c.id].msg}
                {feedback[c.id].auth && (
                  <> <Link to="/login" className="underline font-semibold text-teal-800">{t(lang, "navLogin")}</Link></>
                )}
              </p>
            )}

            <div className="flex gap-2">
              <button disabled={busy[c.id]} onClick={() => void handleVote(c.id, "confirm")}
                className="rounded-lg bg-teal-700 px-4 py-1.5 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-50">
                {t(lang, "verifyConfirm")}
              </button>
              <button disabled={busy[c.id]} onClick={() => void handleVote(c.id, "incorrect")}
                className="rounded-lg border border-slate-300 bg-white px-4 py-1.5 text-sm font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-50">
                {t(lang, "verifyIncorrect")}
              </button>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
