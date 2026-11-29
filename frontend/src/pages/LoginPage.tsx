import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { t } from "../i18n";
import type { LangCode } from "../i18n/langs";
import { useAuth } from "../lib/auth";

interface Props { lang: LangCode; }

export default function LoginPage({ lang }: Props) {
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    if (!email.trim() || !password || (mode === "register" && !name.trim())) {
      setError(t(lang, "authFillAll"));
      return;
    }
    setBusy(true);
    try {
      if (mode === "login") await login(email.trim(), password);
      else await register(name.trim(), email.trim(), password);
      navigate("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  function fillDemo(kind: "admin" | "citizen") {
    setMode("login");
    setEmail(`${kind}@dropfix.demo`);
    setPassword(kind === "admin" ? "admin123" : "citizen123");
    setError(null);
  }

  const input = "w-full rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm text-slate-900 outline-none transition focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20";

  return (
    <section className="mx-auto max-w-md py-8">
      <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-[#0f172a]">
          {t(lang, mode === "login" ? "authLoginTitle" : "authRegisterTitle")}
        </h1>
        <p className="mt-1 text-sm text-slate-600">{t(lang, "authSubtitle")}</p>

        <div className="mt-5 flex gap-1 rounded-full border border-slate-200 bg-slate-50 p-1" role="tablist">
          {(["login", "register"] as const).map((m) => (
            <button
              key={m}
              type="button"
              role="tab"
              aria-selected={mode === m}
              onClick={() => { setMode(m); setError(null); }}
              className={`flex-1 rounded-full px-3 py-1.5 text-sm font-semibold transition ${
                mode === m ? "bg-[#0f172a] text-white" : "text-slate-600 hover:bg-white"
              }`}
            >
              {t(lang, m === "login" ? "authTabLogin" : "authTabRegister")}
            </button>
          ))}
        </div>

        <form onSubmit={(e) => void onSubmit(e)} className="mt-5 space-y-4" noValidate>
          {mode === "register" && (
            <label className="block text-sm font-medium text-slate-700">
              {t(lang, "authName")}
              <input className={`${input} mt-1`} value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" />
            </label>
          )}
          <label className="block text-sm font-medium text-slate-700">
            {t(lang, "authEmail")}
            <input type="email" className={`${input} mt-1`} value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" />
          </label>
          <label className="block text-sm font-medium text-slate-700">
            {t(lang, "authPassword")}
            <input
              type="password"
              className={`${input} mt-1`}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete={mode === "login" ? "current-password" : "new-password"}
            />
          </label>

          {error && (
            <p role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-800">{error}</p>
          )}

          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-full bg-[#0f172a] px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {busy ? t(lang, "authWait") : t(lang, mode === "login" ? "authLoginBtn" : "authRegisterBtn")}
          </button>
        </form>

        <div className="mt-6 border-t border-slate-200 pt-4">
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">{t(lang, "authDemoTitle")}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <button type="button" onClick={() => fillDemo("citizen")} className="rounded-full border border-slate-300 px-3 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100">
              {t(lang, "authDemoCitizen")}
            </button>
            <button type="button" onClick={() => fillDemo("admin")} className="rounded-full border border-slate-300 px-3 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100">
              {t(lang, "authDemoAdmin")}
            </button>
          </div>
        </div>

        <Link to="/" className="mt-5 inline-block text-sm text-teal-700 hover:underline">{t(lang, "navHome")}</Link>
      </div>
    </section>
  );
}
