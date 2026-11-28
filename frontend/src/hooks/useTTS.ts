import { useCallback, useEffect, useMemo, useState } from "react";
import { LANGS, type LangCode } from "../i18n/langs";

export function useTTS(lang: LangCode) {
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [speaking, setSpeaking] = useState(false);
  const [fallbackText, setFallbackText] = useState("");

  useEffect(() => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    const synth = window.speechSynthesis;
    const load = () => setVoices(synth.getVoices());

    load();
    synth.addEventListener("voiceschanged", load);
    const timer = window.setTimeout(load, 400);

    return () => {
      synth.removeEventListener("voiceschanged", load);
      window.clearTimeout(timer);
      synth.cancel();
    };
  }, []);

  useEffect(() => {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setSpeaking(false);
    setFallbackText("");
  }, [lang]);

  const matchedVoice = useMemo(() => {
    const norm = (s: string) => s.replace(/_/g, "-").toLowerCase();
    const target = norm(LANGS[lang].stt);
    const prefix = lang.toLowerCase();
    return (
      voices.find((v) => norm(v.lang) === target) ??
      voices.find(
        (v) => norm(v.lang) === prefix || norm(v.lang).startsWith(`${prefix}-`),
      ) ??
      null
    );
  }, [voices, lang]);

  const hasVoice = matchedVoice !== null;

  const cancel = useCallback(() => {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setSpeaking(false);
    setFallbackText("");
  }, []);

  const speak = useCallback(
    (text: string) => {
      const clean = text.trim();
      setFallbackText(clean);

      if (
        !clean ||
        typeof window === "undefined" ||
        !("speechSynthesis" in window) ||
        !matchedVoice
      ) {
        setSpeaking(false);
        return;
      }

      const synth = window.speechSynthesis;
      synth.cancel();

      const utterance = new SpeechSynthesisUtterance(clean);
      utterance.lang = matchedVoice.lang.replace(/_/g, "-");
      utterance.voice = matchedVoice;
      utterance.onstart = () => setSpeaking(true);
      utterance.onend = () => setSpeaking(false);
      utterance.onerror = () => setSpeaking(false);

      try {
        setSpeaking(true);
        synth.speak(utterance);
      } catch {
        setSpeaking(false);
      }
    },
    [matchedVoice],
  );

  return { speak, cancel, speaking, hasVoice, fallbackText };
}
