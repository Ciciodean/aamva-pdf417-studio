# Deployed — build 2026-12-07h

**Live:** https://aamva-pdf417-studio.vercel.app
**Repo:** https://github.com/Ciciodean/aamva-pdf417-studio
**Commit:** `065d16f` (feature commit `cc35558`)

Deployed automatically by the Vercel ↔ GitHub integration the moment the commit
landed — no API token needed. This is the setup to keep: push to `main`, live in
about 20 seconds.

---

## All four fixes are live

### 1. Jurisdiction version validated

Header byte 8 is a fixed 2-byte field. `zfill(2)` pads but never validates or
truncates, so garbage reached the header.

| jver | Live result |
|---|---|
| `00` | 200, header byte `00` |
| `05` | 200, header byte `05` |
| `7` | 200, header byte `07` (padded) |
| `abc` | **400** — "must be a decimal number 00–99" |
| `123` | **400** — "must be exactly 2 digits" |
| `-1` | **400** |

`123` was the dangerous one: a third digit overran the fixed field and shifted
every subsequent byte, misaligning all subfile offsets.

### 2. SPECIMEN checkbox removed

Gone from the UI. The `specimen=True` option remains server-side for API/CLI
users (+58 px caption band); the page simply no longer offers it.

### 3. Suffix (DCU) removed + alignment fixed

DCU removed from the form, the collector array and `SAMPLE_PERSONA`.

Alignment root cause: the 430 px left column makes three-up labels wrap to two
lines, and `label{margin:10px 0 4px}` pushed that input below its neighbour.
Form cells are now bottom-aligned flex columns with `minmax(0,1fr)` tracks, so
inputs in a row share a baseline and a long value cannot widen a column.

### 4. Flags section removed

Driving privileges keeps Class / Restrictions / Endorsements plus the v11 row.
REAL ID, Organ donor and Veteran controls are gone.

**DDA is still emitted.** Annex D marks Compliance Type `F1A` — "Required for
DHS compliant licenses" — so `collect()` sends `DDA = "F"` for US documents
instead of reading a deleted `<select>`. That unguarded read would have thrown
and broken every build.

The v11 row (DDM/DDN/DDO/DDP) is now **hidden** in v09/v10 rather than dimmed to
45 %, which read as broken rather than absent.

---

## Production verification

```
build stamp        : 2026-12-07h
cache-control      : no-store, no-cache, must-revalidate, max-age=0
/api/build         : 72/72, every IIN byte-verified against the register
                     (72 unique IINs, header bytes 9-15 match /api/iin.csv)
jver 00/05/07      : 200, correct header byte
jver abc/123/-1    : 400
PDF417             : 260 bytes, header '@\n\x1e\rANSI 636000100001'
                     no DCU, no DDK, no DDL
Code 128           : 'T64235789', check 15
routes             : / 200, /healthz 200 (72 jurisdictions, platform vercel),
                     /reference/iin 200, /reference/code128 200, /api/iin.csv 200
removed from live  : specimen, Flags, f_DDA, f_DDK, f_DDL, f_DCU
present on live    : f_DCA, f_DCB, f_DCD, v11row, jver digit filter,
                     fgrid CSS, DDA note
```

---

## Deploying from now on

The Git integration is doing the work. Options, best first:

1. **Connect the repo in Vercel** (Settings → Git) if not already — then any push
   to `main` deploys. Already proven working for this release.
2. `vercel --prod` from your machine.
3. A fresh API token, revoked straight after.

No token is stored anywhere. The `ghp_…` token used for this push was removed
from `git remote` immediately and should be revoked at
https://github.com/settings/tokens — it is no longer needed.

---

## Note on a mistake made during this work

`app.py` was truncated to 0 bytes by a one-liner that read and wrote the file in
a single expression — `open(f,'w').write(open(f).read())` opens for writing
(truncating) before the read executes. Recovered from git and the edits
re-applied; verified by diff that only the stamp and the `DCU` persona line
differed. Read into a variable, then write.
