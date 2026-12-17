/**
 * Languages of the app (English and French). Texts are written in English as message ids,
 * `i18n._("English text")`, and translated in locale/fr/messages.po (`npm run extract`,
 * then fill in the French; `npm run compile`). The fixed glossary of the Python app applies.
 */
import { i18n } from "@lingui/core";

import { messages as en } from "../locale/en/messages";
import { messages as fr } from "../locale/fr/messages";
import { setRequestLanguage } from "./api";

export const LANGUAGES = { en: "English", fr: "Français" } as const;
export type Language = keyof typeof LANGUAGES;
const STORAGE_KEY = "castrum.language"; // only the chosen language, before sign-in

i18n.load({ en, fr });

export function normalise(lang: string | null | undefined): Language {
  const code = (lang ?? "").toLowerCase().split(/[-_]/)[0];
  return code === "fr" ? "fr" : "en";
}

export function initialLanguage(): Language {
  return normalise(window.localStorage.getItem(STORAGE_KEY) ?? window.navigator.language);
}

export function activate(lang: string): Language {
  const code = normalise(lang);
  i18n.activate(code);
  setRequestLanguage(code);
  document.documentElement.lang = code;
  window.localStorage.setItem(STORAGE_KEY, code);
  return code;
}

export { i18n };
