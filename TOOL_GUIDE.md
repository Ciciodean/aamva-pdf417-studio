# AAMVA PDF417 Studio — Complete Tool Documentation

**Live:** https://aamva-pdf417-studio.vercel.app
**Repository:** https://github.com/Ciciodean/aamva-pdf417-studio
**Build:** `2026-12-07t`

A generator and inspector for the two machine-readable symbols printed on
North American driver licences and ID cards: the mandatory **PDF417** 2D
barcode and an optional **Code 128** 1D symbol. It builds spec-compliant
payloads for all 72 AAMVA-registered jurisdictions, renders them as PNG,
reads them back, and explains every field it writes.

> **What this tool is for:** producing test data for barcode scanners and
> parsers, and learning how the AAMVA format is actually put together.
> **What it is not:** it does not issue, authenticate, or verify a
> credential. A barcode that decodes cleanly proves the bytes are
> well-formed. It proves nothing about whether a card is genuine.

---

## Contents

1. [Quick start](#1-quick-start)
2. [The file map](#2-the-file-map)
3. [What each file does](#3-what-each-file-does)
4. [The web interface, tab by tab](#4-the-web-interface-tab-by-tab)
5. [Every data element the tool handles](#5-every-data-element-the-tool-handles)
6. [The AAMVA payload format](#6-the-aamva-payload-format)
7. [The HTTP API](#7-the-http-api)
8. [The command line](#8-the-command-line)
9. [Deployment](#9-deployment)
10. [Glossary](#10-glossary)

---

## 1. Quick start

### Run it locally

```bash
cd aamva_pdf417_studio
pip install -r requirements.txt
python app.py
# open http://127.0.0.1:5000
```

### Generate from the command line

```bash
python cli.py generate --jurisdiction VA --out va.png
python cli.py generate --jurisdiction ON --version 10 --out ontario.png
python cli.py batch --outdir fixtures        # all 72 jurisdictions
python cli.py code128 --layout daq --out c128.png
python cli.py parse --image va.png
```

---

## 2. The file map

```
aamva_pdf417_studio/
├── app.py                  Flask web application — routes and HTTP API
├── aamva_core.py           The engine: jurisdictions, payload build/parse, PDF417
├── code128_core.py         The Code 128 engine (ISO/IEC 15417), independent
├── fonts.py                Font loader for SPECIMEN labelling
├── cli.py                  Command-line front end over aamva_core
├── templates/
│   └── index.html          The entire single-page interface
├── api/
│   └── index.py            Vercel serverless entry point
├── assets/fonts/
│   ├── DejaVuSans.ttf
│   └── DejaVuSans-Bold.ttf
├── samples/                Pre-rendered example PNGs
├── requirements.txt        Runtime dependencies
├── vercel.json             Vercel build and routing config
├── Procfile, render.yaml, wsgi.py    Alternate (Render) deployment
├── DEPLOYED.md             Deploy history with commit hashes
├── TOOL_GUIDE.md           This document
├── README.md               Short project summary
├── Code128_Research_Report.html     Code 128 research, served in-app
└── IIN_Research_Report.html         Jurisdiction research, served in-app
```

---

## 3. What each file does

### `aamva_core.py` — the engine

The heart of the tool. Everything that decides *what bytes go into the
barcode* lives here.

| Part | What it stands for |
|---|---|
| `JURISDICTIONS` | The register of all 72 issuing authorities: IIN, name, two-letter code, country, default AAMVA version. |
| `_j()` | Registers one jurisdiction. Handles the Newfoundland quirk (internal code `NL`, but DAJ value `NF`). |
| `IIN_TO_CODE` | Reverse lookup, IIN → jurisdiction, used when parsing. |
| `auto_jurisdiction_version()` | Derives the jurisdiction-version byte and explains its evidence. |
| `LABELS` | Human-readable name for every three-letter data element. This is what turns `DDK` into "Organ donor". |
| `CANONICAL_ORDER` | The order elements are written in, mirroring AAMVA's Annex D example. |
| `normalize_fields()` | Cleans, validates and formats raw form input. Dates, postal codes, heights, names, truncation flags. Returns warnings rather than silently changing data. |
| `build_payload()` | Assembles the full string: header, subfile designators, data elements. |
| `parse_payload()` | The reverse — reads a string back into header, subfiles and labelled fields. Version-aware. |
| `symbol_width_mm()` | PDF417 width maths: `((columns + 4) × 17 + 2) × X`. |
| `fit_columns()` | Chooses the layout that fills the AAMVA symbol area. |
| `symbol_area_report()` | Reports the chosen size against the standard's limits. |
| `render_png()` | Draws the PDF417 symbol, optionally on transparency. |
| `verify_roundtrip()` | Decodes the rendered image to prove it is readable. |
| `build_code128_data()` | Picks the string that goes into the Code 128 symbol, per layout. |
| `render_code128()` | Draws the 1D symbol. |
| `code128_geometry()` | Reports widths, module count, quiet zones, card fit. |
| `render_card_back()` | Composites both symbols onto one card-back image. |

### `code128_core.py` — the Code 128 engine

Deliberately independent of `aamva_core`, so Code 128 can be understood and
tested on its own terms.

| Part | What it stands for |
|---|---|
| `PATTERNS` | The 107 pattern table entries of ISO/IEC 15417 — 106 eleven-module symbols plus the 13-module Stop. Indexed by value: Start A = 103, Start B = 104, Start C = 105, Stop = 106. |
| `encode_code128()` | Encodes a string, choosing Code Sets A/B/C automatically. |
| `render_symbol()` | Draws bars. Optionally with the human-readable string beneath. |
| `geometry()` | Width at a given module size, quiet zone, whether it fits a card. |
| `check_character_summary()` | The mod-103 check digit and how it was computed. |
| `self_test()` | Internal consistency check — every symbol round-trips. |
| `build_gs1()` / `parse_gs1()` | GS1-128 support: Application Identifiers, check digits. |
| `validate_gtin()` / `gtin_check_digit()` | GTIN-13/14 validation. |

**The check digit rule:** `(start_value + Σ valueᵢ × positionᵢ) mod 103`.
**Symbol width:** `11 × (C + 2) + 2` modules, where C is the codeword count.

### `app.py` — the web application

Flask routes, request validation, and response shaping. Two responsibilities:
serve the interface, and expose the HTTP API. Every route is listed in
[section 7](#7-the-http-api).

The one piece of state that matters is `BUILD_STAMP`, a string like
`2026-12-07t`. It is rendered into the page footer so you can confirm which
deployment you are looking at. Every deploy bumps it.

### `templates/index.html` — the interface

One file holding the whole single-page app: CSS, markup and JavaScript.
Jinja injects three data structures at render time:

- `JURIS` — the jurisdiction list
- `SAMPLE` — the sample persona
- `IIN_REGISTER` — the full register for the searchable table
- `JVER_MAP` — the derived jurisdiction-version values

All symbol rendering happens **server-side**. The browser only asks for PNGs
and draws the returned base64 images.

### `fonts.py`

Loads DejaVu Sans from `assets/fonts/`. Only used for the optional SPECIMEN
band — the tool must render the same text on a machine with no system fonts,
which is exactly what a serverless function is.

### `api/index.py`

Twelve lines of glue. Vercel's Python runtime looks for a WSGI callable named
`app` inside `api/`. This imports the real application and re-exports it, so
the identical routes serve local development and production.

### `cli.py`

Four subcommands over `aamva_core`: `generate`, `batch`, `code128`, `parse`.
Useful for building test corpora without touching the browser.

---

## 4. The web interface, tab by tab

### Code 128 *(opens first)*

The 1D symbol on its own tab.

- **Content layout** — what goes into the symbol:
  - `DAQ` — licence / ID number
  - `DCK` — inventory control number
  - `daq_dcf` — licence number plus discriminator
  - `custom` — any string up to 48 printable ASCII characters
- **Start character** — Auto (recommended), or force A, B, C.
- **Module width / bar height** — physical size in millimetres.
- **The symbol itself**, with a download button directly beneath.
- **Background** — White or Transparent, chosen independently of the PDF417.
- **Live stats** — content, encoding set, check value, geometry.

The bars only. No human-readable string is printed under the symbol; AAMVA
mandates PDF417 alone, so a 1D symbol's content is a jurisdiction decision.

### Payload

The document itself.

| Control | Element | Notes |
|---|---|---|
| Country | — | USA or Canada. Drives date order, units and postal format. |
| Jurisdiction | — | All 72 authorities, each with its IIN. |
| Document type | — | DL or ID. |
| AAMVA version | — | 09, 10 or 11. |
| **Jurisdiction ver.** | header | Auto-fills per state. Overridable. |
| Names | DCS, DAC, DAD | Family, given, middle. |
| Dates | DBB, DBD, DBA | Birth, issue, expiry. |
| Physical | DBC, DAU, DAY, **DDK**, DAZ, DAW | Sex, height, eyes, **organ donor**, hair, weight. |
| Address | DAG, DAI, DAJ, DAK | Street, city, state, postal. |
| Driving privileges | DCA, DCB, DCD | Class, restrictions, endorsements. |
| v11 only | DDM, DDN, DDO, DDP | CDL, non-domiciled, enhanced, permit. |
| Indicators | DDA, DDD, **DDL** | REAL ID, limited duration, **veteran**. |
| Jurisdiction subfile | DCF | The document discriminator. |

**Where organ donor lives:** in the **Physical description** section, alongside sex,
height, eyes, hair and weight — it is a fact about the cardholder, and it is
visible near the top of the form rather than buried below the driving
privileges. Veteran (`DDL`) sits in **Indicators** beside the document flags.

**Auto-calculated:** `DDJ` (under-21 date) when the checkbox is on.
**Always sent for USA:** `DDA` = `F`, because Annex D marks it mandatory for
DHS-compliant cards.

### Field table

Every element in the current payload, with its code, human name and value.

### Decode / verify

Paste a raw payload, or upload an image of a barcode.

- Parses the header and every element.
- Labels each field.
- **Reports the jurisdiction version actually in the card** and offers to
  carry it into the generator — the only authoritative source for that field.
- Round-trip status: does the decoded text match what was encoded?

### Jurisdiction IINs

The full register of 72 authorities, searchable. 57 US, 13 Canadian, 2
Mexican. Each row shows IIN, jurisdiction, internal code, DAJ value and
country. Click a row to load it into the generator.

### Code 128 reference

The technical material behind the 1D symbol: symbology structure, code sets,
check digit arithmetic, GS1-128, and the research report.

### Spec notes

Version differences, header layout, and the constraints the tool enforces.

---

## 5. Every data element the tool handles

### The header (not elements, but worth knowing)

| Bytes | Field | Meaning |
|---|---|---|
| 1 | `@` | Compliance indicator |
| 2 | `\n` | Data element separator |
| 3 | `\x1e` | Record separator |
| 4 | `\r` | Segment terminator |
| 5–9 | `ANSI ` | File type, with trailing space |
| 10–15 | IIN | Six-digit issuer identification number |
| 16–17 | version | AAMVA version: 09, 10 or 11 |
| 18–19 | jver | Jurisdiction version, 00–99 |
| 20–21 | entries | Number of subfiles |

Total: **21 bytes** for v03 onward. **19 bytes** for v01/v02, which have no
jurisdiction-version field.

### Personal

| Code | Name | Format |
|---|---|---|
| `DCS` | Family name | Up to 40 characters |
| `DAC` | First name | Up to 40 characters |
| `DAD` | Middle name(s) | Up to 40 characters |
| `DCT` | Given name (legacy) | Pre-version-2 cards |
| `DAB` | Family name (legacy) | Pre-version-2 cards |
| `DCU` | Name suffix | JR, SR, 1ST–9TH |

### Dates

| Code | Name | Format |
|---|---|---|
| `DBB` | Date of birth | MMDDCCYY (US) / CCYYMMDD (CA, MX) |
| `DBD` | Issue date | Same |
| `DBA` | Expiration date | Same |
| `DDB` | Card revision date | Same |
| `DDH` | Under 18 until | Same |
| `DDI` | Under 19 until | Same |
| `DDJ` | Under 21 until | Same |

### Physical description

| Code | Name | Values |
|---|---|---|
| `DBC` | Sex | M, F, X |
| `DAU` | Height | `068 in` / `173 cm` |
| `DAW` | Weight (lb) | Integer |
| `DAX` | Weight (kg) | Integer |
| `DAY` | Eye colour | BRO BLU GRN HAZ GRY BLK PNK MAR DIC UNK |
| `DAZ` | Hair colour | BRO BLK BLN GRY RED SDY WHI BLD UNK |
| `DCE` | Weight range | 0–9, legacy |
| `DCI` | Place of birth | Free text |

### Address

| Code | Name | Notes |
|---|---|---|
| `DAG` | Street | |
| `DAH` | Street line 2 | Optional |
| `DAI` | City | |
| `DAJ` | Jurisdiction code | Two letters. `NF` for Newfoundland. |
| `DAK` | Postal code | ZIP zero-filled to 9 digits, or `A1A 1A1` |
| `DCG` | Country | USA / CAN / MEX |

### Document

| Code | Name | Notes |
|---|---|---|
| `DAQ` | Customer ID / licence number | |
| `DCF` | Document discriminator | Often the issuer's internal ID |
| `DCK` | Inventory control number | |
| `DCA` | Vehicle class | Jurisdiction-specific |
| `DCB` | Restrictions | Jurisdiction-specific |
| `DCD` | Endorsements | Jurisdiction-specific |
| `DCJ` | Audit information | |

### Status flags

| Code | Name | Values |
|---|---|---|
| `DDA` | REAL ID compliance | `F` compliant, `N` not |
| `DDD` | Limited duration | `1` yes, absent |
| **`DDK`** | **Organ donor** | **`1` yes, or absent** |
| **`DDL`** | **Veteran** | **`1` yes, or absent** |
| `DDM` | CDL indicator | v11, `1` |
| `DDN` | Non-domiciled CDL | v11, requires DDM |
| `DDO` | Enhanced credential | v11, `1` |
| `DDP` | Permit indicator | v11, `1` |

**On DDK and DDL:** Annex D defines both as *either absent or `1`*. Absent
does not mean "no" — it means the issuing authority's system of record did
not flag the holder. The standard's own footnote says so explicitly, because
a person may be an organ donor and simply never have told the DMV. The tool
therefore has `absent — not stated` as its default, never `no`.

### Truncation flags

| Code | Name |
|---|---|
| `DDE` | Family name truncated |
| `DDF` | First name truncated |
| `DDG` | Middle name truncated |

Values: `T` truncated, `N` not truncated, `U` unknown.

---

## 6. The AAMVA payload format

### The string

```
@\n\x1e\rANSI 636000110002DL00410278ZV03190008DLDAQT64235789\nDCSSAMPLE\n…
```

Read in pieces:

| Piece | Meaning |
|---|---|
| `@` | Compliance indicator — always this character |
| `\n\x1e\r` | Three separators the format requires |
| `ANSI ` | File type identifier |
| `636000` | IIN — Virginia |
| `11` | AAMVA version — the 2025 standard |
| `00` | Jurisdiction version |
| `02` | Two subfiles follow |
| `DL00410278` | First subfile: type DL, offset 41, length 278 |
| `ZV03190008` | Second subfile: type ZV, offset 319, length 8 |
| `DLDAQ…` | The subfile contents, element by element |

### How a subfile designator works

Ten characters: two for the type, four for the offset, four for the length.

- **Type** is `DL` (licence) or `ID` (identification card), or `Z` + the
  first letter of the jurisdiction's name for its own subfile (`ZV` for
  Virginia, `ZC` for California).
- **Offset** is the byte position of the subfile, counted from the very first
  character `@`. With one subfile that is `21 + 10 = 31`.
- **Length** is the byte count, and it *includes* the two-character type and
  the trailing `\r`.

Off-by-one errors here produce a payload that looks plausible and decodes to
nothing. This is why the tool verifies every render by decoding it again.

### Which symbols, and why

AAMVA **mandates PDF417 only** (Annex D). Code 128 appears on some cards as a
jurisdiction's own choice, so this tool offers it as a second, independent
symbol whose content is configurable.

### Error correction and size

- **ECC:** minimum 3, recommended 5. The tool uses 5 and does not expose it
  as a control.
- **Maximum symbol:** 75.565 mm wide × 38.1 mm high.
- **Layout:** chosen automatically to fill that area — for a typical payload,
  13 columns and 19 rows.

---

## 7. The HTTP API

All endpoints return JSON. Base URL is the site root.

### `GET /healthz`

Liveness check, jurisdiction count, and font resolution.

```json
{
  "ok": true,
  "service": "aamva-pdf417-studio",
  "platform": "local",
  "jurisdictions": 72,
  "fonts": {"bundled_present": true, "regular_path": "…/DejaVuSans.ttf",
            "bold_path": "…/DejaVuSans-Bold.ttf"}
}
```

### `GET /api/jurisdiction-version?jurisdiction=VA&version=11`

The derived jurisdiction version, with its evidence.

```json
{
  "value": "00",
  "field_present": true,
  "confidence": "observed",
  "reason": "00 is what every published post-2005 card carries…",
  "source": "AAMVA Annex D worked example + published card scans"
}
```

`field_present` is `false` for v01/v02, where the field does not exist.

### `POST /api/build`

The main endpoint. Builds the payload and renders both symbols.

**Request:**

```json
{
  "profile": "DL",
  "jurisdiction": "VA",
  "version": "10",
  "jurisdiction_version": "00",
  "fields": { "DCS": "SAMPLE", "DAC": "ANNE", "DAQ": "T64235789", "…": "…" },
  "ztype": "ZV",
  "zfields": { "ZVA": "01" },
  "bg_pdf417": "white",
  "bg_code128": "transparent",
  "c128_layout": "daq"
}
```

**Response keys:** `ok`, `payload`, `payload_pretty`, `header`, `bytes`,
`png`, `code128`, `card_back_png`, `decoded_ok`, `decoded_matches`,
`iso`, `country`, `estimate`, `warnings`, `background`.

There is no top-level `jurisdiction` key — the jurisdiction comes back inside
`header`. `estimate` contains `columns`, `auto_columns`, `ecl`,
`width_mm_at_x025` and an `area` block with `rows`, `width_mm`, `height_mm`
and a `fits` boolean against the standard's limits.

`png` and `code128.png` are base64-encoded PNG bytes.

**Optional overrides** — the UI never sends these; they exist for API callers:
`columns` (default: auto-fit), `security_level` (clamped to 3–8),
`c128_write_text` (default `false`).

**Errors:** `400` with `{"ok": false, "errors": [...]}` for bad input,
`500` if rendering fails.

### `POST /api/code128`

Renders Code 128 alone, with full instrumentation. Note that the content is
derived from **fields**, not passed as a string.

**Request:**

```json
{
  "fields": { "DAQ": "T64235789" },
  "layout": "daq",
  "custom": null,
  "module_width": 0.33,
  "module_height": 15.0,
  "start_set": "auto",
  "bg_code128": "white",
  "write_text": false
}
```

`layout` is one of `daq`, `dck`, `daq_dcf`, `custom`. For `custom`, pass the
string in `custom` rather than `fields`.

**Response keys:** `ok`, `data`, `hri`, `hri_label`, `codewords`, `check`,
`sets_used`, `start_set`, `geometry`, `png`, `decoded_value`,
`decoded_format`, `decoded_ok`, `matches`, `is_gs1`, `gs1_parsed`, `notes`,
`warnings`.

`png` is base64. `check` holds the mod-103 check value and its arithmetic.
`decoded_value` is what a real decoder read back from the rendered image,
and `matches` says whether it equals the input — a self-verifying render.

### `POST /api/parse`

Reads a payload back.

Request: `{"payload": "@\n\u001e\rANSI 636000…"}`

Response: `{"ok": true, "parsed": {"header": {…}, "subfiles": […],
"fields": [{id, label, raw, value}, …], "derived": {…}, "byte_length": N}}`

### `POST /api/decode-image`

Upload a PNG of a barcode as multipart form data, field name `image`.

### `POST /api/card-back`

Composites both symbols onto one card-back image.

### `GET /api/iin.csv`

Downloads the jurisdiction register as CSV. Columns: `iin`, `jurisdiction`,
`internal_code`, `daj_encoded`, `country`, `default_aamva_version`.

### `GET /reference/iin` · `GET /reference/code128`

Serve the two research reports as HTML inside the app.

---

## 8. The command line

```
python cli.py generate    Build one payload, optionally as a PNG
python cli.py batch       Fixtures for every jurisdiction
python cli.py code128     Render a Code 128 symbol
python cli.py parse       Decode a payload or an image
```

```bash
# One jurisdiction, default sample persona
python cli.py generate --jurisdiction VA --out va.png

# Canada — the country comes from the jurisdiction itself
python cli.py generate --jurisdiction ON --out on.png

# Set individual elements (repeatable) and the AAMVA version
python cli.py generate --jurisdiction VA --version 11 \
    --field DCS=OKONKWO --field DDK=1 --out va11.png

# Jurisdiction-specific subfile
python cli.py generate --jurisdiction VA --ztype ZV --zfield ZVA=01 --out va_zv.png

# A fixed layout instead of the automatic one
python cli.py generate --jurisdiction VA --columns 10 --out va10.png

# The whole register
python cli.py batch --outdir fixtures

# Read a card back
python cli.py parse --image va.png
python cli.py parse payload.txt --json
```

| Flag | Meaning |
|---|---|
| `--jurisdiction` | Required. `VA`, `CA`, `ON`, `QC`, … |
| `--profile` | `DL` or `ID` |
| `--version` | `09`, `10` or `11` |
| `--jurisdiction-version` | Two digits, default `00` |
| `--field ID=VALUE` | Set any element, repeatable |
| `--ztype` / `--zfield` | Build a jurisdiction subfile |
| `--auto-under21` | Derive `DDJ` from the date of birth |
| `--out` / `--outdir` / `--txt` | PNG path / batch output dir / raw payload |
| `--columns` | Default automatic; pass a number to pin it |
| `--ecl` | Error correction, default 5 |
| `--c128-layout` / `--c128-custom` | Code 128 content |

`--columns` defaults to automatic. `--ecl` defaults to 5.

---

## 9. Deployment

### Production: Vercel

Pushing to `main` triggers a deploy through the Git integration.
`vercel.json` routes every request to `api/index.py`.

```bash
git add -A && git commit -m "…"
git push origin main
# then confirm the footer says the new build stamp
```

### Requirements that matter

`requirements.txt` must keep **`numpy`**. The transparent-background path
imports it. Without it the app runs locally and returns 500 in production —
a failure mode that has happened once already.

### Alternative: Render

`render.yaml`, `Procfile` and `wsgi.py` are kept for a Render deployment.
Set the start command to `gunicorn wsgi:app`.

### Verifying a deploy

1. Open the site, read the build stamp in the footer.
2. `curl https://…/healthz` — expect 72 jurisdictions.
3. Build one card and confirm `decoded_ok` and `matches` are both true.

---

## 10. Glossary

| Term | Meaning |
|---|---|
| **AAMVA** | American Association of Motor Vehicle Administrators. Publishes the DL/ID Card Design Standard. |
| **Annex D** | The part of that standard defining the mandatory PDF417 barcode. |
| **PDF417** | A stacked 2D symbology. `PDF` = Portable Data File, `417` = 4 bars and 4 spaces, 17 modules per codeword. |
| **Code 128** | A compact 1D symbology defined by ISO/IEC 15417, capable of encoding all 128 ASCII characters. |
| **IIN** | Issuer Identification Number. Six digits identifying the authority that issued the card. |
| **DAJ** | The data element holding the jurisdiction code — often but not always the same as the issuer. |
| **Subfile** | A block of elements within the payload, e.g. `DL` or `ZV`. |
| **Designator** | The ten-character header describing a subfile: type, offset, length. |
| **Codeword** | The unit a PDF417 or Code 128 symbol is built from. |
| **ECC** | Error correction level. AAMVA requires at least 3, recommends 5. |
| **X dimension** | The width of one module. The standard's range is 0.170–0.380 mm (0.0066″–0.015″). |
| **Quiet zone** | The blank margin either side of a symbol that scanners need. |
| **HRI** | Human-readable interpretation — the text printed under a barcode. |
| **GS1-128** | Code 128 with FNC1 immediately after the start character, for Application Identifiers. |
| **DAW / DAX** | Weight in pounds / kilograms. The country decides which is used. |
| **DDK / DDL** | Organ donor / veteran indicator. Absent or `1`. |
| **DCF** | Document discriminator. |
| **REAL ID** | The US federal credential standard. `DDA` carries `F` when compliant. |

---

## Limits and honest caveats

- **Nothing here authenticates a document.** The AAMVA format is plain text
  with no signature. Any program that knows the layout can write a barcode
  that decodes perfectly.
- **The jurisdiction version cannot be looked up.** No register exists. The
  tool shows its evidence and lets a real scan settle it.
- **Sample data in the interface is synthetic.** Names, numbers and addresses
  are invented for testing.
- **72 jurisdictions, 3 versions, 2 profile types** are covered. Older cards
  on the pre-2005 layout parse but are not generated.
- **Scanner behaviour varies.** A symbol that decodes in this tool's verifier
  may still behave differently on a specific scanner or under a security
  laminate — which is precisely why the tool verifies every render rather
  than assuming.

---

*Documentation for build `2026-12-07t`. When the tool changes, update this
file with it.*
