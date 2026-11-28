import { useState } from "react";
import { Link, Route, Routes } from "react-router-dom";
import { LANGS, type LangCode } from "./i18n/langs";
import { t } from "./i18n";
import ReportPage from "./pages/ReportPage";
import MapPage from "./pages/MapPage";
import ComplaintDetailPage from "./pages/ComplaintDetailPage";
import AdminPage from "./pages/AdminPage";
import VerifyPage from "./pages/VerifyPage";

function LandingPage({ lang }: { lang: LangCode }) {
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
    </section>
  );
}

export default function App() {
  const [lang, setLang] = useState<LangCode>("en");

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
        </Routes>
      </main>
    </div>
  );
}
