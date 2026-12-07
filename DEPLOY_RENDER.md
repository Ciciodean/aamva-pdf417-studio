# Deploying AAMVA PDF417 Studio to Render

Everything in this folder is ready to deploy. This guide covers the two ways to
do it and the one thing that will bite you on the free plan.

---

## What was added for deployment

| File | Why it exists |
|---|---|
| `wsgi.py` | Gunicorn needs a WSGI callable. Exposes `app` from `app.py`. |
| `render.yaml` | Blueprint: build command, start command, health check, env vars. |
| `Procfile` | Fallback for platforms that read a Procfile instead. |
| `.gitignore` | Keeps `__pycache__`, venvs and `.env` out of the repo. |
| `/healthz` | Returns `{"ok":true,"jurisdictions":72}`. Render polls this. |

`gunicorn` was added to `requirements.txt`.

**No code changes were needed for the filesystem.** Every image is built in
memory (`BytesIO`) and streamed — nothing is written to disk. That matters
because Render's disk is ephemeral and resets on every deploy.

---

## Option A — Blueprint (recommended)

1. **Create the repo.** From this folder:

   ```bash
   git init
   git add .
   git commit -m "AAMVA PDF417 Studio"
   git branch -M main
   git remote add origin https://github.com/YOUR-USERNAME/aamva-pdf417-studio.git
   git push -u origin main
   ```

2. **Connect Render.** Dashboard → **New +** → **Blueprint** → pick the repo.
   Render reads `render.yaml` and fills everything in.

3. **Apply.** Render builds and deploys. First build takes 2–4 minutes
   (zxing-cpp wheel is ~1 MB, Pillow compiles nothing — wheels are prebuilt).

4. **Check.** Visit `https://YOUR-APP.onrender.com/healthz`. You should see:

   ```json
   {"jurisdictions":72,"ok":true,"service":"aamva-pdf417-studio"}
   ```

---

## Option B — Manual Web Service

Dashboard → **New +** → **Web Service** → pick the repo, then:

| Field | Value |
|---|---|
| **Runtime** | Python 3 |
| **Build Command** | `pip install -r requirements.txt` |
| **Start Command** | `gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 120` |
| **Health Check Path** | `/healthz` |

Add an environment variable `PYTHON_VERSION` = `3.12.7` if you want to pin it.
Leave it out to use Render's default.

---

## Why these settings

**`--workers 1 --threads 4`.**
zxing-cpp releases the GIL during decode and Pillow's drawing is C code, so
threads actually parallelise the work. Meanwhile each *worker* is a full process
that imports zxing-cpp, Pillow and the barcode pattern tables — roughly 120 MB.
The free plan gives 512 MB, so one worker with four threads is the right shape.
Watch memory before raising `--workers`.

**`--timeout 120`.**
A PDF417 at 20 columns with ECC 8 on the biggest payloads can take a few
seconds. The default 30 s is fine for most requests, but 120 s removes the risk
of a timeout mid-render.

**`--bind 0.0.0.0:$PORT`.**
Render assigns the port through `$PORT` at runtime. Never hardcode 5000 — it
will not be reachable.

---

## The free-plan catch

Render's free instances **spin down after 15 minutes of idle traffic**. The next
request has to cold-start the container, which takes **30–60 seconds**. During
that window the browser will sit on a blank page and may look broken.

This is the platform, not the app — the same thing that happened when the
sandbox server went quiet. If you want it always responsive, the paid plan
($7/mo Starter) keeps the instance warm.

---

## Verify the deploy

Once live, run through this on the real URL:

```bash
# health
curl https://YOUR-APP.onrender.com/healthz

# both symbols generate
curl -s -X POST https://YOUR-APP.onrender.com/api/build \
  -H 'Content-Type: application/json' \
  -d '{"profile":"DL","jurisdiction":"VA","version":"10","fields":{"DCS":"SAMPLE","DAC":"MICHAEL","DAQ":"T64235789","DBB":"2006-06-06","DBA":"2027-06-06","DBD":"2022-06-06","DBC":"M","DAU":"68","DAY":"BRO","DAG":"1 MAIN ST","DAI":"RICHMOND","DAJ":"VA","DAK":"23269","DCF":"2424244747474786102204","DCA":"D","DCB":"KL","DCD":"PH","DDA":"F"},"columns":10,"security_level":5,"ztype":"","zfields":{}}' \
  | head -c 200

# Code 128
curl -s -X POST https://YOUR-APP.onrender.com/api/code128 \
  -H 'Content-Type: application/json' \
  -d '{"mode":"amva","layout":"daq","jurisdiction":"VA","version":"10","profile":"DL","fields":{"DAQ":"T64235789"}}' \
  | head -c 200
```

Then open the site and confirm:

- [ ] Two barcodes render side by side on load (PDF417 + Code 128)
- [ ] Neither carries a SPECIMEN caption
- [ ] **Jurisdiction IINs** tab lists 72 entries and filters work
- [ ] `/reference/iin` serves the research report
- [ ] `/api/iin.csv` downloads 72 rows

---

## What was tested locally before writing this

Simulated Render exactly — `PORT=10000`, gunicorn, health check polled:

```
gunicorn wsgi:app --bind 0.0.0.0:10000 --workers 1 --threads 4

/healthz          200  {"jurisdictions":72,"ok":true,...}
/                 200  83,214 bytes
/reference/iin    200  27,449 bytes
/api/iin.csv      200   2,369 bytes
POST /api/build   200  PDF417 ok, 260 bytes, decoded
POST /api/code128 200  Code 128 ok, check 15, matches
all 72 jurisdictions built OK
```

All Python wheels resolve for Linux x86_64 / CPython 3.12 — no compilation
needed on Render's builder:

```
zxing_cpp-2.2.0-cp312-cp312-manylinux_2_17_x86_64.whl
pdf417gen-0.8.1-py3-none-any.whl
python_barcode-0.16.1-py3-none-any.whl
```

---

## If the build fails

| Symptom | Cause | Fix |
|---|---|---|
| `No module named 'wsgi'` | `wsgi.py` not committed | `git add wsgi.py` |
| `ModuleNotFoundError: gunicorn` | Not in requirements | Already added — check `git status` |
| Build OK, app 502 | Start command wrong | Must be `gunicorn wsgi:app`, not `app.py` |
| Fonts look wrong | No DejaVu in image | Code falls back to `ImageFont.load_default()`; harmless |
| First load very slow | Free plan cold start | Wait 60 s, or upgrade |

---

## Not included, on purpose

- **No database.** The app is stateless; nothing to persist.
- **No `DATABASE_URL` / secrets.** There is nothing to configure.
- **No Docker.** Render's native Python runtime handles this fine and builds
  faster than a container.
