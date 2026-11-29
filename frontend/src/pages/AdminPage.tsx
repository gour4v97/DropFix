import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { PieChart, Pie, Cell, BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";
import { t } from "../i18n";
import type { LangCode } from "../i18n/langs";
import { useAuth } from "../lib/auth";
import { ApiError, getComplaints, updateComplaintStatus, type Complaint } from "../lib/api";

const STATUSES = ["submitted", "verified", "forwarded_simulated", "acknowledged", "resolved"] as const;
const PIE_COLORS = ["#0ea5e9", "#f59e0b", "#ef4444", "#6b7280"];
const BAR_COLORS: Record<string, string> = {
  submitted: "#f59e0b", verified: "#3b82f6", forwarded_simulated: "#8b5cf6",
  acknowledged: "#06b6d4", resolved: "#22c55e",
};

interface Props { lang: LangCode; }

export default function AdminPage({ lang }: Props) {
  const { user } = useAuth();
  const [admin, setAdmin] = useState(user?.role === "admin");
  useEffect(() => { if (user?.role === "admin") setAdmin(true); }, [user]);
  const [complaints, setComplaints] = useState<Complaint[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [authNeeded, setAuthNeeded] = useState(false);
  const [filterCat, setFilterCat] = useState("");
  const [filterStatus, setFilterStatus] = useState("");
  const [sortAsc, setSortAsc] = useState(false);
  const [pendingStatus, setPendingStatus] = useState<Record<number, string>>({});

  useEffect(() => {
    setLoading(true);
    setError(null);
    getComplaints()
      .then(setComplaints)
      .catch((err) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setLoading(false));
  }, []);

  const counts = useMemo(() => {
    const m: Record<string, number> = { total: complaints.length };
    for (const s of STATUSES) m[s] = complaints.filter((c) => c.status === s).length;
    return m;
  }, [complaints]);

  const catData = useMemo(() => {
    const m: Record<string, number> = {};
    for (const c of complaints) m[c.category] = (m[c.category] ?? 0) + 1;
    return Object.entries(m).map(([name, value]) => ({ name: t(lang, `category_${name}`), value }));
  }, [complaints, lang]);

  const statusData = useMemo(() =>
    STATUSES.map((s) => ({ name: t(lang, `status_${s}`), value: counts[s] ?? 0, key: s })),
    [counts, lang],
  );

  const filtered = useMemo(() => {
    let list = complaints.filter(
      (c) => (!filterCat || c.category === filterCat) && (!filterStatus || c.status === filterStatus),
    );
    list = [...list].sort((a, b) => sortAsc ? a.priority_score - b.priority_score : b.priority_score - a.priority_score);
    return list;
  }, [complaints, filterCat, filterStatus, sortAsc]);

  async function handleStatusUpdate(id: number) {
    const newStatus = pendingStatus[id];
    if (!newStatus) return;
    setError(null);
    setAuthNeeded(false);
    try {
      const updated = await updateComplaintStatus(id, newStatus);
      setComplaints((prev) => prev.map((c) => (c.id === id ? { ...c, ...updated } : c)));
      setPendingStatus((p) => { const n = { ...p }; delete n[id]; return n; });
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        setAuthNeeded(true);
      } else {
        setError(err instanceof Error ? err.message : String(err));
      }
    }
  }

  const kpis: [string, number][] = [
    ["adminTotal", counts.total],
    ...STATUSES.map((s) => [t(lang, `status_${s}`), counts[s] ?? 0] as [string, number]),
  ];

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <h1 className="text-2xl font-bold text-slate-900">{t(lang, "adminTitle")}</h1>
          {admin && (
            <span className="rounded-full bg-teal-100 px-3 py-0.5 text-xs font-semibold text-teal-800">{t(lang, "adminBadge")}</span>
          )}
        </div>
        <select
          value={admin ? "admin_1" : "citizen_1"}
          onChange={(e) => setAdmin(e.target.value === "admin_1")}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700"
        >
          <option value="citizen_1">citizen_1</option>
          <option value="admin_1">admin_1</option>
        </select>
      </div>

      {authNeeded && (
        <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {t(lang, "authRequired")}{" "}
          <Link to="/login" className="font-semibold underline text-teal-800">{t(lang, "navLogin")}</Link>
        </p>
      )}
      {error && <p className="text-sm text-red-700">{error}</p>}
      {loading ? <p className="text-sm text-slate-500">{t(lang, "mapLoading")}</p> : (<>

      {/* KPI cards */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {kpis.map(([label, val]) => (
          <div key={label} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm text-center">
            <p className="text-xs text-slate-500">{label === "adminTotal" ? t(lang, "adminTotal") : label}</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">{val}</p>
          </div>
        ))}
      </div>

      {/* Charts */}
      <div className="grid gap-4 md:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-700 mb-2">{t(lang, "adminByCategory")}</h2>
          <ResponsiveContainer width="100%" height={250}>
            <PieChart>
              <Pie data={catData} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={90} label>
                {catData.map((_, i) => <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />)}
              </Pie>
              <Tooltip />
            </PieChart>
          </ResponsiveContainer>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-700 mb-2">{t(lang, "adminByStatus")}</h2>
          <ResponsiveContainer width="100%" height={250}>
            <BarChart data={statusData}>
              <XAxis dataKey="name" tick={{ fontSize: 11 }} />
              <YAxis allowDecimals={false} />
              <Tooltip />
              <Bar dataKey="value">
                {statusData.map((d) => <Cell key={d.key} fill={BAR_COLORS[d.key] ?? "#6b7280"} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap gap-3">
        <select value={filterCat} onChange={(e) => setFilterCat(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700">
          <option value="">{t(lang, "mapFilterCategory")}: {t(lang, "mapFilterAll")}</option>
          {(["leaking_pipe", "overflowing_tank", "broken_tap", "other_water"] as const).map((c) => (
            <option key={c} value={c}>{t(lang, `category_${c}`)}</option>
          ))}
        </select>
        <select value={filterStatus} onChange={(e) => setFilterStatus(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700">
          <option value="">{t(lang, "mapFilterStatus")}: {t(lang, "mapFilterAll")}</option>
          {STATUSES.map((s) => <option key={s} value={s}>{t(lang, `status_${s}`)}</option>)}
        </select>
        <button onClick={() => setSortAsc(!sortAsc)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-100">
          {t(lang, "adminPriority")} {sortAsc ? "↑" : "↓"}
        </button>
      </div>

      {/* Table */}
      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="w-full text-sm text-left">
          <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">ID</th>
              <th className="px-4 py-3">{t(lang, "detailCategory")}</th>
              <th className="px-4 py-3">{t(lang, "detailDescription")}</th>
              <th className="px-4 py-3">{t(lang, "detailStatus")}</th>
              <th className="px-4 py-3">{t(lang, "adminPriority")}</th>
              <th className="px-4 py-3">{t(lang, "adminActions")}</th>
            </tr>
          </thead>
          <tbody>
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-slate-500">{t(lang, "mapEmpty")}</td>
              </tr>
            ) : filtered.map((c) => (
              <tr key={c.id} className="border-b border-slate-100 hover:bg-slate-50">
                <td className="px-4 py-2 font-medium">DF-{c.id}</td>
                <td className="px-4 py-2">{t(lang, `category_${c.category}`)}</td>
                <td className="px-4 py-2 max-w-[200px] truncate">{c.description}</td>
                <td className="px-4 py-2">
                  <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
                    ({ submitted: "bg-amber-100 text-amber-800", verified: "bg-blue-100 text-blue-800",
                      forwarded_simulated: "bg-purple-100 text-purple-800", acknowledged: "bg-cyan-100 text-cyan-800",
                      resolved: "bg-green-100 text-green-800" })[c.status] ?? "bg-slate-100 text-slate-800"
                  }`}>{t(lang, `status_${c.status}`)}</span>
                </td>
                <td className="px-4 py-2 font-mono">{c.priority_score}</td>
                <td className="px-4 py-2">
                  <div className="flex items-center gap-1.5">
                    <select disabled={!admin} value={pendingStatus[c.id] ?? ""}
                      onChange={(e) => setPendingStatus((p) => ({ ...p, [c.id]: e.target.value }))}
                      className="rounded border border-slate-300 px-2 py-1 text-xs disabled:opacity-40">
                      <option value="">{t(lang, "adminSelectStatus")}</option>
                      {STATUSES.filter((s) => s !== c.status).map((s) => (
                        <option key={s} value={s}>{t(lang, `status_${s}`)}</option>
                      ))}
                    </select>
                    <button disabled={!admin || !pendingStatus[c.id]} onClick={() => void handleStatusUpdate(c.id)}
                      className="rounded bg-teal-700 px-2 py-1 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-40">
                      {t(lang, "adminUpdateStatus")}
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      </>)}
    </section>
  );
}
