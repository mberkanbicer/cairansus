import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import en from './locales/en.json'
import tr from './locales/tr.json'
import fr from './locales/fr.json'
import de from './locales/de.json'
import sv from './locales/sv.json'
import ru from './locales/ru.json'
import zh from './locales/zh.json'
import hi from './locales/hi.json'

export type LocaleCode = 'en' | 'tr' | 'fr' | 'de' | 'sv' | 'ru' | 'zh' | 'hi'

export interface LocaleOption {
  code: LocaleCode
  label: string
  nativeName: string
}

export const SUPPORTED_LOCALES: LocaleOption[] = [
  { code: 'tr', label: 'TR', nativeName: 'Türkçe' },
  { code: 'en', label: 'EN', nativeName: 'English' },
  { code: 'fr', label: 'FR', nativeName: 'Français' },
  { code: 'de', label: 'DE', nativeName: 'Deutsch' },
  { code: 'sv', label: 'SV', nativeName: 'Svenska' },
  { code: 'ru', label: 'RU', nativeName: 'Русский' },
  { code: 'zh', label: 'ZH', nativeName: '中文' },
  { code: 'hi', label: 'HI', nativeName: 'हिन्दी' },
]

type Messages = Record<string, string>

const LOCALE_MESSAGES: Record<LocaleCode, Messages> = {
  en,
  tr,
  fr,
  de,
  sv,
  ru,
  zh,
  hi,
}

const STORAGE_KEY = 'cairensus.lang.v1'

function loadInitialLocale(): LocaleCode {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (saved && saved in LOCALE_MESSAGES) {
      return saved as LocaleCode
    }
  } catch {
    // ignore storage errors
  }
  return 'tr'
}

interface I18nContextValue {
  locale: LocaleCode
  setLocale: (code: LocaleCode) => void
  t: (key: string, params?: Record<string, string | number>) => string
}

const I18nContext = createContext<I18nContextValue | null>(null)

export function I18nProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState<LocaleCode>(() => loadInitialLocale())

  const setLocale = useCallback((code: LocaleCode) => {
    setLocaleState(code)
    try {
      localStorage.setItem(STORAGE_KEY, code)
    } catch {
      // ignore storage errors
    }
  }, [])

  const t = useCallback(
    (key: string, params?: Record<string, string | number>): string => {
      const template = LOCALE_MESSAGES[locale][key] ?? LOCALE_MESSAGES.en[key] ?? key
      if (!params) return template
      return template.replace(/\{(\w+)\}/g, (_m, name) =>
        params[name] !== undefined ? String(params[name]) : `{${name}}`
      )
    },
    [locale]
  )

  useEffect(() => {
    document.documentElement.lang = locale
    document.title = t('app.pageTitle')
  }, [locale, t])

  const value = useMemo(() => ({ locale, setLocale, t }), [locale, setLocale, t])

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>
}

export function useI18n(): I18nContextValue {
  const ctx = useContext(I18nContext)
  if (!ctx) {
    throw new Error('useI18n must be used within I18nProvider')
  }
  return ctx
}
