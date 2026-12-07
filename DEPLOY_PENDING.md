# Pending deploy — Jurisdiction Version fix

**Status:** fixed and verified locally, **not yet live**.
**Blocker:** the Vercel token was revoked (`invalidToken: true`), so the
deploy API call returns `403 Forbidden`. That is correct behaviour — the token
should stay revoked.

---

## What "Jurisdiction ver." actually is

A field in the **21-byte barcode header**, byte 8, exactly two bytes:

```
@ LF RS CR ANSI  636000  10  00  01
                          │   │   └── number of subfiles
                          │   └────── Jurisdiction Version  ← this field
                          └────────── AAMVA version
```

From the standard (AAMVA DL/ID CDS 2025, Annex D, header field 2):

> **Jurisdiction Version Number:** This is a decimal value between 00 and 99
> that specifies the jurisdiction version level of the PDF417 bar code format.
> Notwithstanding iterations of this standard, jurisdictions implement
> incremental changes to their bar codes, including new jurisdiction-specific
> data, compression algorithms for digitized images, digital signatures, or new
> truncation conventions used for names and addresses. Each change to the bar
> code format within each AAMVA version must be noted, beginning with
> Jurisdiction Version 00.

In plain terms:

- **It is not the AAMVA version.** `10` = the 2020 standard; jver `03` = the
  jurisdiction has revised *its own* layout three times since adopting it.
- **Each jurisdiction numbers its own revisions.** There is no central register
  of current values, which is why no tool can fill it in for you.
- **00 is the safe default.** Use it unless you are testing a specific
  jurisdiction's later revision.
- **Higher values usually mean added local data** — extra Z-subfile fields, a
  digital signature, changed name-truncation rules.

---

## The bug it had

The tool passed the value through `zfill(2)`, which **pads but never validates
or truncates**. Any input reached the header verbatim:

| Input | Header written | Result |
|---|---|---|
| `00` | `...100001` | correct |
| `7` | `...100701` | correct (padded) |
| `abc` | `...10abc0` | **corrupt — letters in a numeric field** |
| `123` | `...101230` | **corrupt — 3 bytes, shifts every following byte** |
| `-1` | `...10-10` | **corrupt** |

The `123` case is the dangerous one: the header is fixed-length, so an extra
digit pushes the AAMVA version and subfile count along and **every subfile
offset in the payload becomes wrong**. A parser reading the declared offset
lands in the middle of a data element.

I confirmed this against the live site — it still accepts it:

```
POST /api/build  {"jurisdiction_version":"abc", ...}
  HTTP 200
  header = '@\n\x1e\rANSI 63600010abc0'      ← live, still broken
```

---

## The fix (verified locally)

`aamva_core.build_payload` now validates before writing:

```python
jv = str(jurisdiction_version if jurisdiction_version is not None else "00").strip()
if jv == "":
    jv = "00"
if not jv.isdigit():
    raise ValueError(f"Jurisdiction version must be a decimal number 00-99, got {...}")
jv = jv.zfill(2)
if len(jv) != 2:
    raise ValueError(f"Jurisdiction version must be exactly 2 digits (00-99), got {...}")
jurisdiction_version = jv
```

Local results:

```
jver='00'   HTTP 200  jver byte='00'
jver='05'   HTTP 200  jver byte='05'
jver='21'   HTTP 200  jver byte='21'
jver='7'    HTTP 200  jver byte='07'     ← padded
jver='abc'  HTTP 400  must be a decimal number 00-99
jver='123'  HTTP 400  must be exactly 2 digits
jver='-1'   HTTP 400  must be a decimal number 00-99
```

Subfile offsets verified intact at every valid value:

```
jver=00  designator='DL00310205'  offset=31  payload[31:33]='DL'  OK
jver=99  designator='DL00310205'  offset=31  payload[31:33]='DL'  OK
```

**UI changes too:**

- `maxlength="2"`, `pattern="[0-9]{2}"`, `inputmode="numeric"`
- live filter strips non-digits as you type
- a plain-English explanation under the field
- a `?` tooltip on the label
- the Spec notes tab now documents the field

---

## How to deploy it

### Option A — link the repo (best, one-time setup)

The repo already has every fix pushed:
**https://github.com/Ciciodean/aamva-pdf417-studio**

1. Vercel → your project → **Settings → Git**
2. Connect `Ciciodean/aamva-pdf417-studio`, production branch `main`
3. Every push to `main` then deploys automatically

After that, nothing needs a token again.

### Option B — Vercel CLI

```bash
npm i -g vercel
cd aamva_pdf417_studio
vercel login
vercel --prod
```

### Option C — new token, and tell me

Create one at https://vercel.com/account/tokens and I will deploy it
immediately. **But** — a token pasted in chat is exposed the moment it is
typed. If you do this, revoke it straight after; better still, use Option A
once and never again.

---

## What is live right now

`build 2026-12-07d` — the **duplicate Code 128 barcode is gone**, and the
IIN "Use" button works. Only the jver validation and its UI explanation are
still pending.
