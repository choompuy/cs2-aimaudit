import { create } from "zustand";

export type Language = "en" | "ru";

interface AppState {
  language: Language;
  selectedPlayer: string | null;
  setLanguage: (language: Language) => void;
  setSelectedPlayer: (player: string | null) => void;
}

export const useAppStore = create<AppState>((set) => ({
  language: "en",
  selectedPlayer: null,
  setLanguage: (language) => set({ language }),
  setSelectedPlayer: (selectedPlayer) => set({ selectedPlayer }),
}));
