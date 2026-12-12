import { useCallback } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import { useAppStore } from "../store/app";

interface TranslationResponse {
  lang: string;
  strings: Record<string, string>;
}

export type Translate = (key: string, fallback: string) => string;

export function useTranslations() {
  const language = useAppStore((state) => state.language);
  const query = useQuery({
    queryKey: ["i18n", language],
    queryFn: () => api<TranslationResponse>(`/api/i18n/${language}`),
    staleTime: Infinity,
  });
  const strings = query.data?.strings;
  const t = useCallback<Translate>((key, fallback) => strings?.[key] ?? fallback, [strings]);
  return { ...query, language, t };
}
