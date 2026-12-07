# AAMVA PDF417 Studio

Generate and verify **AAMVA-conformant PDF417 barcode payloads** for U.S. and Canadian
driver's licences and ID cards — for scanner QA, parser unit tests, and training material.

Built against Annex D of the **AAMVA DL/ID Card Design Standard (June 2025)**, barcode
versions **09, 10 and 11**, with backward-compatible parsing of versions 02–10.

> **Test-data tool.** All defaults are synthetic. Barcodes are stamped
> `SPECIMEN — NOT A CREDENTIAL`. Using a fabricated ID as real identification is a
> criminal offence in the U.S. and Canada. This project is not affiliated with AAMVA,
> any DMV, ICBC, ServiceOntario, or any government.

---

## What it does

| Capability | Detail |
|---|---|
| **Generate PDF417** | Full header + subfile directory + `DL`/`ID` subfile + optional jurisdiction `Z*` subfile |
| **Generate Code 128** | Native ISO/IEC 15417 engine — AAMVA-derived layouts, GS1-128 with AI validation, or arbitrary strings; full codeword + checksum trace |
| **Both countries** | 69 jurisdictions: 50 states, D.C., 5 territories, 13 provinces/territories |
| **Country-correct encoding** | Date order (`MMDDCCYY` vs `CCYYMMDD`), height units (in/cm), postal format (ZIP+9 vs `A1A 1A1`) applied automatically from the jurisdiction |
| **Version awareness** | `DDM`/`DDN`/`DDO`/`DDP` only emitted on v11; legacy `DCT`/`DAB` understood on parse |
| **Validation** | Mandatory-field fill (`NONE`/`unavl`), name truncation flags (`T`/`N`), field length limits, date sanity checks |
| **Render** | ISO/IEC 15438 PDF417 and ISO/IEC 15417 Code 128, configurable dimensions |
| **Card-back preview** | Both symbols composed on an ISO/IEC 7810 ID-1 canvas (85.60 × 53.98 mm) for fit checking |
| **Verify** | Encodes → decodes with zxing-cpp and confirms the payload round-trips exactly |
| **Decode** | Paste a raw payload or upload a symbol image; auto-detects PDF417 vs Code 128 |

### One action → two barcodes

Every `generate` (CLI) and **Generate barcode** (UI) now produces **both** symbols
from the same card record:

| Output | Symbology | Content | Role |
|---|---|---|---|
| `…​.png` | **PDF417** (2D) | Full AAMVA payload | The mandated identity barcode (Annex D) |
| `…​_code128.png` | **Code 128** (1D) | DCK / DAQ / DCF per `--c128-layout` | Jurisdiction-defined support symbol |
| `…​_card_back.png` | **both composed** on one ID-1 (85.60 × 53.98 mm) canvas | — | Layout preview; both symbols still scan from it |

The API does the same in one call: `POST /api/build` returns `png` (PDF417),
`code128` (data, PNG, geometry, check character, round-trip result) and
`card_back_png` (both on a card). `POST /api/card-back` renders just the
composed canvas. Every generated symbol is decoded with zxing-cpp and compared
to its source before being returned.

### Code 128 — ISO/IEC 15417 (native implementation)

The Code 128 support is **not** delegated to a barcode library. `code128_core.py`
implements the symbology directly from ISO/IEC 15417 so every internal decision is
inspectable in the UI and CLI:

| Facet | Implementation |
|---|---|
| Pattern table | All **107 patterns** hard-coded; a self-test verifies each is 11 modules with even bar / odd space parity, and the stop is 13 modules |
| Code sets | A (ASCII 0–95), B (ASCII 32–127), C (digit pairs). Correct two-branch Set A value mapping — **not** raw ASCII |
| Code-set switching | Auto start selection; digit runs ≥ 4 switch to Set C; isolated mismatches use SHIFT where cheaper than a full switch |
| Check character | Weighted **modulo-103**, with the full term-by-term working exposed |
| FNC1 | GS1-128 mode (FNC1 immediately after start) + element-string separators |
| FNC4 | Automatic Latin-1 (ISO 8859-1) support for characters above ASCII 127 |
| GS1 grammar | AI validation, GTIN mod-10 check digit, fixed/variable-length separator logic, HRI generation and parsing |
| Verification | Every rendered symbol decoded with zxing-cpp and compared to the source |

**Three input modes in the UI:** derive from the AAMVA card record (DCK/DAQ/DCF
layouts), build a **GS1-128** element string with validated Application Identifiers,
or encode an arbitrary string.

**Instrumentation:** the UI shows every codeword in order (value, meaning, code set,
bar/space pattern, module count, parity check) and the complete mod-103 working with
the weighted-sum table. The CLI exposes the same via `--trace`.

```bash
# Reproduce the published worked example: check character 5
python3 cli.py code128 --data "Code128" --trace

# GS1-128: GTIN + expiry + lot + serial
python3 cli.py code128 --gs1 01=09501101530003 --gs1 17=271231 \
                       --gs1 10=L2609 --gs1 21=A7K29Q --out gs1.png

# Force a start character, custom X-dimension
python3 cli.py code128 --data "0059" --start C --module-width 0.25 --out c.png
```

#### Why AAMVA doesn't mandate it

Annex D requires **PDF417 only**. Where a Code 128 appears on a card its content is
jurisdiction-defined — most commonly the inventory control number (Florida's official
guide: *no personal information*), sometimes the licence number or document
discriminator. Code 128 cannot hold a name, address and dates in a card-sized area,
and it has **no error correction** — only detection — so a worn card loses data
outright. That is precisely why PDF417 was chosen for the identity payload.

**In-app reference:** the **Code 128 reference** tab carries the full technical
write-up — symbol structure, all three code sets with their value mappings, the
reserved values 96–102 table, the mod-103 algorithm with a worked example, FNC1–FNC4
semantics, GS1-128 with Application Identifiers, physical/print specifications, a
Code 128 vs PDF417 comparison, and the verification log. A standalone copy is
served at **`/reference/code128`** and saved as `Code128_Research_Report.html`.

### Tabs

| Tab | Purpose |
|---|---|
| Payload | The raw AAMVA string with control characters marked, plus copy/download |
| Field table | Every element in the generated record |
| Decode / verify | Paste a payload or upload a symbol image (PDF417 or Code 128) |
| Code 128 | Generator: AAMVA-derived · GS1-128 · custom; codeword trace + checksum working |
| **Jurisdiction IINs** | The full AAMVA register — 72 IINs, filterable, click *Use* to load one |
| Code 128 reference | The full ISO/IEC 15417 write-up, embedded |
| Spec notes | Conformance checklist for the PDF417 output |

## Issuer Identification Numbers (IIN)

Every AAMVA-compliant card encodes a six-digit **IIN** in the barcode header
(bytes 10–15, immediately after `ANSI `). It identifies the issuing authority.

The tool implements the **complete AAMVA register: 72 jurisdictions** — 57 United
States (50 states, DC, 5 territories, State Dept.), 13 Canadian, 2 Mexican.
Verify with:

```bash
python3 -c "import aamva_core as c; print(len(c.JURISDICTIONS))"   # 72
```

| Block | Range | Covers |
|---|---|---|
| `6044xx` | 604426–604434 | PE, AS, QC, YT, MP, PR, AB, NU, NT |
| `6360xx` | 636000–636062 | 50 states, DC, 3 territories, 9 provinces, 2 Mexican states, State Dept. |

There is **no arithmetic relationship** between a jurisdiction and its IIN — it
must be looked up. Three edge cases are handled explicitly:

- **Newfoundland** — AAMVA registers the abbreviation as `NF`, not the modern
  postal `NL`. The internal key is `NL`; the value encoded in `DAJ` is `NF`.
- **State Dept. (`636027`)** — has an IIN but no two-letter jurisdiction code, so
  `DAJ` is empty. Do not assume `len(DAJ) == 2`.
- **Mexico (`636056` Coahuila, `636057` Hidalgo)** — encoded with `DCG=MEX` and
  `CCYYMMDD` dates, matching Canadian date order.

In the app, open the **Jurisdiction IINs** tab to browse, search or filter the
register and load any jurisdiction into the generator. A standalone research
report is served at **`/reference/iin`** (and saved as `IIN_Research_Report.html`);
the machine-readable register is at **`/api/iin.csv`**.

> An IIN identifies the issuing authority a payload *claims*. The barcode is
> unencrypted plaintext with no signature in most jurisdictions, so a valid IIN
> is not proof the document is genuine. The useful signal is a **mismatch** — an
> IIN that disagrees with the jurisdiction elsewhere on the card.

## Deploying to Render

The app is container-ready: it writes nothing to disk (all images are built in
memory and streamed from `BytesIO`), binds `0.0.0.0:$PORT`, and ships a
`wsgi.py` entry point for gunicorn.

### One-time setup

1. Push this directory to a GitHub repository.
2. In the Render dashboard choose **New → Blueprint** and point it at the repo.
   `render.yaml` supplies the build command, start command and health check.
3. Or choose **New → Web Service** and set the fields manually:

| Field | Value |
|---|---|
| Runtime | Python 3 |
| Build command | `pip install -r requirements.txt` |
| Start command | `gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 120` |
| Health check path | `/healthz` |

`PYTHON_VERSION` is pinned to `3.12.7` in `render.yaml`. Leave it unset to let
Render pick its current default.

### Why one worker, four threads

`zxing-cpp` barcode decoding releases the GIL, and rendering is dominated by
Pillow C calls, so threads do the work here. A single worker also keeps memory
inside the free plan's 512 MB — each worker imports zxing-cpp, Pillow and the
pattern tables. Scale `--workers` only after watching actual memory.

### Local production smoke test

```bash
pip install -r requirements.txt
gunicorn wsgi:app --bind 0.0.0.0:8000 --workers 1 --threads 4
curl -s localhost:8000/healthz     # {"ok":true,"jurisdictions":72,...}
```

### Free-plan caveat

Render's free instance **spins down after 15 minutes of inactivity**, so the
first request after a quiet period takes 30–60 seconds to wake. That is the
platform, not the app. The paid plans keep it warm.

### Files involved

| File | Purpose |
|---|---|
| `wsgi.py` | Gunicorn entry point (`wsgi:app`) |
| `render.yaml` | Blueprint: build, start, health check, env vars |
| `requirements.txt` | Pinned runtime deps, gunicorn included |
| `Procfile` | Fallback for platforms that read it |
| `/healthz` | Health endpoint reporting register size |

## Quick start

```bash
pip install -r requirements.txt

# Web UI  →  http://localhost:5000
python3 app.py

# CLI
python3 cli.py generate --jurisdiction VA --out va.png
python3 cli.py parse payload.txt
```

### CLI examples

```bash
# U.S. driver's licence, 2025 standard
python3 cli.py generate --jurisdiction VA --version 11 \
    --field DBB=2006-06-06 --field DBD=2022-06-06 --field DBA=2027-06-06 \
    --field DAU=68 --field DAK=23269 --out va_v11.png

# Canadian licence — dates, units and postal code adapt automatically
python3 cli.py generate --jurisdiction ON \
    --field DCS=DOE --field DAC=JOHN --field DBB=1990-05-15 \
    --field DAU=181 --field 'DAK=M5V 2T6' --out on_v10.png

# 2025 CDL with a jurisdiction subfile
python3 cli.py generate --jurisdiction TX --version 11 \
    --field DDM=1 --field DCA=A --zfield ZTA=01 --out tx_cdl.png

# Decode a payload or a symbol image
python3 cli.py parse payload.txt --json
python3 cli.py parse --image symbol.png

# Code 128 support symbol — inventory control number (Florida-style)
python3 cli.py code128 --jurisdiction FL --field DCK=123456789 --out fl_1d.png

# Code 128 carrying the licence number, custom X-dimension
python3 cli.py code128 --layout daq --jurisdiction ON \
    --field 'DAK=M5V 2T6' --module-width 0.25 --out on_1d.png

# Arbitrary content
python3 cli.py code128 --data "CUSTOM-12345" --out custom_1d.png

# 138 fixtures: every jurisdiction × v10/v11, plus manifest.json
python3 cli.py batch --outdir fixtures --versions 10 11
```

### Python API

```python
import aamva_core as core

res = core.build_payload(
    profile="DL",
    jurisdiction="QC",
    fields={
        "DCS": "TREMBLAY", "DAC": "MARIE", "DBB": "1988-11-02",
        "DAU": "172", "DAK": "G1R 4S9", "DAI": "QUEBEC",
        "DAQ": "T123456789", "DCF": "TESTDCF0001",
        "DCA": "5", "DCB": "NONE", "DCD": "NONE",
        "DBA": "2029-11-02", "DBD": "2024-11-02",
        "DBC": "F", "DAY": "BRO", "DAG": "1 RUE TEST",
    },
)
print(res["payload"])          # '@\n\x1e\rANSI 604428100001DL...'
core.render_png(res["payload"], label="SPECIMEN").save("qc.png")

# Code 128 derived from the same record
d128 = core.build_code128_data(res["fields"], layout="dck")
print(d128["data"])        # '123456789'
core.render_code128(d128["data"], label="SPECIMEN").save("qc_1d.png")

# Combined card-back layout preview
core.render_card_back(res["payload"], d128["data"]).save("cardback.png")
```

---

## Files

```
aamva_pdf417_studio/
├── aamva_core.py          # PDF417 builder/parser + Code 128 render helpers
├── code128_core.py        # Code 128 engine: patterns, code sets, mod-103, GS1
├── Code128_Research_Report.html
├── app.py                 # Flask web app
├── cli.py                 # command-line interface
├── templates/index.html   # single-page UI
├── requirements.txt
├── samples/               # pre-rendered specimens
└── fixtures/              # generated batch output (gitignored)
```

---

## Payload structure it produces

```
@ LF RS CR                    ← compliance indicator + 3 separators
ANSI 636000 11 00 02          ← file type · IIN · AAMVA ver · juris ver · subfiles
DL00410278 ZV03190008         ← designator · offset · length  (per subfile)
DLDAQT64235789 LF DCS SAMPLE  ← subfile data: 3-letter ID + value, LF-separated
... CR                        ← subfile terminated by CR
ZVA01 CR                      ← jurisdiction subfile
```

Offsets are computed from the **total designator length**, so adding a `Z*` subfile
automatically shifts the first data offset from `0021` to `0031` (or `0041` for two
subfiles) — the arithmetic that most hand-rolled generators get wrong.

---

## Field reference

`../aamva_element_reference.csv` in the parent folder lists every element with its
requirement, card type, length and 2025 status. Within this app, `core.LABELS` and
`core.MAXLEN` hold the same information.

Key mandatory fields: `DCS` `DAC` `DAD` `DBB` `DBD` `DBA` `DBC` `DAY` `DAU` `DAG`
`DAI` `DAJ` `DAK` `DAQ` `DCF` `DCG` `DDE` `DDF` `DDG`, plus `DCA` `DCB` `DCD` on DLs.

---

## What it deliberately does NOT do

- No card artwork, photos, holograms, or templates — data layer only.
- No attempt to mimic a real person's credential; defaults are `SAMPLE`/`TESTVILLE`.
- No bypass of any verification service. The barcode carries no signature, so it was
  never an authenticity token to begin with — see §12 of the research report.

---

## Known limits

- **Structural conformance, not print grading.** Grade 2.5/6/660 must be verified on
  the final printed card with a proper verifier.
- **Symbol sizing**: PDF417 X-dimension must be 0.170–0.380 mm and the symbol ≤ 75.6 ×
  38.1 mm for card placement. Tune `--columns` and `--ecl` to fit your substrate.
- **`00`/`01` versions** are not generated (only parsed); the header layout differs.
- Jurisdiction `Z*` subfile contents are issuer-defined and cannot be validated here.
- **Code 128 has no AAMVA specification.** The layouts offered are informed by
  published issuer guidance (notably Florida's) but are not authoritative for any
  particular jurisdiction — always confirm against the issuer's own documentation.
