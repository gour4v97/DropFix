import { useEffect, useState, type FormEvent } from "react";
import { useSpeech } from "../hooks/useSpeech";
import { useTTS } from "../hooks/useTTS";
import { t } from "../i18n";
import { LANGS, type LangCode } from "../i18n/langs";
import { extractNlp, type NlpExtraction } from "../lib/api";

interface ReportPageProps {
  lang: LangCode;
  onLangChange: (lang: LangCode) => void;
}

export default function ReportPage({ lang, onLangChange }: ReportPageProps) {
  const speech = useSpeech(lang);
  const tts = useTTS(lang);

  const [text, setText] = useState("");
  const [extracting, setExtracting] = useState(false);
  const [extractError, setExtractError] = useState<string | null>(null);
  const [extraction, setExtraction] = useState<NlpExtraction | null>(null);

  useEffect(() => {
    if (speech.transcript) {
      setText(speech.transcript);
    }
  }, [speech.transcript]);

  async function handleAnalyze(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = text.trim();
    if (!trimmed) {
      setExtractError(t(lang, "reportEmptyError"));
      return;
    }

    setExtracting(true);
    setExtractError(null);
    try {
      const result = await extractNlp(trimmed, lang);
      setExtraction(result);
      if (result.missing.includes("landmark")) {
        tts.speak(t(lang, "ttsPromptSample"));
      } else {
        tts.speak(
          `${t(lang, `category_${result.category}`)} — ${result.landmark || result.description}`,
        );
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setExtractError(t(lang, "reportExtractError", { message }));
    } finally {
      setExtracting(false);
    }
  }

  function handleClear() {
    speech.reset();
    tts.cancel();
    setText("");
    setExtractError(null);
    setExtraction(null);
  }

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">{t(lang, "reportTitle")}</h1>
          <p className="mt-1 text-sm text-slate-600">{t(lang, "reportSubtitle")}</p>
        </div>

        <div
          className="flex items-center gap-1.5"
          role="group"
          aria-label={t(lang, "languageLabel")}
        >
          {(Object.keys(LANGS) as LangCode[]).map((code) => (
            <button
              key={code}
              type="button"
              onClick={() => onLangChange(code)}
              aria-pressed={lang === code}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                lang === code
                  ? "bg-teal-700 text-white"
                  : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-100"
              }`}
            >
              {LANGS[code].label}
            </button>
          ))}
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-col items-center gap-4 text-center">
          <button
            type="button"
            disabled={!speech.supported}
            onClick={() => (speech.listening ? speech.stop() : speech.start())}
            aria-label={t(lang, speech.listening ? "micStop" : "micStart")}
            aria-pressed={speech.listening}
            className={`flex h-24 w-24 items-center justify-center rounded-full text-sm font-semibold text-white shadow-md transition focus:outline-none focus:ring-4 focus:ring-teal-200 disabled:cursor-not-allowed disabled:bg-slate-300 ${
              speech.listening
                ? "animate-pulse bg-rose-600 ring-4 ring-rose-200 hover:bg-rose-700"
                : "bg-gradient-to-br from-blue-600 to-teal-600 hover:from-blue-700 hover:to-teal-700"
            }`}
          >
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              className="h-9 w-9"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3Z"
              />
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M19 10v2a7 7 0 0 1-14 0v-2M12 19v4M8 23h8"
              />
            </svg>
          </button>

          <div className="space-y-1">
            <p className="text-sm font-medium text-slate-800">
              {speech.listening
                ? t(lang, "micListening")
                : t(lang, speech.supported ? "micStart" : "micUnsupported")}
            </p>
            {speech.confidence !== null && (
              <p className="text-xs font-medium text-teal-700">
                {t(lang, "speechConfidence", { pct: Math.round(speech.confidence * 100) })}
              </p>
            )}
          </div>

          {speech.interimTranscript && (
            <div className="w-full rounded-lg border border-teal-200 bg-teal-50 px-4 py-2 text-left text-sm text-teal-900">
              <span className="font-semibold">{t(lang, "interimLabel")} </span>
              <span>{speech.interimTranscript}</span>
            </div>
          )}

          {speech.error && (
            <p className="w-full rounded-lg border border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-800">
              {t(lang, "micError", { code: speech.error })}
            </p>
          )}

          <div className="flex flex-wrap justify-center gap-2 pt-1">
            <button
              type="button"
              onClick={() =>
                tts.speaking ? tts.cancel() : tts.speak(t(lang, "ttsPromptSample"))
              }
              className="rounded-lg border border-slate-300 bg-slate-50 px-3.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
            >
              {t(lang, tts.speaking ? "ttsStop" : "ttsSpeakPrompt")}
            </button>
          </div>
        </div>

        {(!tts.hasVoice || tts.fallbackText) && (
          <div className="mt-4 rounded-lg border border-blue-200 bg-blue-50 p-3 text-sm text-blue-900">
            {!tts.hasVoice && (
              <p className="text-xs font-medium text-blue-800">
                {t(lang, "ttsNoVoice", { lang: LANGS[lang].label })}
              </p>
            )}
            {tts.fallbackText && (
              <p className={!tts.hasVoice ? "mt-1" : ""}>
                <span className="font-semibold">{t(lang, "ttsFallbackLabel")}: </span>
                <span>{tts.fallbackText}</span>
              </p>
            )}
          </div>
        )}
      </div>

      <form
        onSubmit={(e) => void handleAnalyze(e)}
        className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        <div>
          <label
            htmlFor="report-description"
            className="block text-sm font-semibold text-slate-800"
          >
            {t(lang, "reportTextLabel")}
          </label>
          <textarea
            id="report-description"
            rows={4}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={t(lang, "reportTextPlaceholder")}
            className="mt-2 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-200"
          />
        </div>

        {extractError && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
            {extractError}
          </div>
        )}

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="submit"
            disabled={extracting}
            className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {t(lang, extracting ? "reportAnalyzing" : "reportAnalyze")}
          </button>
          <button
            type="button"
            onClick={handleClear}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-100"
          >
            {t(lang, "reportClear")}
          </button>
        </div>
      </form>

      {extraction && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold text-slate-900">{t(lang, "nlpResultTitle")}</h2>
            {extraction.simulated && (
              <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-800">
                {t(lang, "nlpSimulatedBadge")}
              </span>
            )}
          </div>

          <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
            <div className="rounded-lg bg-slate-50 p-3">
              <dt className="text-slate-500">{t(lang, "nlpCategory")}</dt>
              <dd className="mt-1 font-semibold text-slate-900">
                {t(lang, `category_${extraction.category}`)}
              </dd>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <dt className="text-slate-500">{t(lang, "nlpUrgency")}</dt>
              <dd className="mt-1 font-semibold text-slate-900">
                {t(lang, `urgency_${extraction.urgency}`)}
              </dd>
            </div>
            <div className="rounded-lg bg-slate-50 p-3 sm:col-span-2">
              <dt className="text-slate-500">{t(lang, "nlpDescription")}</dt>
              <dd className="mt-1 font-medium text-slate-900">{extraction.description}</dd>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <dt className="text-slate-500">{t(lang, "nlpLandmark")}</dt>
              <dd className="mt-1 font-semibold text-slate-900">
                {extraction.landmark
                  ? extraction.landmark_en && extraction.landmark_en !== extraction.landmark
                    ? `${extraction.landmark} (${extraction.landmark_en})`
                    : extraction.landmark
                  : t(lang, "nlpNoneMissing")}
              </dd>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <dt className="text-slate-500">{t(lang, "nlpConfidence")}</dt>
              <dd className="mt-1 font-semibold text-slate-900">
                {Math.round(extraction.confidence * 100)}%
              </dd>
            </div>
            <div className="rounded-lg bg-slate-50 p-3 sm:col-span-2">
              <dt className="text-slate-500">{t(lang, "nlpMissing")}</dt>
              <dd className="mt-1 font-semibold text-slate-900">
                {extraction.missing.length > 0
                  ? extraction.missing.join(", ")
                  : t(lang, "nlpNoneMissing")}
              </dd>
            </div>
          </dl>
        </div>
      )}
    </section>
  );
}
