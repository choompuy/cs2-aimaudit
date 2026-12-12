# Migration phase 1 — React RU/EN interface copy (0111.3)

The React migration now uses the existing translation catalog across the main workflows instead of leaving most of the new interface English-only.

- Match tabs, match overview, shooting, duels, utility, radar controls, event tables and result labels use the selected RU/EN language.
- Dashboard and Match filter controls translate periods, sides, maps, weapons, classes, duel types, date ranges and distance bounds.
- Matches translates Steam/library actions, result states, demo states, table labels and local-import feedback.
- Settings translates account fields, storage, analysis defaults, Steam helper actions and privacy copy.
- Dashboard analysis modules translate their section headings, metrics, table labels and empty states.
- The selected language remains in the React query key and the URL-backed filter state is preserved when navigating from Dashboard insights into a module.

The existing `i18n/en.toml` and `i18n/ru.toml` catalogs remain the translation source. Unmapped third-party weapon labels and provider error strings can still fall back to their source text; this patch does not rewrite analytics or parser output.
