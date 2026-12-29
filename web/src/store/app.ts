import { create } from 'zustand'

type Language = 'en' | 'ru'

const LANGUAGE_KEY = 'cs2-aimaudit:language'

function storedLanguage(): Language {
  try {
    const raw = window.localStorage.getItem(LANGUAGE_KEY)
    return raw === 'ru' ? 'ru' : 'en'
  } catch {
    return 'en'
  }
}

interface AppState {
  language: Language
  setLanguage: (language: Language) => void
}

export const useAppStore = create<AppState>((set) => ({
  language: storedLanguage(),
  setLanguage: (language) => {
    try {
      window.localStorage.setItem(LANGUAGE_KEY, language)
    } catch {
      // Storage may be disabled; the choice still applies to this session.
    }
    set({ language })
  },
}))
