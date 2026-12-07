# Pending deploys — local 2026-12-07h vs live 2026-12-07d

**Local build:** `2026-12-07h`
**Live build:** `2026-12-07d`
**Blocker:** Vercel token revoked → `403 invalidToken`. GitHub token likewise.
The code is done and verified; only the push is missing.

---

## Queued fixes

### 1. Jurisdiction version validation
Header byte 8 is a fixed 2-byte field. It was passed through `zfill(2)`, which
pads but never validates or truncates:

| Input | Old header | Now |
|---|---|---|
| `7` | `...100701` ✅ | `07` |
| `abc` | `...10abc0` ❌ letters in a numeric field | HTTP 400 |
| `123` | `...101230` ❌ **shifts every subfile offset** | HTTP 400 |

Plus: digits-only input, `maxlength=2`, an explanation under the field.

### 2. SPECIMEN checkbox removed
- `<input id="specimen">` deleted
- `specimen` no longer sent by `build()` / `buildC128()`
- Header copy mentioning it removed
- Download renamed `aamva-specimen-payload.txt` → `aamva-payload.txt`
- Server-side `specimen=True` still works for API/CLI users (+58 px caption band)

### 3. Suffix (DCU) removed + form alignment fixed

**DCU removed** from the form, the collector array, and `SAMPLE_PERSONA`.

**Alignment root cause:** the left column is 430 px, so three-up labels wrap to
two lines. `label{margin:10px 0 4px}` meant a wrapped label pushed its own input
down while its neighbour stayed up:

```css
/* after — bottom-aligned flex columns share a baseline */
.fgrid>div{display:flex;flex-direction:column;justify-content:flex-end}
.fgrid>div>label{margin:12px 0 4px}
.fgrid:first-child>div>label{margin-top:0}
.grid2{grid-template-columns:repeat(2,minmax(0,1fr))}
.grid3{grid-template-columns:repeat(3,minmax(0,1fr))}
```

Applied to 12 form grids. Two non-form grids (barcode previews, reference facts)
deliberately excluded.

### 4. Flags section removed

Driving privileges now holds only Class / Restrictions / Endorsements, plus the
v11 row. `REAL ID`, `Organ donor`, `Veteran` controls are gone.

**DDA is not lost.** Annex D marks Compliance Type `F1A` — "Required for DHS
compliant licenses". `collect()` therefore emits `DDA = "F"` for US documents
instead of reading a removed `<select>`. Reading it unguarded would have thrown
and broken every build.

**v11 row behaviour changed.** It used to be dimmed to 45 % opacity and disabled.
It is now hidden outright unless AAMVA version = 11, since DDM/DDN/DDO/DDP do
not exist in v09/v10 and a dimmed control reads as broken rather than absent.

DDK/DDL remain supported by `aamva_core.py` and the API — the UI simply no
longer offers them.

---

## Verification at 2026-12-07h

```
/api/build v10        : 72/72
/api/build v11 + DDM  : ok, version byte '11', DDM and DDA present
no DDA in payload     : ok=True, warnings=[]
/routes               : / 200, /healthz 200, /reference/iin 200,
                        /reference/code128 200, /api/iin.csv 200
/api/code128          : 'T64235789'
collect() no f_DDA    : no exception, DDA='F', DDK/DDL absent
v11 row               : v10 display:none, v11 display:''
generateBoth()        : PDF417 1 img, Code128 1 img, "both symbols ready"
HTML nesting          : 0 errors, 0 unclosed
```

---

## Incident: app.py was truncated, then recovered

A shell one-liner read and wrote `app.py` in a single expression —
`open('app.py','w').write(open('app.py').read()...)` — which truncates the file
to 0 bytes *before* it is read. The file was destroyed.

Recovered from git (`git show HEAD:app.py`) and the two intended edits re-applied.
Verified by diff against HEAD: only `BUILD_STAMP` and the `DCU` persona line
differ. **No other content was lost.**

Lesson: read into a variable, then write. Never nest the read inside the write.

---

## Changed files

| File | Change |
|---|---|
| `aamva_core.py` | jurisdiction-version validation |
| `templates/index.html` | SPECIMEN, DCU, Flags removed; alignment CSS |
| `app.py` | build stamp `2026-12-07h`; DCU dropped from `SAMPLE_PERSONA` |

---

## To deploy

**Option A — connect the repo (one time, no tokens again)**

1. Vercel → project → **Settings → Git**
2. Connect `Ciciodean/aamva-pdf417-studio`, branch `main`
3. Push

**Option B — CLI from your machine**

```bash
npm i -g vercel
cd aamva_pdf417_studio
vercel login
vercel --prod
```

The repo `HEAD` is at build `2026-12-07d`; these three files are ahead of it.

**Option C — fresh token, then revoke.** I will deploy immediately; revoke it
the moment I confirm, and prefer Option A so it is only needed once.
