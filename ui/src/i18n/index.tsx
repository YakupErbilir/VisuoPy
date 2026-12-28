import React, { createContext, useCallback, useContext, useMemo, useState } from "react";
import type { Lang } from "../api/types";
import { enDict } from "./en";
import { kuDict } from "./ku";
import { trDict } from "./tr";
import type { TranslationDict } from "./types";

const DICTS: Record<Lang, TranslationDict> = {
  tr: trDict,
  en: enDict,
  ku: kuDict,
};

export const SUPPORTED_LANGS: { code: Lang; label: string; short: string }[] = [
  { code: "tr", label: "Türkçe", short: "TR" },
  { code: "en", label: "English", short: "EN" },
  { code: "ku", label: "Kurdî", short: "KU" },
];

export function normalizeLang(input: unknown): Lang {
  const s = String(input ?? "").trim().toLowerCase();
  if (s === "en" || s === "ku" || s === "tr") return s;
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
  values: { tr: string; en: string; ku?: string }
): string {
  if (lang === "ku") return values.ku?.trim() || values.en || values.tr;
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
      const saved = window.localStorage.getItem("yerb.lang");
      if (saved === "tr" || saved === "en" || saved === "ku") return saved;
    } catch {
      // ignore storage errors
    }
    return initialLang;
  });

  const setLang = useCallback((next: Lang) => {
    setLangState(next);
    document.documentElement.lang = next;
    try {
      window.localStorage.setItem("yerb.lang", next);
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
