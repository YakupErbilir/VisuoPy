import React, { createContext, useCallback, useContext, useMemo, useState } from "react";
import type { Lang } from "../api/types";
import { enDict } from "./en";
import { trDict } from "./tr";
import type { TranslationDict } from "./types";

const DICTS: Record<Lang, TranslationDict> = {
  tr: trDict,
  en: enDict,
};

export const SUPPORTED_LANGS: { code: Lang; label: string; short: string }[] = [
  { code: "tr", label: "Türkçe", short: "TR" },
  { code: "en", label: "English", short: "EN" },
];

export function normalizeLang(input: unknown): Lang {
  const s = String(input ?? "").trim().toLowerCase();
  if (s === "en") return "en";
  return "tr";
}

export function interpolate(
  template: string,
  vars?: Record<string, string | number>
): string {
  if (!vars) return template;
  return template.replace(/\{(\w+)\}/g, (_, k: string) =>
    k in vars ? String(vars[k]) : `{${k}}`
  );
}

export function pickLocalized(
  lang: Lang,
  values: { tr: string; en: string }
): string {
  if (lang === "en") return values.en || values.tr;
  return values.tr || values.en;
}

interface I18nContextValue {
  lang: Lang;
  setLang: (lang: Lang) => void;
  dict: TranslationDict;
  fmt: (template: string, vars?: Record<string, string | number>) => string;
}

const I18nContext = createContext<I18nContextValue | null>(null);

export const I18nProvider: React.FC<{
  initialLang?: Lang;
  children: React.ReactNode;
}> = ({ initialLang = "tr", children }) => {
  const [lang, setLangState] = useState<Lang>(() => {
    try {
      const saved =
        window.localStorage.getItem("visuopy.lang") ??
        window.localStorage.getItem("visuopy.lang");
      if (saved === "tr" || saved === "en") return saved;
      if (saved === "ku") return "tr";
    } catch {
      // ignore storage errors
    }
    return initialLang;
  });

  const setLang = useCallback((next: Lang) => {
    const safe: Lang = next === "en" ? "en" : "tr";
    setLangState(safe);
    document.documentElement.lang = safe;
    try {
      window.localStorage.setItem("visuopy.lang", safe);
    } catch {
      // ignore storage errors
    }
  }, []);

  const value = useMemo<I18nContextValue>(
    () => ({
      lang,
      setLang,
      dict: DICTS[lang],
      fmt: interpolate,
    }),
    [lang, setLang]
  );

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
};

export function useI18n(): I18nContextValue {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n must be used inside I18nProvider");
  return ctx;
}
