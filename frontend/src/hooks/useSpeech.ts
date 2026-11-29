import { useCallback, useEffect, useRef, useState } from "react";
import { LANGS, type LangCode } from "../i18n/langs";
import { transcribeAudio } from "../lib/api";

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

function canRecord(): boolean {
  return (
    typeof navigator !== "undefined" &&
    !!navigator.mediaDevices?.getUserMedia &&
    typeof MediaRecorder !== "undefined"
  );
}

export function useSpeech(lang: LangCode) {
  const [transcript, setTranscript] = useState("");
  const [interimTranscript, setInterimTranscript] = useState("");
  const [confidence, setConfidence] = useState<number | null>(null);
  const [listening, setListening] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [recordingFallback, setRecordingFallback] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const recRef = useRef<SpeechRecognitionInstance | null>(null);
  const mediaRecRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const supported = getCtor() !== null || canRecord();

  const cleanupRec = useCallback(() => {
    const rec = recRef.current;
    if (rec) {
      rec.onresult = null;
      rec.onerror = null;
      rec.onend = null;
      try { rec.abort(); } catch { /* ignore */ }
      recRef.current = null;
    }
    const mr = mediaRecRef.current;
    if (mr) {
      mr.ondataavailable = null;
      mr.onstop = null;
      try { if (mr.state !== "inactive") mr.stop(); } catch { /* ignore */ }
      mediaRecRef.current = null;
    }
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
  }, []);

  useEffect(() => {
    cleanupRec();
    setListening(false);
    setRecordingFallback(false);
    setInterimTranscript("");
    return cleanupRec;
  }, [lang, cleanupRec]);

  const startRecorder = useCallback(async () => {
    cleanupRec();
    setError(null);
    setInterimTranscript("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      const opts = MediaRecorder.isTypeSupported("audio/webm") ? { mimeType: "audio/webm" } : undefined;
      const mr = new MediaRecorder(stream, opts);
      const chunks: BlobPart[] = [];
      mr.ondataavailable = (e) => { if (e.data.size > 0) chunks.push(e.data); };
      mr.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        streamRef.current = null;
        mediaRecRef.current = null;
        setListening(false);
        setRecordingFallback(false);
        const blob = new Blob(chunks, { type: "audio/webm" });
        if (blob.size === 0) return;
        setTranscribing(true);
        transcribeAudio(blob, lang)
          .then((res) => {
            const text = res.text.trim();
            if (text) setTranscript((prev) => (prev ? `${prev} ${text}` : text));
          })
          .catch(() => setError("transcribe-failed"))
          .finally(() => setTranscribing(false));
      };
      mediaRecRef.current = mr;
      mr.start();
      setRecordingFallback(true);
      setListening(true);
    } catch {
      cleanupRec();
      setListening(false);
      setRecordingFallback(false);
      setError("transcribe-failed");
    }
  }, [lang, cleanupRec]);

  const start = useCallback(() => {
    const Ctor = getCtor();
    if (!Ctor) {
      if (canRecord()) void startRecorder();
      else setError("unsupported");
      return;
    }

    cleanupRec();
    setError(null);
    setRecordingFallback(false);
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
      if (event.error === "network" && canRecord()) {
        void startRecorder();
        return;
      }
      if (event.error !== "aborted") {
        setError(event.error || "speech-error");
      }
    };

    rec.onend = () => {
      if (recRef.current === rec) {
        setListening(false);
        setInterimTranscript("");
        recRef.current = null;
      }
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
  }, [lang, cleanupRec, startRecorder]);

  const stop = useCallback(() => {
    if (mediaRecRef.current && mediaRecRef.current.state !== "inactive") {
      try { mediaRecRef.current.stop(); } catch { /* ignore */ }
      return;
    }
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
    setRecordingFallback(false);
    setTranscribing(false);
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
    transcribing,
    recordingFallback,
    supported,
    error,
    start,
    stop,
    reset,
  };
}
