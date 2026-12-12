import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import { useAppStore } from "../store/app";

interface TranslationResponse {
  lang: string;
  strings: Record<string, string>;
}

export function useTranslations() {
  const language = useAppStore((state) => state.language);
  const query = useQuery({
    queryKey: ["i18n", language],
    queryFn: () => api<TranslationResponse>(`/api/i18n/${language}`),
  });
  return {
    ...query,
    language,
    t: (key: string, fallback: string) => query.data?.strings[key] ?? fallback,
  };
}
