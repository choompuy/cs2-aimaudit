# Migration phase 1 — Dashboard analysis modules (0107)

The React navigation now opens data-backed Dashboard modules rather than generic placeholders:

- Aim: trends, first-shot and aim-error breakdowns, lost-duel causes, weapon ladder, hit placement, speed accuracy, risk validation and aim bias.
- Duels: distance bands, duel types, loss causes, trade funnel and first-shot win rates.
- Utility: grenade/flash/damage totals and utility efficiency/isolation blocks.
- Impact: composite scores, KAST components, trade funnel, isolation and event timing.
- Maps: per-map match count and performance table.
- Progress: per-match Rating/KD/ADR/KAST/win-rate trends, match history, records, form, multikills and clutches.

All modules reuse the existing Dashboard bundle and `core.aggregate` / `core.dashagg` outputs. No analytics formula or cache format is changed. The pages use responsive SVG sparklines and data tables; advanced interactive chart parity, all per-block filters, and localized labels for every table heading remain follow-up work.
