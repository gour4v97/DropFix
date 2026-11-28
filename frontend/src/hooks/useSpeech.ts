import { useCallback, useEffect, useRef, useState } from "react";
import { LANGS, type LangCode } from "../i18n/langs";

interface SpeechRecognitionInstance extends EventTarget {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((event: SpeechRecognitionEvent) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEvent) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionInstance;
type WindowWithSpeech = Window & {
  SpeechRecognition?: SpeechRecognitionCtor;
  webkitSpeechRecognition?: SpeechRecognitionCtor;
};

function getCtor(): SpeechRecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as WindowWithSpeech;
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export function useSpeech(lang: LangCode) {
  const [transcript, setTranscript] = useState("");
  const [interimTranscript, setInterimTranscript] = useState("");
  const [confidence, setConfidence] = useState<number | null>(null);
  const [listening, setListening] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const recRef = useRef<SpeechRecognitionInstance | null>(null);
  const supported = getCtor() !== null;

  const cleanupRec = useCallback(() => {
    const rec = recRef.current;
    if (!rec) return;
    rec.onresult = null;
    rec.onerror = null;
    rec.onend = null;
    try {
      rec.abort();
    } catch {
      // ignore cleanup errors from inactive instances
    }
    recRef.current = null;
  }, []);

  useEffect(() => {
    cleanupRec();
    setListening(false);
    setInterimTranscript("");
    return cleanupRec;
  }, [lang, cleanupRec]);

  const start = useCallback(() => {
    const Ctor = getCtor();
    if (!Ctor) {
      setError("unsupported");
      return;
    }

    cleanupRec();
    setError(null);
    setInterimTranscript("");

    const rec = new Ctor();
    rec.lang = LANGS[lang].stt;
    rec.interimResults = true;
    rec.continuous = false;

    rec.onresult = (event: SpeechRecognitionEvent) => {
      let finalChunk = "";
      let interimChunk = "";

      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const res = event.results[i];
        const alt = res?.[0];
        if (!alt) continue;
        if (res.isFinal) {
          finalChunk += `${alt.transcript} `;
          if (typeof alt.confidence === "number" && Number.isFinite(alt.confidence)) {
            setConfidence(alt.confidence);
          }
        } else {
          interimChunk += alt.transcript;
        }
      }

      const trimmedFinal = finalChunk.trim();
      if (trimmedFinal) {
        setTranscript((prev) => (prev ? `${prev} ${trimmedFinal}` : trimmedFinal));
      }
      setInterimTranscript(interimChunk.trim());
    };

    rec.onerror = (event: SpeechRecognitionErrorEvent) => {
      setListening(false);
      setInterimTranscript("");
      if (event.error !== "aborted") {
        setError(event.error || "speech-error");
      }
    };

    rec.onend = () => {
      setListening(false);
      setInterimTranscript("");
      recRef.current = null;
    };

    recRef.current = rec;
    try {
      rec.start();
      setListening(true);
    } catch (err) {
      recRef.current = null;
      setListening(false);
      setError(err instanceof Error ? err.message : "start-failed");
    }
  }, [lang, cleanupRec]);

  const stop = useCallback(() => {
    try {
      recRef.current?.stop();
    } catch {
      // ignore stop errors when recognition already ended
    }
    setListening(false);
  }, []);

  const reset = useCallback(() => {
    cleanupRec();
    setListening(false);
    setTranscript("");
    setInterimTranscript("");
    setConfidence(null);
    setError(null);
  }, [cleanupRec]);

  return {
    transcript,
    interimTranscript,
    confidence,
    listening,
    supported,
    error,
    start,
    stop,
    reset,
  };
}
