# Deploying AAMVA PDF417 Studio to Vercel

Vercel is serverless — no persistent process, no `gunicorn`. The app works there,
but three things had to change first. This document covers what was done and how
to deploy.

---

## What was added for Vercel

| File | Purpose |
|---|---|
| `api/index.py` | Serverless entry point. Exposes the Flask `app` as a WSGI callable. |
| `vercel.json` | Routes all paths to the function; 1024 MB, 60 s timeout. |
| `.vercelignore` | Keeps `cli.py`, `samples/`, `*.md` out of the function bundle. |
| `assets/fonts/*.ttf` | **DejaVu Sans + Bold, bundled.** See below. |
| `fonts.py` | Font resolver with a multi-path fallback chain. |
| `requirements-render.txt` | Keeps gunicorn for Render without polluting Vercel. |

---

## The three Vercel risks, and what was done

### 1. No DejaVu fonts — the one that would have silently broken output

PIL's `ImageFont.truetype("DejaVuSans-Bold.ttf")` resolves through fontconfig.
On a desktop Linux box that works. **Vercel's Amazon Linux image ships no
DejaVu**, so every label falls back to PIL's 6×11 bitmap font — the barcode is
still valid, but captions and HRI text become unreadable smudges.

Fixed by bundling both TTFs in `assets/fonts/` and routing every font call
through `fonts.py`, which tries:

```
assets/fonts/  →  common system paths  →  bare filename  →  PIL bitmap default
```

Verified by hiding all system font directories and rendering a caption anyway:

```
resolved bold   : .../assets/fonts/DejaVuSans-Bold.ttf
PDF417 with caption renders + decodes: True
```

Both `aamva_core.py` and `code128_core.py` now call `fonts.load(...)`. **There are
zero raw `ImageFont.truetype` calls left** in the codebase.

### 2. Dependency size

Vercel caps an unzipped function at 250 MB. This app's dependency tree measures
**29 MB**:

```
PIL 7.0 MB · pillow.libs 14.7 MB · zxingcpp 2.0 MB
werkzeug 1.7 MB · jinja2 1.2 MB · flask 0.7 MB · barcode 0.5 MB
                                    TOTAL 29.25 MB
```

No action needed — but worth confirming, because `zxing-cpp` alone could have
blown it on a bigger project.

### 3. Execution time

Vercel Hobby defaults to 10 s; `vercel.json` raises it to 60 s. Measured cost of
generating **both symbols plus decode verification**:

```
PDF417 build + render   0.04 s
zxing decode verify     0.03 s
Code 128 render         0.02 s
                  TOTAL 0.08 s
```

Two orders of magnitude of headroom. Even a 20-column ECC 8 payload stays well
under a second, because the heavy work is Pillow C code.

---

## Deploy

### Option A — CLI (fastest)

```bash
npm i -g vercel      # once
cd aamva_pdf417_studio
vercel               # preview deploy
vercel --prod        # production
```

### Option B — Dashboard

1. Push the repo to GitHub (already done:
   `https://github.com/Ciciodean/aamva-pdf417-studio`)
2. Go to **https://vercel.com/new**
3. Import the repository
4. Vercel reads `vercel.json` — leave Framework Preset as **Other**
5. Click **Deploy**

Build takes roughly 60–90 seconds.

---

## Verify the deploy

Replace `YOUR-APP` with your assigned subdomain.

```bash
curl https://YOUR-APP.vercel.app/healthz
```

Expected:

```json
{
  "ok": true,
  "jurisdictions": 72,
  "service": "aamva-pdf417-studio",
  "platform": "vercel",
  "fonts": {
    "bold_path": "/var/task/assets/fonts/DejaVuSans-Bold.ttf",
    "regular_path": "/var/task/assets/fonts/DejaVuSans.ttf",
    "bundled_present": true
  }
}
```

**If `bold_path` is `null`, the fonts did not ship** — captions will be bitmap
smudges. Check that `assets/fonts/*.ttf` are committed and that `.vercelignore`
does not exclude `assets/`.

Then check the UI:

- [ ] Two barcodes render on load (PDF417 + Code 128), side by side
- [ ] No SPECIMEN caption
- [ ] **Jurisdiction IINs** tab lists 72 and filters work
- [ ] `/reference/iin` serves the report
- [ ] `/api/iin.csv` downloads

---

## Vercel vs Render for this app

| | Vercel | Render |
|---|---|---|
| Cold start | ~200–500 ms | 30–60 s (free plan spin-down) |
| Persistent process | No | Yes |
| Free tier | Generous, always awake | Spins down after 15 min |
| Config | `vercel.json` | `render.yaml` |
| Needs gunicorn | No | Yes |

**For this app Vercel is the better fit.** It is stateless — every request builds
an image in memory and returns it, with nothing to persist between requests. That
is exactly what serverless is good at, and the cold start is 100× faster than
Render's free tier.

The one thing Vercel cannot do: long batch jobs. `cli.py batch` over 138 fixtures
is not something to run in a function. Use it locally.

---

## Known limits on Vercel

| Limit | Value | Impact here |
|---|---|---|
| Function size (unzipped) | 250 MB | 29 MB — fine |
| Response body | 4.5 MB | Largest PNG is ~120 KB — fine |
| Execution time | 60 s (configured) | 0.08 s typical — fine |
| Filesystem | Read-only except `/tmp` | Nothing written — fine |
| Python runtime | 3.12 | Supported |

---

## Files that only matter on Render

`wsgi.py`, `Procfile`, `render.yaml`, `requirements-render.txt` are inert on
Vercel. They are kept so the same repository deploys to either platform.
