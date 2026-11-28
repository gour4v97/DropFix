import en from "./en.json";
import ta from "./ta.json";
import hi from "./hi.json";
import type { LangCode } from "./langs";

const DICTS: Record<LangCode, Record<string, string>> = { en, ta, hi };

export function t(
  lang: LangCode,
  key: string,
  vars?: Record<string, string | number>,
): string {
  let text = DICTS[lang]?.[key] ?? DICTS.en[key] ?? key;
  if (vars) {
    for (const [k, v] of Object.entries(vars)) {
      text = text.replaceAll(`{{${k}}}`, String(v));
    }
  }
  return text;
}
