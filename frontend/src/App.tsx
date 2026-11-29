import { useCallback, useEffect, useState } from "react";
import { Link, Route, Routes, useLocation } from "react-router-dom";
import { LANGS, type LangCode } from "./i18n/langs";
import { t } from "./i18n";
import { getHealth, type HealthResponse } from "./lib/api";
import ReportPage from "./pages/ReportPage";
import MapPage from "./pages/MapPage";
import ComplaintDetailPage from "./pages/ComplaintDetailPage";
import AdminPage from "./pages/AdminPage";
import VerifyPage from "./pages/VerifyPage";
import LoginPage from "./pages/LoginPage";
import { useAuth } from "./lib/auth";

const HERO_VIDEO_URL =
  "https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20260815_034306_165449ef-7d2e-4e81-850f-1939c5cb442d.mp4";

function BrandMark() {
  return (
    <svg
      className="h-6 w-6 text-teal-700"
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M12 2.75C12 2.75 6.25 9.6 6.25 14.1a5.75 5.75 0 0 0 11.5 0C17.75 9.6 12 2.75 12 2.75Z"
        fill="currentColor"
        fillOpacity="0.16"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinejoin="round"
      />
      <circle cx="12" cy="14.5" r="2" fill="currentColor" />
    </svg>
  );
}

function MicIcon() {
  return (
    <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="9" y="2.75" width="6" height="11.5" rx="3" />
      <path d="M5.5 10.5a6.5 6.5 0 0 0 13 0" />
      <path d="M12 17v4.25M8.75 21.25h6.5" />
    </svg>
  );
}

function MapPinIcon() {
  return (
    <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 21s6.5-5.6 6.5-11a6.5 6.5 0 1 0-13 0c0 5.4 6.5 11 6.5 11Z" />
      <circle cx="12" cy="10" r="2.25" />
    </svg>
  );
}

function TrackIcon() {
  return (
    <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M3.75 12h3.5l2.25-5.5 4.25 11 2.25-5.5h4.25" />
    </svg>
  );
}

function ArrowUpRightIcon() {
  return (
    <svg className="h-4 w-4 transition-transform duration-200 group-hover:translate-x-0.5 group-hover:-translate-y-0.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M7 17L17 7M9 7h8v8" />
    </svg>
  );
}

function LandingPage({ lang }: { lang: LangCode }) {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [videoReady, setVideoReady] = useState(false);
  const [wakingUp, setWakingUp] = useState(false);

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

  // While the health check is still running after a few seconds, the free
  // demo backend is most likely waking from sleep — say so instead of
  // leaving a bare "checking..." line on screen.
  useEffect(() => {
    if (!loading) {
      setWakingUp(false);
      return;
    }
    const id = setTimeout(() => setWakingUp(true), 8000);
    return () => clearTimeout(id);
  }, [loading]);

  const pillars = [
    { index: "01", Icon: MicIcon, title: t(lang, "featureVoice"), desc: t(lang, "featureVoiceDesc") },
    { index: "02", Icon: MapPinIcon, title: t(lang, "featureMap"), desc: t(lang, "featureMapDesc") },
    { index: "03", Icon: TrackIcon, title: t(lang, "featureTrack"), desc: t(lang, "featureTrackDesc") },
  ];

  return (
    <section className="space-y-8 pb-8">
      {/* Editorial Hero */}
      <div className="relative overflow-hidden rounded-3xl border border-slate-200/90 bg-gradient-to-br from-[#eaf2f6] via-[#f4f6f8] to-[#dcebed] p-6 shadow-sm sm:p-10 lg:p-14">
        <video
          src={HERO_VIDEO_URL}
          autoPlay
          loop
          muted
          playsInline
          onLoadedData={() => setVideoReady(true)}
          className={`pointer-events-none absolute inset-0 h-full w-full object-cover transition-opacity duration-700 ${
            videoReady ? "opacity-30" : "opacity-0"
          }`}
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-gradient-to-b from-[#f4f6f8]/75 via-[#f4f6f8]/55 to-[#f4f6f8]/90"
        />
        <div aria-hidden="true" className="grain-overlay pointer-events-none absolute inset-0" />

        <div className="relative z-10 space-y-8">
          <div className="flex flex-wrap items-center justify-between gap-3 animate-rise">
            <span className="inline-flex items-center gap-2 rounded-full border border-slate-300/80 bg-white/80 px-3.5 py-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-700 backdrop-blur-sm">
              <span className="h-1.5 w-1.5 rounded-full bg-teal-600" />
              {t(lang, "tagline")}
            </span>
            <span className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-500">
              EN / TA / HI
            </span>
          </div>

          <div className="max-w-3xl space-y-4 animate-rise-delay-1">
            <h1 className="font-display text-4xl font-semibold leading-[0.98] tracking-[-0.035em] text-[#0f172a] sm:text-5xl lg:text-6xl">
              {t(lang, "heroTitle")}
            </h1>
            <p className="max-w-xl text-base leading-relaxed text-slate-600 sm:text-lg">
              {t(lang, "heroSubtitle")}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3 animate-rise-delay-2">
            <Link
              to="/report"
              className="group inline-flex items-center gap-3 rounded-full bg-[#0f172a] px-6 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-slate-800 active:scale-[0.98]"
            >
              <span>{t(lang, "heroCta")}</span>
              <span className="flex h-6 w-6 items-center justify-center rounded-full bg-teal-500/20 text-teal-300">
                <ArrowUpRightIcon />
              </span>
            </Link>
            <Link
              to="/map"
              className="inline-flex items-center gap-2 rounded-full border border-slate-300 bg-white/85 px-5 py-3 text-sm font-semibold text-slate-800 backdrop-blur-sm transition hover:border-slate-400 hover:bg-white"
            >
              <span>{t(lang, "navMap")}</span>
            </Link>
          </div>

          <div className="grid grid-cols-3 gap-4 border-t border-slate-300/70 pt-6 text-left sm:max-w-xl">
            <div>
              <p className="font-display text-xl font-semibold tracking-tight text-[#0f172a] sm:text-2xl">
                3
              </p>
              <p className="mt-0.5 text-xs text-slate-600">Languages</p>
            </div>
            <div>
              <p className="font-display text-xl font-semibold tracking-tight text-[#0f172a] sm:text-2xl">
                100m
              </p>
              <p className="mt-0.5 text-xs text-slate-600">Auto-merge</p>
            </div>
            <div>
              <p className="font-display text-xl font-semibold tracking-tight text-[#0f172a] sm:text-2xl">
                {health ? health.complaints_count : "--"}
              </p>
              <p className="mt-0.5 text-xs text-slate-600">Active reports</p>
            </div>
          </div>
        </div>
      </div>

      {/* Editorial Workflow Band */}
      <div className="rounded-3xl bg-[#0f172a] p-6 text-slate-100 shadow-sm sm:p-10">
        <div className="mb-8 flex flex-wrap items-end justify-between gap-4 border-b border-white/15 pb-5">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.2em] text-teal-300">
              Workflow
            </p>
            <h2 className="font-display mt-2 text-2xl font-semibold tracking-tight text-white sm:text-3xl">
              Voice to resolution,{" "}
              <span className="font-serif-accent text-3xl font-normal italic text-slate-300 sm:text-4xl">
                verified by neighbors.
              </span>
            </h2>
          </div>
        </div>

        <div className="grid gap-5 md:grid-cols-3">
          {pillars.map(({ index, Icon, title, desc }) => (
            <div
              key={index}
              className="group rounded-2xl border border-white/12 bg-white/[0.04] p-6 transition hover:border-teal-400/40 hover:bg-white/[0.07]"
            >
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold tracking-[0.2em] text-slate-400">
                  {index}
                </span>
                <span className="flex h-9 w-9 items-center justify-center rounded-xl border border-white/15 bg-white/5 text-teal-300">
                  <Icon />
                </span>
              </div>
              <h3 className="mt-6 text-base font-semibold text-white">{title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-300">{desc}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Bordered System Health & Transparency Panel */}
      <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-display text-lg font-semibold text-[#0f172a]">
              {t(lang, "healthTitle")}
            </h2>
            <p className="mt-1 text-xs text-slate-500">
              Simulated (Demo Mode): reports are stored locally for demonstration and are not sent to government authorities.
            </p>
          </div>
          {health && (
            <span className="inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-800">
              <span className="h-2 w-2 rounded-full bg-emerald-600" />
              {health.status}
            </span>
          )}
        </div>

        {loading && (
          <p className="mt-4 text-sm text-slate-600">{t(lang, wakingUp ? "healthWakingUp" : "healthLoading")}</p>
        )}
        {error && (
          <div className="mt-4 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
            <p>{t(lang, "healthError", { message: error })}</p>
            <button
              type="button"
              onClick={() => void loadHealth()}
              className="mt-2.5 rounded-lg bg-red-700 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-red-800"
            >
              {t(lang, "healthRetry")}
            </button>
          </div>
        )}
        {health && (
          <dl className="mt-5 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
            <div className="rounded-xl border border-slate-200/80 bg-[#f4f6f8] p-3.5">
              <dt className="text-xs text-slate-500">{t(lang, "healthStatus")}</dt>
              <dd className="mt-1 font-semibold text-emerald-700">{health.status}</dd>
            </div>
            <div className="rounded-xl border border-slate-200/80 bg-[#f4f6f8] p-3.5">
              <dt className="text-xs text-slate-500">{t(lang, "healthDatabase")}</dt>
              <dd className="mt-1 font-semibold text-[#0f172a]">{health.database}</dd>
            </div>
            <div className="rounded-xl border border-slate-200/80 bg-[#f4f6f8] p-3.5">
              <dt className="text-xs text-slate-500">{t(lang, "healthDemoMode")}</dt>
              <dd className="mt-1 font-semibold text-[#0f172a]">
                {health.demo_mode ? t(lang, "yes") : t(lang, "no")}
              </dd>
            </div>
            <div className="rounded-xl border border-slate-200/80 bg-[#f4f6f8] p-3.5">
              <dt className="text-xs text-slate-500">{t(lang, "healthComplaintsCount")}</dt>
              <dd className="mt-1 font-semibold text-[#0f172a]">{health.complaints_count}</dd>
            </div>
          </dl>
        )}
      </div>
    </section>
  );
}

export default function App() {
  const [lang, setLang] = useState<LangCode>("en");
  const location = useLocation();
  const { user, logout } = useAuth();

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
    <div className="min-h-screen bg-[#f4f6f8] text-[#0f172a]">
      <header className="sticky top-0 z-40 border-b border-slate-200/80 bg-[#f4f6f8]/85 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex flex-wrap items-center gap-3 sm:gap-5">
            <Link to="/" className="inline-flex items-center gap-2 font-display text-lg font-bold tracking-tight text-[#0f172a]">
              <BrandMark />
              <span>{t(lang, "appName")}</span>
            </Link>
            <nav className="flex flex-wrap items-center gap-1 rounded-full border border-slate-200/90 bg-white/90 p-1 shadow-xs">
              {navItems.map((item) => {
                const active = location.pathname === item.to;
                return (
                  <Link
                    key={item.to}
                    to={item.to}
                    className={`rounded-full px-3 py-1 text-xs font-semibold transition sm:text-sm ${
                      active
                        ? "bg-[#0f172a] text-white shadow-xs"
                        : "text-slate-600 hover:bg-slate-100 hover:text-[#0f172a]"
                    }`}
                  >
                    {item.label}
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="flex flex-wrap items-center gap-2">
          {user ? (
            <div className="flex items-center gap-2 rounded-full border border-slate-200/90 bg-white/90 py-1 pl-3 pr-1">
              <span className="max-w-[9rem] truncate text-xs font-semibold text-slate-700">
                {t(lang, "authHello", { name: user.name })}
                {user.role === "admin" && <span className="ml-1.5 rounded-full bg-teal-100 px-1.5 py-0.5 text-[10px] text-teal-800">admin</span>}
              </span>
              <button type="button" onClick={logout} className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-200">
                {t(lang, "navLogout")}
              </button>
            </div>
          ) : (
            <Link to="/login" className="rounded-full bg-[#0f172a] px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-slate-800">
              {t(lang, "navLogin")}
            </Link>
          )}
          <div
            className="flex items-center gap-1 rounded-full border border-slate-200/90 bg-white/90 p-1"
            role="group"
            aria-label={t(lang, "languageLabel")}
          >
            {(Object.keys(LANGS) as LangCode[]).map((code) => (
              <button
                key={code}
                type="button"
                onClick={() => setLang(code)}
                className={`rounded-full px-2.5 py-1 text-xs font-semibold transition ${
                  lang === code
                    ? "bg-teal-700 text-white"
                    : "text-slate-600 hover:bg-slate-100 hover:text-[#0f172a]"
                }`}
              >
                {LANGS[code].label}
              </button>
            ))}
          </div>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-6">
        <Routes>
          <Route path="/" element={<LandingPage lang={lang} />} />
          <Route path="/report" element={<ReportPage lang={lang} onLangChange={setLang} />} />
          <Route path="/map" element={<MapPage lang={lang} />} />
          <Route path="/complaint/:id" element={<ComplaintDetailPage lang={lang} />} />
          <Route path="/verify" element={<VerifyPage lang={lang} />} />
          <Route path="/login" element={<LoginPage lang={lang} />} />
          <Route path="/admin" element={<AdminPage lang={lang} />} />
          <Route
            path="*"
            element={
              <div className="py-12 text-center space-y-3">
                <p className="text-lg font-semibold text-slate-800">Page not found</p>
                <Link to="/" className="inline-block text-sm text-teal-700 hover:underline">
                  {t(lang, "navHome")}
                </Link>
              </div>
            }
          />
        </Routes>
      </main>
    </div>
  );
}
