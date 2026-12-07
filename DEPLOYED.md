# Deployed record

**Live URL:** https://aamva-pdf417-studio.vercel.app

| Build | Commit | Change |
|---|---|---|
| 2026-12-07u | `a89e20d` | Organ donor moved into Physical description — it was 6 sections down and off-screen |
| 2026-12-07t | `9996ee4` | Organ donor (DDK) and veteran (DDL) controls restored in a new Indicators section; TOOL_GUIDE.md added |
| 2026-12-07s | `85ca266` | Jurisdiction version researched: evidence-backed auto value, v01/v02 field-absent handling, Decode tab reads the real value off a scanned card |
| 2026-12-07r | `e0de071` | Columns and error-correction inputs removed — layout auto-fits the AAMVA symbol area, ECC pinned at the recommended 5 |
| 2026-12-07q | `df4ec1c` | Jurisdiction version auto-generates per state, with its basis shown; `/api/jurisdiction-version` added |
| 2026-12-07p | `ebbd15e` | Code 128 tab: everything below the symbol removed (codeword trace, check-character working, card-back layout preview, ISO/IEC 15417 table, reference footer note) |
| 2026-12-07o | `91b04e7` | Code 128 renders bars only — HRI text removed by default |
| 2026-12-07n | `ccaddd5` | Code 128 is the starting tab; independent white/transparent per barcode |
| 2026-12-07m | `bd9c4c7` | Symbols panel is PDF417-only |
| 2026-12-07l | `451217d` | Code 128 download moved into its own tab |
| 2026-12-07k | `45db309` | Download buttons directly under each symbol |
| 2026-12-07j | `ff8935a` | Jurisdiction subfile holds only the DD number (DCF) |
| 2026-12-07i | `50d712a` | Hair colour + weight added |
| 2026-12-07h | `4cc6840` | Flags section removed; DDA fixed to F |

**Hosting:** project `prj_SJECmXbCQ9Lla0G07jk9NQr6kxVJ`, team `ciciodean`.
Deploys are triggered by pushing to `main` (Git integration). `vercel.json` routes
every request to `api/index.py`, which serves the Flask app.

**Runtime file list that matters:** `api/index.py`, `app.py`, `aamva_core.py`,
`code128_core.py`, `fonts.py`, `requirements.txt` (must keep `numpy`), `assets/fonts/`.

**Verified after 2026-12-07p:** 72/72 jurisdictions encode+decode+match; `/`,
`/healthz`, `/reference/iin`, `/reference/code128`, `/api/iin.csv` all 200; Code 128
PNG 484×193 RGB; PDF417 1004×336; Code 128 reference tab still carries the technical
material, including its ISO/IEC 15417 discussion.
