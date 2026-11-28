export const LANGS = {
  en: { label: "English", stt: "en-IN" },
  ta: { label: "தமிழ்", stt: "ta-IN" },
  hi: { label: "हिन्दी", stt: "hi-IN" },
} as const;

export type LangCode = keyof typeof LANGS;
