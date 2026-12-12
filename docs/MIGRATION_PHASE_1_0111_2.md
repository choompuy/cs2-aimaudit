# Migration phase 1 — Server-localized Dashboard insights (0111.2)

The React Dashboard now receives dynamic training prose from FastAPI in the selected RU/EN language.

- Insight and focus text use the same translation keys and formatting rules as the existing Streamlit Dashboard.
- Metric names, map names, weapon names, sides, distance bands, ratios, percentages, signed deltas and sample counts are formatted on the server.
- Raw insight structures remain language-neutral in the cached Dashboard bundle; localized text is added to the response, so switching language does not duplicate or invalidate analytics work.
- The Dashboard displays the focus of the week, supporting hints, low-sample warnings and links to the relevant analysis module. Filter state is retained when opening a module.
- Language is included in React Query keys and passed to both Dashboard bundle and module requests.

This preserves the existing `core.dashagg` insight selection and translation catalog. Remaining localization work is mostly static frontend copy and match-page event labels, not a new insight algorithm.
