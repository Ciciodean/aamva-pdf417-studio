#!/usr/bin/env python3
"""
app.py — AAMVA PDF417 Studio (Flask web app)

Generates spec-conformant AAMVA PDF417 test payloads for U.S. and Canadian
driver's licences / ID cards, renders the symbol, and verifies the round trip.

Test-data tool. Not affiliated with AAMVA, any DMV, or any government.
"""

import base64
import io
import json
import os
import re
from datetime import date

from flask import Flask, jsonify, render_template, request, send_file

import aamva_core as core
import fonts

app = Flask(__name__)

# Bumped whenever the UI changes shape, so a stale browser cache is obvious
# on screen rather than a silent "it's still there" report.
BUILD_STAMP = "2026-12-07t"


@app.after_request
def _no_store_html(resp):
    """Stop browsers caching the UI.

    Without this, a redeploy leaves clients running the previous HTML with the
    previous JS — which looks exactly like the fix never landed.
    """
    ctype = (resp.headers.get("Content-Type") or "")
    if "text/html" in ctype:
        resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        resp.headers["Pragma"] = "no-cache"
        resp.headers["Expires"] = "0"
    return resp

SAMPLE_PERSONA = {
    "DCS": "SAMPLE", "DAC": "MICHAEL", "DAD": "JOHN",
    "DBB": "2006-06-06", "DBD": "2022-06-06", "DBA": "2027-06-06",
    "DBC": "M", "DAU": "68", "DAY": "BRO", "DAW": "185",
    "DAG": "2300 WEST BROAD STREET", "DAI": "RICHMOND", "DAJ": "VA",
    "DAK": "23269", "DAQ": "T64235789", "DCF": "2424244747474786102204",
    "DCA": "D", "DCB": "KL", "DCD": "PH", "DCK": "123456789", "DDA": "F",
}


@app.get("/healthz")
def healthz():
    """Liveness probe. Reports register size and font resolution so a
    half-broken deploy (missing fonts, short register) is visible rather
    than silently reporting healthy."""
    import aamva_core as _c
    return jsonify({
        "ok": True,
        "jurisdictions": len(_c.JURISDICTIONS),
        "service": "aamva-pdf417-studio",
        "fonts": fonts.describe(),
        "platform": "vercel" if os.environ.get("VERCEL") else "local",
    })


@app.route("/")
def index():
    register = [
        {"iin": v["iin"], "name": v["name"], "code": k,
         "daj": v.get("daj", k), "country": v["country"]}
        for k, v in sorted(core.JURISDICTIONS.items(),
                           key=lambda kv: (kv[1]["country"], kv[1]["name"]))
    ]
    # Derived per-jurisdiction; AAMVA publishes no register for this field.
    jver_map = {k: core.auto_jurisdiction_version(k, v["default_version"])
                for k, v in core.JURISDICTIONS.items()}
    return render_template(
        "index.html",
        jurisdictions=core.jurisdiction_choices(),
        sample=SAMPLE_PERSONA,
        labels=core.LABELS,
        iin_register=register,
        jver_map=jver_map,
        build=BUILD_STAMP,
    )


@app.get("/reference/iin")
def reference_iin():
    """Serve the IIN research report."""
    import os
    for p in (os.path.join(os.path.dirname(__file__), "IIN_Research_Report.html"),
              os.path.join(os.path.dirname(os.path.dirname(__file__)),
                           "AAMVA_IIN_Jurisdiction_Research.html")):
        if os.path.exists(p):
            return send_file(p, mimetype="text/html")
    return ("IIN report not found", 404)


@app.get("/api/iin.csv")
def api_iin_csv():
    """Download the IIN register as CSV."""
    import io, csv as _csv
    buf = io.StringIO()
    w = _csv.writer(buf)
    w.writerow(["iin", "jurisdiction", "internal_code", "daj_encoded",
                "country", "default_aamva_version"])
    for k, v in sorted(core.JURISDICTIONS.items()):
        w.writerow([v["iin"], v["name"], k, v.get("daj", ""),
                    v["country"], v["default_version"]])
    data = io.BytesIO(buf.getvalue().encode())
    return send_file(data, mimetype="text/csv", as_attachment=True,
                     download_name="aamva_iin_reference.csv")


@app.get("/api/jurisdiction-version")
def api_jurisdiction_version():
    """Derive the Jurisdiction Version Number for a jurisdiction.

    AAMVA publishes no register for this field, so the answer carries its own
    basis — the caller should show ``reason`` rather than a bare number.
    """
    code = (request.args.get("jurisdiction") or "VA").upper()
    version = request.args.get("version") or None
    return jsonify(core.auto_jurisdiction_version(code, version))


@app.post("/api/build")
def build():
    d = request.get_json(force=True, silent=True) or {}
    profile = (d.get("profile") or "DL").upper()
    juris = (d.get("jurisdiction") or "VA").upper()
    version = d.get("version") or None
    jver = str(d.get("jurisdiction_version") or "00")
    fields = d.get("fields") or {}

    extras = []
    for x in d.get("extra_subfiles") or []:
        if x.get("type") and x.get("fields"):
            extras.append(x)
    # jurisdiction subfile from the simple UI
    zfields = {k.upper(): v for k, v in (d.get("zfields") or {}).items() if str(v).strip()}
    if d.get("ztype") and zfields:
        extras.append({"type": d["ztype"].upper()[:2], "fields": zfields})

    try:
        res = core.build_payload(
            profile=profile, jurisdiction=juris, fields=fields, version=version,
            jurisdiction_version=jver, extra_subfiles=extras,
            auto_under21=bool(d.get("auto_under21")),
        )
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "errors": [str(e)], "warnings": []}), 400

    if not res.get("ok"):
        return jsonify(res), 400

    payload = res["payload"]

    # ---- render + verify ------------------------------------------------
    # Neither of these is a user decision. D.5.4.5 fixes error correction at a
    # minimum of 3 and recommends 5 — 5 is what goes on a card. D.10 fixes the
    # symbol area at 75.565 x 38.1 mm, and fit_columns() lays the payload out to
    # fill it. Both remain overridable through the API for other uses.
    ecl = max(3, min(8, int(d.get("security_level", 5))))
    try:
        auto_cols = core.fit_columns(payload, ecl)
    except ValueError as e:
        return jsonify({"ok": False, "errors": [str(e)],
                        "warnings": res["warnings"]}), 400
    if d.get("columns") in (None, ""):
        columns = auto_cols
    else:
        columns = max(2, min(20, int(d.get("columns") or auto_cols)))
    scale = max(2, min(10, int(d.get("scale") or 4)))
    specimen = bool(d.get("specimen", False))   # default OFF: clean symbol
    label = "SPECIMEN — NOT A CREDENTIAL" if specimen else None
    # Background is chosen per symbol: "white" (default) or "transparent".
    bg_pdf = str(d.get("bg_pdf417") or "white").strip().lower()
    bg_c128 = str(d.get("bg_code128") or "white").strip().lower()
    t_pdf = bg_pdf == "transparent"
    t_c128 = bg_c128 == "transparent"

    try:
        img = core.render_png(payload, columns=columns, security_level=ecl,
                              scale=scale, label=label, transparent=t_pdf)
        ok, decoded = core.verify_roundtrip(img)
        buf = io.BytesIO()
        img.save(buf, "PNG")
        png_b64 = base64.b64encode(buf.getvalue()).decode()
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "errors": [f"Render failed: {e}"],
                        "warnings": res["warnings"]}), 500

    width_mm = core.symbol_width_mm(columns + 2, 0.25) if False else None
    est_width_mm = round((((columns + 4) * 17) + 2) * 0.25, 1)

    # ---- Code 128 (1D) + combined card-back: the SECOND barcode -------------
    c128_block = None
    card_back_png = None
    c128_layout = (d.get("c128_layout") or "daq").strip().lower()
    if c128_layout not in ("", "none", "off"):
        try:
            j = core.JURISDICTIONS[juris]
            ver = str(version or j["default_version"]).zfill(2)
            norm, nerrs, _ = core.normalize_fields(profile, fields, ver, j["country"])
            if nerrs:
                c128_block = {"ok": False, "errors": nerrs}
            else:
                cd = core.build_code128_data(
                    norm, layout=c128_layout, custom=d.get("c128_custom"))
                cdata = cd["data"]
                mw = float(d.get("c128_module_width") or 0.33)
                cimg = core.render_code128(
                    cdata, module_width=mw, module_height=15.0,
                    write_text=bool(d.get("c128_write_text", False)),
                    label=label, transparent=t_c128)
                cok, cfmt, cval = core.verify_symbol(cimg, "Code128")
                import code128_core as c128eng
                enc = c128eng.encode_code128(cdata)
                b = io.BytesIO(); cimg.save(b, "PNG")
                c128_block = {
                    "ok": True, "data": cdata, "layout": c128_layout,
                    "layout_label": cd.get("label", c128_layout),
                    "note": cd.get("note", ""),
                    "png": base64.b64encode(b.getvalue()).decode(),
                    "decoded_ok": cok, "decoded_format": cfmt,
                    "decoded_value": cval,
                    "matches": (cval == cdata) if cok else False,
                    "start_set": enc.start_set, "sets_used": enc.sets_used,
                    "check_value": enc.check_value,
                    "geometry": core.code128_geometry(cdata, mw),
                }
                # both barcodes on one ID-1 canvas
                card = core.render_card_back(
                    payload, cdata, columns=columns, security_level=ecl,
                    module_width=mw, jurisdiction=juris, profile=profile,
                    version=str(res["header"]["version"]))
                cb = io.BytesIO(); card.save(cb, "PNG")
                card_back_png = base64.b64encode(cb.getvalue()).decode()
        except Exception as e:  # noqa: BLE001
            c128_block = {"ok": False, "errors": [str(e)]}

    return jsonify({
        "ok": True,
        "background": {"pdf417": bg_pdf, "code128": bg_c128},
        "payload": payload,
        "payload_pretty": payload.replace("\n", "\n").replace("\x1e", "<RS>").replace("\r", "<CR>"),
        "warnings": res["warnings"],
        "header": res["header"],
        "iso": res["iso"],
        "country": res["country"],
        "png": png_b64,
        "decoded_ok": ok,
        "decoded_matches": (decoded.replace("<LF>", "\n") == payload) if ok else False,
        "bytes": len(payload),
        "code128": c128_block,
        "card_back_png": card_back_png,
        "estimate": {
            "columns": columns, "auto_columns": auto_cols,
            "rows_hint": "computed by encoder",
            "width_mm_at_x025": est_width_mm,
            "ecl": ecl,
            "area": core.symbol_area_report(payload, columns, ecl),
        },
    })


@app.post("/api/code128")
def code128():
    """Build + render a Code 128 symbol with full ISO/IEC 15417 instrumentation."""
    import code128_core as c128

    d = request.get_json(force=True, silent=True) or {}
    mode = d.get("mode") or "amva"      # 'amva' (derived) | 'gs1' | 'custom'

    # ---------- produce the raw string to encode ----------
    warnings = []
    hri_display = ""
    try:
        if mode == "gs1":
            res = c128.build_gs1(d.get("gs1_elements") or [])
            if not res["ok"]:
                return jsonify({"ok": False, "error": "; ".join(res["errors"])}), 400
            raw = res["data"]
            hri_display = res["hri"]
            fnc1 = True
        elif mode == "custom":
            raw = str(d.get("custom") or "")
            if not raw:
                return jsonify({"ok": False, "error": "No custom content supplied"}), 400
            fnc1 = False
        else:  # derive from the AAMVA record
            juris = (d.get("jurisdiction") or "VA").upper()
            j = core.JURISDICTIONS.get(juris)
            if not j:
                return jsonify({"ok": False, "error": f"Unknown jurisdiction {juris}"}), 400
            version = str(d.get("version") or j["default_version"]).zfill(2)
            norm, errors, warns = core.normalize_fields(
                (d.get("profile") or "DL").upper(), d.get("fields") or {},
                version, j["country"])
            if errors:
                return jsonify({"ok": False, "error": "; ".join(errors)}), 400
            warnings = warns
            derived = core.build_code128_data(norm, layout=d.get("layout") or "daq",
                                              custom=d.get("custom"))
            raw = derived["data"]
            hri_display = derived["label"]
            fnc1 = False
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)}), 400

    # ---------- encode ----------
    try:
        start_set = d.get("start_set") or None
        if start_set == "auto":
            start_set = None
        enc = c128.encode_code128(raw, start_set=start_set, fnc1_first=fnc1)
        mw = float(d.get("module_width") or 0.33)
        mh = float(d.get("module_height") or 15.0)
        t_c128 = str(d.get("bg_code128") or d.get("background") or "white").strip().lower() == "transparent"
        img = c128.render_symbol(
            enc, module_px=max(1, round(mw / 25.4 * 300)),
            bar_height_px=max(10, round(mh / 25.4 * 300)),
            show_hri=bool(d.get("write_text", False)),
            transparent=t_c128)
        if d.get("specimen", False):
            from PIL import Image, ImageDraw, ImageFont
            band = 50
            w, h = img.size
            canvas = Image.new("RGB", (w, h + band), (255, 255, 255))
            canvas.paste(img, (0, 0))
            dr = ImageDraw.Draw(canvas)
            f = fonts.load(26, bold=True)
            lbl = "SPECIMEN — NOT A CREDENTIAL"
            bb = dr.textbbox((0, 0), lbl, font=f)
            dr.text(((w - (bb[2] - bb[0])) / 2, h + 10), lbl,
                    fill=(150, 30, 30), font=f)
            img = canvas
        ok, fmt, decoded = core.verify_symbol(img, "Code128")
        buf = io.BytesIO()
        img.save(buf, "PNG")
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)}), 400

    # ---------- instrument ----------
    geo = c128.geometry(enc, x_mm=mw)
    check = c128.check_character_summary(enc)
    rows = []
    for cw in enc.codewords:
        rows.append({
            "value": cw.value,
            "kind": cw.kind,
            "set": cw.code_set,
            "pattern": cw.pattern,
            "label": cw.label,
            "modules": cw.modules,
            "parity_ok": cw.self_check_ok,
        })

    # Compare payloads. Decoders represent FNC1 differently: zxing returns the
    # bracketed GS1 HRI form for a GS1-128 symbol, others return GS (0x1D)
    # separators. Treat any of these representations of identical data as a match.
    def _norm(s):
        if not s:
            return ""
        s = s.replace("<GS>", chr(29))
        try:
            p = c128.parse_gs1(s)
            if p["ok"] and p["elements"]:
                return "".join("(%s)%s" % (e["ai"], e["value"]) for e in p["elements"])
        except Exception:
            pass
        return s

    match = _norm(decoded) == _norm(raw) if decoded else False

    return jsonify({
        "ok": True,
        "data": raw,
        "hri": c128.display_hri(enc),
        "hri_label": hri_display,
        "is_gs1": enc.is_gs1,
        "start_set": enc.start_set,
        "sets_used": enc.sets_used,
        "notes": enc.notes,
        "warnings": warnings,
        "codewords": rows,
        "check": check,
        "geometry": geo,
        "png": base64.b64encode(buf.getvalue()).decode(),
        "decoded_ok": ok,
        "decoded_format": fmt,
        "decoded_value": decoded,
        "matches": match,
        "gs1_parsed": c128.parse_gs1(decoded) if enc.is_gs1 and ok else None,
    })


@app.post("/api/card-back")
def card_back():
    """Layout preview combining PDF417 + optional Code 128 on an ID-1 canvas."""
    d = request.get_json(force=True, silent=True) or {}
    fields = d.get("fields") or {}
    juris = (d.get("jurisdiction") or "VA").upper()
    try:
        res = core.build_payload(
            profile=(d.get("profile") or "DL").upper(), jurisdiction=juris,
            fields=fields, version=d.get("version") or None,
            jurisdiction_version=str(d.get("jurisdiction_version") or "00"),
        )
        if not res.get("ok"):
            return jsonify(res), 400

        c128_data = None
        layout = d.get("c128_layout") or ""
        if layout:
            norm, errs, _ = core.normalize_fields(
                (d.get("profile") or "DL").upper(), fields,
                str(d.get("version") or core.JURISDICTIONS[juris]["default_version"]).zfill(2),
                core.JURISDICTIONS[juris]["country"])
            if not errs:
                try:
                    c128_data = core.build_code128_data(
                        norm, layout=layout, custom=d.get("c128_custom"))["data"]
                except ValueError:
                    c128_data = None

        img = core.render_card_back(res["payload"], c128_data,
                                    columns=int(d.get("columns") or 10),
                                    security_level=int(d.get("security_level", 5)),
                                    jurisdiction=juris,
                                    profile=(d.get("profile") or "DL").upper(),
                                    version=str(res["header"]["version"]))
        buf = io.BytesIO()
        img.save(buf, "PNG")
        return jsonify({
            "ok": True,
            "png": base64.b64encode(buf.getvalue()).decode(),
            "payload": res["payload"],
            "code128": c128_data,
            "warnings": res["warnings"],
        })
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "errors": [str(e)]}), 400


@app.get("/reference/code128")
def code128_reference():
    """Serve the standalone Code 128 research report."""
    from flask import send_from_directory
    return send_from_directory(
        os.path.dirname(os.path.abspath(__file__)), "Code128_Research_Report.html")


@app.post("/api/parse")
def parse():
    d = request.get_json(force=True, silent=True) or {}
    text = d.get("payload") or ""
    text = text.replace("\\n", "\n").replace("\\r", "\r").replace("\\x1e", "\x1e")
    try:
        parsed = core.parse_payload(text)
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)}), 400
    return jsonify({"ok": True, "parsed": parsed})


@app.post("/api/decode-image")
def decode_image():
    """Decode an uploaded PDF417 image (screenshot/photo of a symbol)."""
    f = request.files.get("image")
    if not f:
        return jsonify({"ok": False, "error": "no image uploaded"}), 400
    try:
        from PIL import Image
        import zxingcpp
        img = Image.open(f.stream)
        results = zxingcpp.read_barcodes(img)
        if not results:
            return jsonify({"ok": False, "error": "No barcode found in image"}), 422

        # Prefer a PDF417 symbol if present; otherwise report any 1D symbol.
        chosen = next((r for r in results if r.format.name == "PDF417"), results[0])
        text = chosen.text
        for a, b in (("<LF>", "\n"), ("<RS>", "\x1e"), ("<CR>", "\r")):
            text = text.replace(a, b)
        fmt = chosen.format.name

        if fmt == "PDF417":
            parsed = core.parse_payload(text)
            return jsonify({"ok": True, "format": fmt, "raw": text, "parsed": parsed})

        return jsonify({
            "ok": True,
            "format": fmt,
            "raw": text,
            "parsed": None,
            "note": (f"{fmt} is a 1D symbology and carries unstructured data — "
                     "AAMVA field parsing applies only to the PDF417 symbol."),
            "all_symbols": [{"format": r.format.name, "text": r.text} for r in results],
        })
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)}), 400


@app.post("/api/download-png")
def download_png():
    d = request.get_json(force=True, silent=True) or {}
    res = core.build_payload(
        profile=(d.get("profile") or "DL").upper(),
        jurisdiction=(d.get("jurisdiction") or "VA").upper(),
        fields=d.get("fields") or {},
        version=d.get("version") or None,
    )
    if not res.get("ok"):
        return jsonify(res), 400
    img = core.render_png(res["payload"],
                          columns=int(d.get("columns") or 10),
                          security_level=int(d.get("security_level", 5)),
                          label="SPECIMEN — NOT A CREDENTIAL" if d.get("specimen", False) else None)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    return send_file(buf, mimetype="image/png", as_attachment=True,
                     download_name="aamva-specimen-pdf417.png")


if __name__ == "__main__":
    import os

    # Host 0.0.0.0 so the sandbox preview proxy can reach the server.
    # threaded=True keeps the UI responsive while a symbol renders.
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
