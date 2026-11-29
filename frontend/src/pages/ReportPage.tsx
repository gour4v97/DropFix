import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useSpeech } from "../hooks/useSpeech";
import { useTTS } from "../hooks/useTTS";
import { t } from "../i18n";
import { LANGS, type LangCode } from "../i18n/langs";
import { extractNlp, createComplaint, type Category, type NlpExtraction, type Urgency } from "../lib/api";
import LocationMap from "../components/LocationMap";
import WaveformAnimation from "../components/WaveformAnimation";

type Step = "input" | "extraction" | "location" | "confirm" | "submitted";

interface Props { lang: LangCode; onLangChange: (l: LangCode) => void; }

export default function ReportPage({ lang, onLangChange }: Props) {
  const speech = useSpeech(lang);
  const tts = useTTS(lang);

  const [step, setStep] = useState<Step>("input");
  const [text, setText] = useState("");
  const [extracting, setExtracting] = useState(false);
  const [extractError, setExtractError] = useState<string | null>(null);
  const [extraction, setExtraction] = useState<NlpExtraction | null>(null);

  // missing field fill-in
  const [missingValue, setMissingValue] = useState("");

  // location
  const [lat, setLat] = useState<number | null>(null);
  const [lng, setLng] = useState<number | null>(null);
  const [gpsLoading, setGpsLoading] = useState(false);
  const [gpsError, setGpsError] = useState<string | null>(null);
  const [gpsPanSeq, setGpsPanSeq] = useState(0);

  // submit
  const [lowConfConfirmed, setLowConfConfirmed] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitResult, setSubmitResult] = useState<{ merged: boolean; id: number } | null>(null);

  useEffect(() => {
    if (speech.transcript) setText(speech.transcript);
  }, [speech.transcript]);

  function promptForMissing(item: string): string {
    if (item === "landmark") return t(lang, "reportLandmarkPrompt");
    const fieldLabel =
      item === "category" ? t(lang, "nlpCategory") :
      item === "urgency" ? t(lang, "nlpUrgency") :
      item === "description" ? t(lang, "nlpDescription") : item;
    return t(lang, "reportMissingPrompt", { field: fieldLabel });
  }

  async function handleAnalyze(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (speech.listening) speech.stop();
    const trimmed = text.trim();
    if (!trimmed) { setExtractError(t(lang, "reportEmptyError")); return; }
    setExtracting(true); setExtractError(null);
    setMissingValue(""); setLowConfConfirmed(false); setGpsError(null); setSubmitError(null);
    try {
      const result = await extractNlp(trimmed, lang);
      setExtraction(result);
      if (result.missing.length > 0) {
        tts.speak(promptForMissing(result.missing[0]));
      } else {
        tts.speak(`${t(lang, `category_${result.category}`)} — ${result.landmark || result.description}`);
      }
      setStep("extraction");
    } catch (err) {
      setExtractError(t(lang, "reportExtractError", { message: err instanceof Error ? err.message : String(err) }));
    } finally { setExtracting(false); }
  }

  function handleMissingSubmit() {
    if (!extraction || extraction.missing.length === 0) return;
    const nextMissing = extraction.missing[0];
    const trimmed = missingValue.trim();
    let updated: NlpExtraction;
    const remaining = extraction.missing.filter((m) => m !== nextMissing);

    if (nextMissing === "landmark") {
      if (!trimmed) return;
      updated = { ...extraction, landmark: trimmed, landmark_en: trimmed, missing: remaining };
    } else if (nextMissing === "category") {
      updated = { ...extraction, category: (trimmed || extraction.category) as Category, missing: remaining };
    } else if (nextMissing === "urgency") {
      updated = { ...extraction, urgency: (trimmed || extraction.urgency) as Urgency, missing: remaining };
    } else if (nextMissing === "description") {
      if (!trimmed) return;
      updated = { ...extraction, description: trimmed, missing: remaining };
    } else {
      if (!trimmed) return;
      updated = { ...extraction, missing: remaining };
    }

    setExtraction(updated);
    setMissingValue("");
    if (remaining.length === 0) {
      setStep("location");
    } else {
      tts.speak(promptForMissing(remaining[0]));
    }
  }

  function handleGps() {
    if (!navigator.geolocation) {
      setGpsError(t(lang, "reportLocationGpsError"));
      return;
    }
    setGpsLoading(true);
    setGpsError(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLat(pos.coords.latitude);
        setLng(pos.coords.longitude);
        setGpsPanSeq((n) => n + 1);
        setGpsLoading(false);
      },
      () => {
        setGpsLoading(false);
        setGpsError(t(lang, "reportLocationGpsError"));
      },
      { enableHighAccuracy: true, timeout: 10000 },
    );
  }

  function goToConfirm() {
    if (lat === null || lng === null || !extraction) return;
    setLowConfConfirmed(false);
    setSubmitError(null);
    const summary = t(lang, "reportConfirmSummary", {
      category: t(lang, `category_${extraction.category}`),
      urgency: t(lang, `urgency_${extraction.urgency}`),
      landmark: extraction.landmark || "—",
      lat: lat.toFixed(5), lng: lng.toFixed(5),
    });
    tts.speak(summary + " " + t(lang, "reportConfirmQuestion"));
    setStep("confirm");
  }

  async function handleSubmit() {
    if (!extraction || lat === null || lng === null) return;
    if (extraction.confidence < 0.6 && !lowConfConfirmed) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const res = await createComplaint({
        category: extraction.category,
        description: extraction.description,
        language: extraction.language,
        lat, lng,
        landmark: extraction.landmark,
        landmark_en: extraction.landmark_en,
        urgency: extraction.urgency,
        confidence: extraction.confidence,
        confirmed: extraction.confidence >= 0.6 ? true : lowConfConfirmed,
      });
      setSubmitResult({ merged: res.merged, id: res.id });
      const msg = res.merged
        ? t(lang, "reportMerged", { id: res.id })
        : t(lang, "reportSubmittedId", { id: res.id });
      tts.speak(msg);
      setStep("submitted");
    } catch (err) {
      setSubmitError(t(lang, "reportSubmitError", { message: err instanceof Error ? err.message : String(err) }));
    } finally { setSubmitting(false); }
  }

  function handleReset() {
    speech.reset(); tts.cancel();
    setText(""); setExtraction(null); setExtractError(null);
    setMissingValue(""); setLat(null); setLng(null);
    setGpsError(null); setGpsPanSeq(0);
    setLowConfConfirmed(false); setSubmitError(null);
    setSubmitResult(null); setStep("input");
  }

  // Step indicators
  const steps: { key: Step; label: string }[] = [
    { key: "input", label: t(lang, "reportStepInput") },
    { key: "extraction", label: t(lang, "reportStepExtraction") },
    { key: "location", label: t(lang, "reportStepLocation") },
    { key: "confirm", label: t(lang, "reportStepConfirm") },
    { key: "submitted", label: t(lang, "reportStepSubmitted") },
  ];
  const stepIdx = steps.findIndex(s => s.key === step);

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">{t(lang, "reportTitle")}</h1>
          <p className="mt-1 text-sm text-slate-600">{t(lang, "reportSubtitle")}</p>
        </div>
        <div className="flex items-center gap-1.5" role="group" aria-label={t(lang, "languageLabel")}>
          {(Object.keys(LANGS) as LangCode[]).map((code) => (
            <button key={code} type="button" onClick={() => onLangChange(code)} aria-pressed={lang === code}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${lang === code ? "bg-teal-700 text-white" : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-100"}`}>
              {LANGS[code].label}
            </button>
          ))}
        </div>
      </div>

      {/* Step indicator */}
      <div className="flex gap-1 text-xs font-medium">
        {steps.map((s, i) => (
          <div key={s.key} className={`flex-1 rounded-full py-1 text-center ${i <= stepIdx ? "bg-teal-700 text-white" : "bg-slate-200 text-slate-500"}`}>
            {s.label}
          </div>
        ))}
      </div>

      {/* STEP: input */}
      {step === "input" && (
        <>
          <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex flex-col items-center gap-4 text-center">
              <button type="button" disabled={!speech.supported || speech.transcribing}
                onClick={() => speech.listening ? speech.stop() : speech.start()}
                aria-label={t(lang, speech.listening ? "micStop" : "micStart")}
                aria-pressed={speech.listening}
                className={`relative flex h-24 w-24 items-center justify-center rounded-full text-sm font-semibold text-white shadow-md transition disabled:cursor-not-allowed disabled:bg-slate-300 ${speech.listening ? "bg-rose-600" : "bg-gradient-to-br from-blue-600 to-teal-600 hover:from-blue-700 hover:to-teal-700"}`}>
                {speech.listening && <WaveformAnimation />}
                {speech.transcribing ? (
                  <span className="h-8 w-8 animate-spin rounded-full border-4 border-white/30 border-t-white" aria-hidden="true" />
                ) : (
                  <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="relative h-9 w-9">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3Z" />
                    <path strokeLinecap="round" strokeLinejoin="round" d="M19 10v2a7 7 0 0 1-14 0v-2M12 19v4M8 23h8" />
                  </svg>
                )}
              </button>
              <p className="text-sm font-medium text-slate-800">
                {speech.transcribing
                  ? t(lang, "micTranscribing")
                  : speech.listening
                    ? t(lang, speech.recordingFallback ? "micListeningTapStop" : "micListening")
                    : t(lang, speech.supported ? "micStart" : "micUnsupported")}
              </p>
              {speech.confidence !== null && (
                <p className="text-xs font-medium text-teal-700">{t(lang, "speechConfidence", { pct: Math.round(speech.confidence * 100) })}</p>
              )}
              {speech.interimTranscript && (
                <div className="w-full rounded-lg border border-teal-200 bg-teal-50 px-4 py-2 text-left text-sm text-teal-900">
                  <span className="font-semibold">{t(lang, "interimLabel")} </span><span>{speech.interimTranscript}</span>
                </div>
              )}
              {speech.error && (
                <p className="w-full rounded-lg border border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-800">
                  {speech.error === "transcribe-failed" ? t(lang, "micTranscribeFailed") : t(lang, "micError", { code: speech.error })}
                </p>
              )}
              <button
                type="button"
                onClick={() => (tts.speaking ? tts.cancel() : tts.speak(t(lang, "ttsPromptSample")))}
                className="rounded-md border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
              >
                {t(lang, tts.speaking ? "ttsStop" : "ttsSpeakPrompt")}
              </button>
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
          <form onSubmit={(e) => void handleAnalyze(e)} className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <div>
              <label htmlFor="report-desc" className="block text-sm font-semibold text-slate-800">{t(lang, "reportTextLabel")}</label>
              <textarea id="report-desc" rows={4} value={text} onChange={(e) => setText(e.target.value)}
                placeholder={t(lang, "reportTextPlaceholder")}
                className="mt-2 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-200" />
            </div>
            {extractError && <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{extractError}</div>}
            <div className="flex flex-wrap items-center gap-3">
              <button type="submit" disabled={extracting} className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-60">
                {t(lang, extracting ? "reportAnalyzing" : "reportAnalyze")}
              </button>
              <button type="button" onClick={handleReset} className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-100">
                {t(lang, "reportClear")}
              </button>
            </div>
          </form>
        </>
      )}

      {/* STEP: extraction */}
      {step === "extraction" && extraction && (
        <div className="space-y-4">
          <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-lg font-semibold text-slate-900">{t(lang, "nlpResultTitle")}</h2>
              {extraction.simulated && <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-800">{t(lang, "nlpSimulatedBadge")}</span>}
            </div>
            <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
              <div className="rounded-lg bg-slate-50 p-3"><dt className="text-slate-500">{t(lang, "nlpCategory")}</dt><dd className="mt-1 font-semibold">{t(lang, `category_${extraction.category}`)}</dd></div>
              <div className="rounded-lg bg-slate-50 p-3"><dt className="text-slate-500">{t(lang, "nlpUrgency")}</dt><dd className="mt-1 font-semibold">{t(lang, `urgency_${extraction.urgency}`)}</dd></div>
              <div className="rounded-lg bg-slate-50 p-3 sm:col-span-2"><dt className="text-slate-500">{t(lang, "nlpDescription")}</dt><dd className="mt-1 font-medium">{extraction.description}</dd></div>
              <div className="rounded-lg bg-slate-50 p-3">
                <dt className="text-slate-500">{t(lang, "nlpLandmark")}</dt>
                <dd className="mt-1 font-semibold">
                  {extraction.landmark
                    ? extraction.landmark_en && extraction.landmark_en !== extraction.landmark
                      ? `${extraction.landmark} (${extraction.landmark_en})`
                      : extraction.landmark
                    : t(lang, "nlpNoneMissing")}
                </dd>
              </div>
              <div className="rounded-lg bg-slate-50 p-3"><dt className="text-slate-500">{t(lang, "nlpConfidence")}</dt><dd className="mt-1 font-semibold">{Math.round(extraction.confidence * 100)}%</dd></div>
              <div className="rounded-lg bg-slate-50 p-3 sm:col-span-2">
                <dt className="text-slate-500">{t(lang, "nlpMissing")}</dt>
                <dd className="mt-1 font-semibold">
                  {extraction.missing.length > 0 ? extraction.missing.join(", ") : t(lang, "nlpNoneMissing")}
                </dd>
              </div>
            </dl>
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

          {extraction.missing.length > 0 ? (() => {
            const nextMissing = extraction.missing[0];
            const isSelect = nextMissing === "category" || nextMissing === "urgency";
            return (
              <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-3">
                <label htmlFor="report-missing-input" className="block text-sm font-semibold text-slate-800">
                  {promptForMissing(nextMissing)}
                </label>
                {nextMissing === "category" ? (
                  <select
                    id="report-missing-input"
                    value={missingValue || extraction.category}
                    onChange={(e) => setMissingValue(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-200"
                  >
                    {(["leaking_pipe", "overflowing_tank", "broken_tap", "other_water"] as Category[]).map((c) => (
                      <option key={c} value={c}>{t(lang, `category_${c}`)}</option>
                    ))}
                  </select>
                ) : nextMissing === "urgency" ? (
                  <select
                    id="report-missing-input"
                    value={missingValue || extraction.urgency}
                    onChange={(e) => setMissingValue(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-200"
                  >
                    {(["low", "medium", "high"] as Urgency[]).map((u) => (
                      <option key={u} value={u}>{t(lang, `urgency_${u}`)}</option>
                    ))}
                  </select>
                ) : (
                  <input
                    id="report-missing-input"
                    type="text"
                    value={missingValue}
                    onChange={(e) => setMissingValue(e.target.value)}
                    placeholder={nextMissing === "landmark" ? t(lang, "reportLandmarkPlaceholder") : ""}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-200"
                  />
                )}
                <button
                  type="button"
                  onClick={handleMissingSubmit}
                  disabled={!isSelect && !missingValue.trim()}
                  className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
                >
                  {t(lang, "reportLandmarkContinue")}
                </button>
              </div>
            );
          })() : (
            <button
              type="button"
              onClick={() => setStep("location")}
              className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800"
            >
              {t(lang, "reportLocationContinue")}
            </button>
          )}
        </div>
      )}

      {/* STEP: location */}
      {step === "location" && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-4">
          <h2 className="text-lg font-semibold text-slate-900">{t(lang, "reportLocationTitle")}</h2>
          <div className="flex flex-wrap gap-3">
            <button type="button" onClick={handleGps} disabled={gpsLoading}
              className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60">
              {gpsLoading ? "…" : t(lang, "reportLocationGps")}
            </button>
          </div>
          {gpsError && (
            <div role="alert" className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
              {gpsError}
            </div>
          )}
          <p className="text-sm text-slate-500">{t(lang, "reportLocationTapMap")}</p>
          <LocationMap
            lat={lat}
            lng={lng}
            recenterKey={gpsPanSeq}
            ariaLabel={t(lang, "reportLocationTitle")}
            onPick={(la, ln) => { setLat(la); setLng(ln); setGpsError(null); }}
          />
          {lat !== null && lng !== null && (
            <div className="flex flex-wrap items-center gap-4 text-sm">
              <span className="text-slate-500">{t(lang, "reportLocationLat")}: <strong>{lat.toFixed(5)}</strong></span>
              <span className="text-slate-500">{t(lang, "reportLocationLng")}: <strong>{lng.toFixed(5)}</strong></span>
              <button type="button" onClick={goToConfirm} className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800">
                {t(lang, "reportLocationContinue")}
              </button>
            </div>
          )}
        </div>
      )}

      {/* STEP: confirm */}
      {step === "confirm" && extraction && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-4">
          <h2 className="text-lg font-semibold text-slate-900">{t(lang, "reportConfirmTitle")}</h2>
          {extraction.confidence < 0.6 && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800 space-y-2">
              <p>{t(lang, "reportLowConfidenceWarning", { pct: Math.round(extraction.confidence * 100) })}</p>
              <label className="flex items-center gap-2 font-medium text-amber-900 cursor-pointer">
                <input
                  type="checkbox"
                  checked={lowConfConfirmed}
                  onChange={(e) => setLowConfConfirmed(e.target.checked)}
                  className="h-4 w-4 rounded border-amber-400 text-teal-700 focus:ring-teal-500"
                />
                <span>{t(lang, "reportLowConfidenceConfirm")}</span>
              </label>
            </div>
          )}
          <dl className="grid gap-3 text-sm sm:grid-cols-2">
            <div className="rounded-lg bg-slate-50 p-3"><dt className="text-slate-500">{t(lang, "nlpCategory")}</dt><dd className="mt-1 font-semibold">{t(lang, `category_${extraction.category}`)}</dd></div>
            <div className="rounded-lg bg-slate-50 p-3"><dt className="text-slate-500">{t(lang, "nlpUrgency")}</dt><dd className="mt-1 font-semibold">{t(lang, `urgency_${extraction.urgency}`)}</dd></div>
            <div className="rounded-lg bg-slate-50 p-3"><dt className="text-slate-500">{t(lang, "nlpLandmark")}</dt><dd className="mt-1 font-semibold">{extraction.landmark || "—"}</dd></div>
            <div className="rounded-lg bg-slate-50 p-3"><dt className="text-slate-500">{t(lang, "nlpConfidence")}</dt><dd className="mt-1 font-semibold">{Math.round(extraction.confidence * 100)}%</dd></div>
            <div className="rounded-lg bg-slate-50 p-3 sm:col-span-2"><dt className="text-slate-500">{t(lang, "nlpDescription")}</dt><dd className="mt-1 font-medium">{extraction.description}</dd></div>
          </dl>
          {(!tts.hasVoice || tts.fallbackText) && (
            <div className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-sm text-blue-900">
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
          {submitError && (
            <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
              {submitError}
            </div>
          )}
          <p className="text-sm font-medium text-slate-800">{t(lang, "reportConfirmQuestion")}</p>
          <div className="flex gap-3">
            <button
              type="button"
              onClick={() => void handleSubmit()}
              disabled={submitting || (extraction.confidence < 0.6 && !lowConfConfirmed)}
              className="rounded-lg bg-teal-700 px-5 py-2 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-60 disabled:cursor-not-allowed"
            >
              {submitting ? t(lang, "reportSubmitting") : t(lang, "reportConfirmYes")}
            </button>
            <button
              type="button"
              onClick={() => { tts.cancel(); setLowConfConfirmed(false); setSubmitError(null); setStep("input"); }}
              className="rounded-lg border border-slate-300 bg-white px-5 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-100"
            >
              {t(lang, "reportConfirmNo")}
            </button>
          </div>
        </div>
      )}

      {/* STEP: submitted */}
      {step === "submitted" && submitResult && (
        <div className="rounded-xl border border-green-200 bg-green-50 p-8 shadow-sm text-center space-y-4">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-emerald-100 text-emerald-700">
            <svg className="h-7 w-7" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.25" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M20 6L9 17l-5-5" />
            </svg>
          </div>
          <h2 className="text-2xl font-bold text-green-900">{t(lang, "reportSubmittedTitle")}</h2>
          <p className="text-lg font-semibold text-green-800">{t(lang, "reportSubmittedId", { id: submitResult.id })}</p>
          {submitResult.merged && <p className="text-sm font-medium text-green-700">{t(lang, "reportMerged", { id: submitResult.id })}</p>}
          {(!tts.hasVoice || tts.fallbackText) && (
            <div className="mx-auto max-w-md rounded-lg border border-blue-200 bg-blue-50 p-3 text-left text-sm text-blue-900">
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
          <div className="flex flex-wrap justify-center gap-3">
            <Link
              to={`/complaint/${submitResult.id}`}
              className="rounded-lg border border-teal-700 bg-white px-5 py-2.5 text-sm font-semibold text-teal-700 hover:bg-teal-50"
            >
              {t(lang, "mapViewDetail")}
            </Link>
            <button type="button" onClick={handleReset} className="rounded-lg bg-teal-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-teal-800">
              {t(lang, "reportNewReport")}
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
