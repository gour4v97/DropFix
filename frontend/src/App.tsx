import { useCallback, useEffect, useState } from "react";
import { Link, Route, Routes } from "react-router-dom";
import { LANGS, type LangCode } from "./i18n/langs";
import { t } from "./i18n";
import { getHealth, type HealthResponse } from "./lib/api";
import ReportPage from "./pages/ReportPage";
import MapPage from "./pages/MapPage";
import ComplaintDetailPage from "./pages/ComplaintDetailPage";
import AdminPage from "./pages/AdminPage";
import VerifyPage from "./pages/VerifyPage";

function LandingPage({ lang }: { lang: LangCode }) {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadHealth = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setHealth(await getHealth());
    } catch (err) {
      setHealth(null);
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadHealth();
  }, [loadHealth]);

  return (
    <section className="space-y-10">
      {/* Hero */}
      <div className="rounded-2xl bg-gradient-to-br from-blue-700 via-teal-600 to-teal-500 p-10 text-center text-white shadow-lg">
        <h1 className="text-3xl font-extrabold sm:text-4xl">{t(lang, "heroTitle")}</h1>
        <p className="mx-auto mt-3 max-w-xl text-lg opacity-90">{t(lang, "heroSubtitle")}</p>
        <Link to="/report" className="mt-6 inline-block rounded-lg bg-white px-6 py-3 text-sm font-bold text-teal-700 shadow hover:bg-slate-100">
          {t(lang, "heroCta")}
        </Link>
      </div>

      {/* Feature cards */}
      <div className="grid gap-5 sm:grid-cols-3">
        {([
          { icon: "🎙️", title: t(lang, "featureVoice"), desc: t(lang, "featureVoiceDesc") },
          { icon: "🗺️", title: t(lang, "featureMap"), desc: t(lang, "featureMapDesc") },
          { icon: "📋", title: t(lang, "featureTrack"), desc: t(lang, "featureTrackDesc") },
        ]).map((f) => (
          <div key={f.title} className="rounded-xl border border-slate-200 bg-white p-6 text-center shadow-sm">
            <div className="text-3xl">{f.icon}</div>
            <h3 className="mt-3 font-bold text-slate-900">{f.title}</h3>
            <p className="mt-1 text-sm text-slate-600">{f.desc}</p>
          </div>
        ))}
      </div>

      {/* Backend health status */}
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold text-slate-900">{t(lang, "healthTitle")}</h2>
        {loading && (
          <p className="mt-3 text-sm text-slate-600">{t(lang, "healthLoading")}</p>
        )}
        {error && (
          <div className="mt-3 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
            <p>{t(lang, "healthError", { message: error })}</p>
            <button
              type="button"
              onClick={() => void loadHealth()}
              className="mt-2 rounded bg-red-700 px-3 py-1 text-xs font-semibold text-white hover:bg-red-800"
            >
              {t(lang, "healthRetry")}
            </button>
          </div>
        )}
        {health && (
          <dl className="mt-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
            <div className="rounded-lg bg-slate-50 p-3">
              <dt className="text-slate-500">{t(lang, "healthStatus")}</dt>
              <dd className="mt-1 font-semibold text-emerald-700">{health.status}</dd>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <dt className="text-slate-500">{t(lang, "healthDatabase")}</dt>
              <dd className="mt-1 font-semibold text-slate-900">{health.database}</dd>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <dt className="text-slate-500">{t(lang, "healthDemoMode")}</dt>
              <dd className="mt-1 font-semibold text-slate-900">
                {health.demo_mode ? t(lang, "yes") : t(lang, "no")}
              </dd>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <dt className="text-slate-500">{t(lang, "healthComplaintsCount")}</dt>
              <dd className="mt-1 font-semibold text-slate-900">{health.complaints_count}</dd>
            </div>
          </dl>
        )}
      </div>
    </section>
  );
}

export default function App() {
  const [lang, setLang] = useState<LangCode>("en");

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const navItems = [
    { to: "/", label: t(lang, "navHome") },
    { to: "/report", label: t(lang, "navReport") },
    { to: "/map", label: t(lang, "navMap") },
    { to: "/verify", label: t(lang, "navVerify") },
    { to: "/admin", label: t(lang, "navAdmin") },
  ];

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-6">
            <Link to="/" className="text-xl font-bold text-slate-900">{t(lang, "appName")}</Link>
            <nav className="flex flex-wrap gap-3 text-sm font-medium">
              {navItems.map((item) => (
                <Link key={item.to} to={item.to} className="rounded px-2 py-1 text-slate-700 hover:bg-slate-100 hover:text-slate-900">
                  {item.label}
                </Link>
              ))}
            </nav>
          </div>
          <div className="flex items-center gap-1.5" role="group" aria-label={t(lang, "languageLabel")}>
            {(Object.keys(LANGS) as LangCode[]).map((code) => (
              <button key={code} type="button" onClick={() => setLang(code)}
                className={`rounded-md px-2.5 py-1 text-xs font-semibold transition ${lang === code ? "bg-teal-700 text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200"}`}>
                {LANGS[code].label}
              </button>
            ))}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-4 py-6">
        <Routes>
          <Route path="/" element={<LandingPage lang={lang} />} />
          <Route path="/report" element={<ReportPage lang={lang} onLangChange={setLang} />} />
          <Route path="/map" element={<MapPage lang={lang} />} />
          <Route path="/complaint/:id" element={<ComplaintDetailPage lang={lang} />} />
          <Route path="/verify" element={<VerifyPage lang={lang} />} />
          <Route path="/admin" element={<AdminPage lang={lang} />} />
          <Route path="*" element={
            <div className="py-12 text-center space-y-3">
              <p className="text-lg font-semibold text-slate-800">Page not found</p>
              <Link to="/" className="inline-block text-sm text-teal-700 hover:underline">{t(lang, "navHome")}</Link>
            </div>
          } />
        </Routes>
      </main>
    </div>
  );
}
