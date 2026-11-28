import { useCallback, useEffect, useState } from "react";
import { Link, Route, Routes, useParams } from "react-router-dom";
import { LANGS, type LangCode } from "./i18n/langs";
import { t } from "./i18n";
import { getHealth, type HealthResponse } from "./lib/api";
import ReportPage from "./pages/ReportPage";

function Placeholder({ lang, page }: { lang: LangCode; page: string }) {
  const { id } = useParams();
  const label = id ? `${page} #${id}` : page;
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <h2 className="text-lg font-semibold text-slate-900">
        {t(lang, "placeholderTitle", { page: label })}
      </h2>
      <p className="mt-2 text-sm text-slate-600">
        {t(lang, "placeholderBody", { page: label })}
      </p>
    </section>
  );
}

export default function App() {
  const [lang, setLang] = useState<LangCode>("en");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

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
            <Link to="/" className="text-xl font-bold text-slate-900">
              {t(lang, "appName")}
            </Link>
            <nav className="flex flex-wrap gap-3 text-sm font-medium">
              {navItems.map((item) => (
                <Link
                  key={item.to}
                  to={item.to}
                  className="rounded px-2 py-1 text-slate-700 hover:bg-slate-100 hover:text-slate-900"
                >
                  {item.label}
                </Link>
              ))}
            </nav>
          </div>
          <div className="flex items-center gap-1.5" role="group" aria-label={t(lang, "languageLabel")}>
            {(Object.keys(LANGS) as LangCode[]).map((code) => (
              <button
                key={code}
                type="button"
                onClick={() => setLang(code)}
                className={`rounded-md px-2.5 py-1 text-xs font-semibold transition ${
                  lang === code
                    ? "bg-teal-700 text-white"
                    : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                }`}
              >
                {LANGS[code].label}
              </button>
            ))}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-4 py-6">
        <Routes>
          <Route
            path="/"
            element={
              <section className="space-y-4">
                <div>
                  <h1 className="text-2xl font-bold text-slate-900">{t(lang, "appName")}</h1>
                  <p className="text-sm text-slate-600">{t(lang, "tagline")}</p>
                </div>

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
            }
          />
          <Route path="/report" element={<ReportPage lang={lang} onLangChange={setLang} />} />
          <Route path="/map" element={<Placeholder lang={lang} page={t(lang, "navMap")} />} />
          <Route path="/complaint/:id" element={<Placeholder lang={lang} page="Complaint" />} />
          <Route path="/verify" element={<Placeholder lang={lang} page={t(lang, "navVerify")} />} />
          <Route path="/admin" element={<Placeholder lang={lang} page={t(lang, "navAdmin")} />} />
        </Routes>
      </main>
    </div>
  );
}
