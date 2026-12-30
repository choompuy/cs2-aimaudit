const COMPETITIVE_NAMES = {
  en: [
    'Silver I',
    'Silver II',
    'Silver III',
    'Silver IV',
    'Silver Elite',
    'Silver Elite Master',
    'Gold Nova I',
    'Gold Nova II',
    'Gold Nova III',
    'Gold Nova Master',
    'Master Guardian I',
    'Master Guardian II',
    'Master Guardian Elite',
    'Distinguished Master Guardian',
    'Legendary Eagle',
    'Legendary Eagle Master',
    'Supreme Master First Class',
    'The Global Elite',
  ],
  ru: [
    'Серебро — I',
    'Серебро — II',
    'Серебро — III',
    'Серебро — IV',
    'Серебро — Элита',
    'Серебро — Великий магистр',
    'Золотая звезда — I',
    'Золотая звезда — II',
    'Золотая звезда — III',
    'Золотая звезда — Магистр',
    'Магистр-хранитель — I',
    'Магистр-хранитель — II',
    'Магистр-хранитель — Элита',
    'Заслуженный магистр-хранитель',
    'Легендарный беркут',
    'Легендарный беркут-магистр',
    'Великий магистр высшего ранга',
    'Всемирная элита',
  ],
} as const

export function competitiveRankName(rank: number, language: keyof typeof COMPETITIVE_NAMES): string | undefined {
  return COMPETITIVE_NAMES[language][rank - 1]
}

export function competitiveRankTooltip(oldRank: number, newRank: number, language: keyof typeof COMPETITIVE_NAMES): string {
  const current = competitiveRankName(newRank, language) ?? String(newRank)
  const previous = competitiveRankName(oldRank, language)
  if (!previous || oldRank === newRank) return current
  return `${previous} → ${current}`
}
