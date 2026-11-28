import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { t } from "../i18n";
import type { LangCode } from "../i18n/langs";
import { getComplaint, type ComplaintDetail } from "../lib/api";

const STATUS_COLORS: Record<string, string> = {
  submitted: "bg-amber-100 text-amber-800",
  verified: "bg-blue-100 text-blue-800",
  forwarded_simulated: "bg-purple-100 text-purple-800",
  acknowledged: "bg-cyan-100 text-cyan-800",
  resolved: "bg-green-100 text-green-800",
};

interface Props { lang: LangCode; }

export default function ComplaintDetailPage({ lang }: Props) {
  const { id } = useParams<{ id: string }>();
  const [complaint, setComplaint] = useState<ComplaintDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    if (!/^\d+$/.test(id)) {
      setError("Invalid complaint ID");
      return;
    }
    getComplaint(Number(id))
      .then(setComplaint)
      .catch((err) => setError(err instanceof Error ? err.message : String(err)));
  }, [id]);

  if (error) return <p className="text-red-700 text-sm">{error}</p>;
  if (!complaint) return <p className="text-sm text-slate-500">{t(lang, "mapLoading")}</p>;

  const c = complaint;
  const badge = STATUS_COLORS[c.status] ?? "bg-slate-100 text-slate-800";

  const fields: [string, string][] = [
    ["detailCategory", t(lang, `category_${c.category}`)],
    ["detailUrgency", t(lang, `urgency_${c.urgency}`)],
    ["detailStatus", t(lang, `status_${c.status}`)],
    ["detailLandmark", c.landmark || c.landmark_en || "—"],
    ["detailConfidence", `${Math.round(c.confidence * 100)}%`],
    ["detailCreatedAt", new Date(c.created_at).toLocaleString()],
    ["detailReports", String(c.report_count)],
    ["detailVerifications", String(c.verification_count)],
    ["detailPriority", String(c.priority_score)],
  ];

  return (
    <section className="space-y-5">
      <div className="flex items-center gap-3">
        <Link to="/map" className="text-sm text-teal-700 hover:underline">← {t(lang, "detailBack")}</Link>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-4">
        <h1 className="text-2xl font-bold text-slate-900">{t(lang, "detailTitle", { id: c.id })}</h1>

        <div className="rounded-lg bg-slate-50 p-4">
          <p className="text-sm font-medium text-slate-500">{t(lang, "detailDescription")}</p>
          <p className="mt-1 text-slate-900">{c.description}</p>
        </div>

        <dl className="grid gap-3 text-sm sm:grid-cols-3">
          {fields.map(([key, val]) => (
            <div key={key} className="rounded-lg bg-slate-50 p-3">
              <dt className="text-slate-500">{t(lang, key)}</dt>
              <dd className="mt-1 font-semibold text-slate-900">{val}</dd>
            </div>
          ))}
        </dl>
      </div>

      {c.history && c.history.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-slate-900 mb-4">{t(lang, "detailTimeline")}</h2>
          <ol className="relative border-l-2 border-slate-200 ml-3 space-y-4">
            {c.history.map((h, i) => {
              const hBadge = STATUS_COLORS[h.status] ?? "bg-slate-100 text-slate-800";
              return (
                <li key={i} className="ml-4">
                  <div className="absolute -left-[7px] mt-1.5 h-3 w-3 rounded-full border-2 border-white bg-slate-400" />
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${hBadge}`}>
                      {t(lang, `status_${h.status}`)}
                    </span>
                    <span className="text-xs text-slate-500">{new Date(h.changed_at).toLocaleString()}</span>
                    {h.changed_by && (
                      <span className="text-xs text-slate-400">{t(lang, "detailChangedBy", { who: h.changed_by })}</span>
                    )}
                  </div>
                  {h.note && <p className="mt-1 text-sm text-slate-600">{h.note}</p>}
                </li>
              );
            })}
          </ol>
        </div>
      )}
    </section>
  );
}
