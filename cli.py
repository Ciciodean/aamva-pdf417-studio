#!/usr/bin/env python3
"""
cli.py — command-line generator for AAMVA PDF417 test payloads.

Examples
--------
  # Official-style U.S. sample, rendered to PNG
  python3 cli.py generate --jurisdiction VA --out va_sample.png
      # also writes va_sample_code128.png and va_sample_card_back.png (both barcodes)

  # Canadian card (date order + cm + postal format applied automatically)
  python3 cli.py generate --jurisdiction ON \
      --field DCS=DOE --field DAC=JOHN --field DBB=1990-05-15 \
      --field DAU=181 --field DAK="M5V 2T6" --out on_sample.png

  # 2025-standard commercial credential with a jurisdiction subfile
  python3 cli.py generate --jurisdiction TX --version 11 \
      --field DDM=1 --field DCA=A --field DCB=NONE \
      --zfield ZTA=01 --out tx_cdl_v11.png

  # Decode a payload or a barcode image
  python3 cli.py parse payload.txt
  python3 cli.py parse --image symbol.png

  # Code 128 support symbol (inventory control number)
  python3 cli.py code128 --jurisdiction FL --field DCK=123456789 --out fl_1d.png

  # Batch: one fixture per jurisdiction (U.S. + Canada)
  python3 cli.py batch --outdir fixtures
"""

from __future__ import annotations

import argparse
import json
import os
import sys

import aamva_core as core
import fonts

BASE = {
    "DCS": "SAMPLE", "DAC": "MICHAEL", "DAD": "JOHN", "DCU": "JR",
    "DBB": "1990-06-06", "DBD": "2022-06-06", "DBA": "2027-06-06",
    "DBC": "M", "DAY": "BRO",
    "DAG": "100 TEST STREET", "DAI": "TESTVILLE", "DAK": "12345",
    "DAQ": "T00000001", "DCF": "TESTDCF000000000001",
    "DCA": "D", "DCB": "NONE", "DCD": "NONE", "DDA": "F",
}


def default_height(country: str) -> str:
    return "181" if country == "CAN" else "68"


def default_postal(country: str) -> str:
    return "K1A 0B1" if country == "CAN" else "12345"


def cmd_generate(args):
    j = core.JURISDICTIONS.get(args.jurisdiction.upper())
    if not j:
        sys.exit(f"Unknown jurisdiction {args.jurisdiction!r}")

    fields = dict(BASE)
    fields.pop("DDA", None) if j["country"] == "CAN" else None
    fields["DAU"] = default_height(j["country"])
    fields["DAK"] = default_postal(j["country"])
    fields["DAJ"] = j["code"]
    for pair in args.field or []:
        if "=" not in pair:
            sys.exit(f"--field expects KEY=VALUE, got {pair!r}")
        k, v = pair.split("=", 1)
        fields[k.strip().upper()] = v

    extras = []
    if args.zfield:
        zt = args.ztype or f"Z{j['code'][0]}"
        zf = {}
        for pair in args.zfield:
            k, v = pair.split("=", 1)
            zf[k.strip().upper()] = v
        extras.append({"type": zt, "fields": zf})

    res = core.build_payload(
        profile=args.profile.upper(), jurisdiction=j["code"], fields=fields,
        version=args.version, jurisdiction_version=args.jurisdiction_version,
        extra_subfiles=extras, auto_under21=args.auto_under21,
    )
    if not res["ok"]:
        for e in res["errors"]:
            print("ERROR:", e, file=sys.stderr)
        sys.exit(1)

    for w in res["warnings"]:
        print("note:", w, file=sys.stderr)

    print(res["payload"])

    if args.out or args.outdir:
        os.makedirs(args.outdir or ".", exist_ok=True)
        png_path = args.out or os.path.join(
            args.outdir, f"specimen_{j['code']}_v{res['header']['version']}.png")
        if args.txt:
            with open(args.txt, "w", encoding="latin-1") as fh:
                fh.write(res["payload"])
            print(f"payload --> {args.txt}", file=sys.stderr)

        img = core.render_png(res["payload"], columns=args.columns,
                              security_level=args.ecl,
                              label="SPECIMEN — NOT A CREDENTIAL")
        img.save(png_path)
        ok, _ = core.verify_roundtrip(img)
        print(f"PDF417  --> {png_path}  (decode check: {'OK' if ok else 'FAILED'})",
              file=sys.stderr)

        # ---- Code 128 (the second barcode) + composed card back -------------
        base = png_path[:-4] if png_path.lower().endswith(".png") else png_path
        layout = (args.c128_layout or "dck").lower()
        if layout not in ("none", "off", ""):
            norm, nerrs, _ = core.normalize_fields(
                args.profile.upper(), fields,
                str(args.version or j["default_version"]).zfill(2), j["country"])
            if not nerrs:
                try:
                    cd = core.build_code128_data(norm, layout=layout,
                                                 custom=args.c128_custom)
                    cimg = core.render_code128(cd["data"], module_height=15.0,
                                               write_text=True,
                                               label="SPECIMEN — NOT A CREDENTIAL")
                    cpath = base + "_code128.png"
                    cimg.save(cpath)
                    cok, cfmt, cval = core.verify_symbol(cimg, "Code128")
                    print(f"Code128 --> {cpath}  ({cd['label']}; data={cd['data']!r}; "
                          f"check={cval == cd['data'] and cok})", file=sys.stderr)
                    card = core.render_card_back(
                        res["payload"], cd["data"], columns=args.columns,
                        security_level=args.ecl, jurisdiction=j["code"],
                        profile=args.profile.upper(),
                        version=str(res["header"]["version"]))
                    cbpath = base + "_card_back.png"
                    card.save(cbpath)
                    print(f"CardBack--> {cbpath}  (PDF417 + Code 128 on one ID-1 canvas)",
                          file=sys.stderr)
                except ValueError as e:
                    print(f"note: Code 128 skipped — {e}", file=sys.stderr)
            else:
                print("note: Code 128 skipped — field validation errors", file=sys.stderr)


def cmd_batch(args):
    os.makedirs(args.outdir, exist_ok=True)
    manifest = []
    for code, j in sorted(core.JURISDICTIONS.items(), key=lambda kv: (kv[1]["country"], kv[0])):
        fields = dict(BASE)
        fields["DAU"] = default_height(j["country"])
        fields["DAK"] = default_postal(j["country"])
        fields["DAJ"] = code
        if j["country"] == "CAN":
            fields.pop("DDA", None)
        for v in (args.versions or ["10"]):
            res = core.build_payload(profile="DL", jurisdiction=code,
                                     fields=fields, version=v)
            if not res["ok"]:
                print(f"skip {code} v{v}: {res['errors']}", file=sys.stderr)
                continue
            img = core.render_png(res["payload"], columns=args.columns,
                                  security_level=args.ecl,
                                  label="SPECIMEN — NOT A CREDENTIAL")
            name = f"{j['country'].lower()}_{code}_v{v}.png"
            img.save(os.path.join(args.outdir, name))
            ok, _ = core.verify_roundtrip(img)
            manifest.append({
                "file": name, "jurisdiction": code, "name": j["name"],
                "country": j["country"], "iin": j["iin"], "version": v,
                "bytes": len(res["payload"]), "decode_ok": ok,
                "payload": res["payload"],
            })
            print(f"  {name:<24} {len(res['payload']):>4} bytes  decode={'OK' if ok else 'FAIL'}",
                  file=sys.stderr)
    with open(os.path.join(args.outdir, "manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=2)
    print(f"\n{len(manifest)} fixtures + manifest.json --> {args.outdir}", file=sys.stderr)


def cmd_code128(args):
    """Render a Code 128 symbol using the native ISO/IEC 15417 engine."""
    import code128_core as c128

    if args.gs1:
        elements = []
        for pair in args.gs1:
            ai, _, val = pair.partition("=")
            elements.append({"ai": ai.strip(), "value": val.strip()})
        res = c128.build_gs1(elements)
        if not res["ok"]:
            sys.exit("; ".join(res["errors"]))
        raw = res["data"]
        fnc1 = True
        print(res["hri"])
    elif args.data:
        raw = args.data
        fnc1 = False
        print(raw)
    else:
        j = core.JURISDICTIONS.get((args.jurisdiction or "VA").upper())
        fields = dict(BASE)
        if j:
            fields["DAJ"] = j["code"]
            if j["country"] == "CAN":
                fields.pop("DDA", None)
        for pair in args.field or []:
            k, v = pair.split("=", 1)
            fields[k.strip().upper()] = v
        norm = fields
        if j:
            version = str(args.version or j["default_version"]).zfill(2)
            norm, errors, _ = core.normalize_fields(
                args.profile.upper(), fields, version, j["country"])
            if errors:
                sys.exit("; ".join(errors))
        try:
            derived = core.build_code128_data(norm, layout=args.layout)
        except ValueError as e:
            sys.exit(str(e))
        raw = derived["data"]
        fnc1 = False
        print(raw)
        print(f"  layout    : {derived['label']}", file=sys.stderr)
        if derived["note"]:
            print(f"  note      : {derived['note']}", file=sys.stderr)

    start_set = None if args.start in (None, "auto") else args.start
    enc = c128.encode_code128(raw, start_set=start_set, fnc1_first=fnc1)

    # ---- report ----
    print(f"  start set : {enc.start_set}  (sets used: {' -> '.join(enc.sets_used)})",
          file=sys.stderr)
    print(f"  check     : value {enc.check_value} (character {enc.check_char!r})",
          file=sys.stderr)
    print(f"  codewords : {enc.symbol_chars} + stop, {enc.total_modules} modules",
          file=sys.stderr)
    print(f"  HRI       : {c128.display_hri(enc)}", file=sys.stderr)
    for note in enc.notes:
        print(f"  note      : {note}", file=sys.stderr)

    geo = c128.geometry(enc, x_mm=args.module_width)
    print(f"  width     : ~{geo['width_mm_incl_quiet']} mm incl. quiet zones at "
          f"X={args.module_width} mm "
          f"({'fits' if geo['fits_card'] else 'TOO WIDE for'} an ID-1 card)",
          file=sys.stderr)
    print(f"  min height: {geo['min_height_mm']} mm", file=sys.stderr)
    for n in geo["notes"]:
        print(f"  warning   : {n}", file=sys.stderr)

    if args.trace:
        print("\n  position  value  weight  product", file=sys.stderr)
        for pos, val, wt, prod in enc.check_trace:
            print(f"  {pos:>8}  {val:>5}  {wt:>6}  {prod:>7}", file=sys.stderr)
        print(f"  weighted sum = {enc.codewords[0].value}"
              + "".join(f" + {t[3]}" for t in enc.check_trace[1:])
              + f" = {sum(t[3] for t in enc.check_trace)}", file=sys.stderr)
        print(f"  {sum(t[3] for t in enc.check_trace)} mod 103 = {enc.check_value}",
              file=sys.stderr)

    out = args.out or args.outdir
    if out:
        img = c128.render_symbol(
            enc,
            module_px=max(1, round(args.module_width / 25.4 * 300)),
            bar_height_px=max(10, round(args.module_height / 25.4 * 300)),
            show_hri=not args.no_text)
        if args.specimen:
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
        path = out if out.endswith(".png") else os.path.join(out, "code128.png")
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        img.save(path)
        ok, fmt, txt = core.verify_symbol(img, "Code128")
        good = ok and (txt == raw or c128.parse_gs1(txt)["ok"])
        print(f"image --> {path}  (decode check: {'OK' if good else 'FAILED'})",
              file=sys.stderr)


def cmd_parse(args):
    if args.image:
        from PIL import Image
        ok, text = core.verify_roundtrip(Image.open(args.image))
        if not ok:
            sys.exit("No PDF417 symbol found in image")
    elif args.payload:
        with open(args.payload, "r", encoding="latin-1") as fh:
            text = fh.read().replace("\\n", "\n").replace("\\r", "\r").replace("\\x1e", "\x1e")
    else:
        text = sys.stdin.read()

    parsed = core.parse_payload(text)
    if args.json:
        print(json.dumps(parsed, indent=2, ensure_ascii=False))
        return
    d = parsed["derived"]
    print("=" * 70)
    print(f"{d['issuing_jurisdiction']}  ·  v{parsed['header']['version']}  ·  "
          f"{d['date_order']}  ·  {parsed['byte_length']} bytes")
    print("=" * 70)
    for f in parsed["fields"]:
        print(f"  {f['id']}  {f['value']:<34.34} {f['label']}")
    print("-" * 70)
    print(f"  REAL ID: {d['real_id']}")
    if "date_of_birth" in d:
        print(f"  DOB    : {d['date_of_birth']}")


def main():
    p = argparse.ArgumentParser(description="AAMVA PDF417 test-payload generator")
    sub = p.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="build one payload (±PNG)")
    g.add_argument("--jurisdiction", required=True, help="e.g. VA, CA, ON, QC")
    g.add_argument("--profile", default="DL", choices=["DL", "ID", "dl", "id"])
    g.add_argument("--version", default=None, help="09 | 10 | 11")
    g.add_argument("--jurisdiction-version", default="00", dest="jurisdiction_version")
    g.add_argument("--field", action="append", metavar="ID=VALUE")
    g.add_argument("--ztype", default=None, dest="ztype")
    g.add_argument("--zfield", action="append", metavar="ZVA=VALUE")
    g.add_argument("--auto-under21", action="store_true", dest="auto_under21")
    g.add_argument("--out", default=None, help="PNG output path")
    g.add_argument("--outdir", default=None)
    g.add_argument("--txt", default=None, help="write raw payload to this .txt")
    g.add_argument("--columns", type=int, default=None,
                   help="Data columns. Default: chosen to fill the AAMVA symbol area.")
    g.add_argument("--ecl", type=int, default=5,
                   help="Error-correction level. AAMVA D.5.4.5 recommends 5 (minimum 3).")
    g.add_argument("--c128-layout", default="dck", dest="c128_layout",
                   help="Code 128 layout for the 1D symbol: dck|daq|dcf|daq_dcf|custom|none (default: dck)")
    g.add_argument("--c128-custom", default=None, dest="c128_custom",
                   help="custom string when --c128-layout=custom")
    g.set_defaults(func=cmd_generate)

    b = sub.add_parser("batch", help="fixtures for every U.S. + Canadian jurisdiction")
    b.add_argument("--outdir", default="fixtures")
    b.add_argument("--versions", nargs="+", default=["10"])
    b.add_argument("--columns", type=int, default=None,
                   help="Data columns. Default: chosen to fill the AAMVA symbol area.")
    b.add_argument("--ecl", type=int, default=5,
                   help="Error-correction level. AAMVA D.5.4.5 recommends 5 (minimum 3).")
    b.set_defaults(func=cmd_batch)

    c = sub.add_parser("code128", help="render a Code 128 symbol (ISO/IEC 15417)")
    c.add_argument("--layout", default="dck",
                   choices=["dck", "daq", "dcf", "daq_dcf", "custom"])
    c.add_argument("--data", default=None, help="custom payload")
    c.add_argument("--gs1", action="append", metavar="AI=VALUE",
                   help="GS1-128 element, repeatable (e.g. --gs1 01=09501101530003)")
    c.add_argument("--start", default="auto", choices=["auto", "A", "B", "C"],
                   help="force a start character")
    c.add_argument("--trace", action="store_true", help="print the mod-103 working")
    c.add_argument("--jurisdiction", default="VA")
    c.add_argument("--profile", default="DL")
    c.add_argument("--version", default=None)
    c.add_argument("--field", action="append", metavar="ID=VALUE")
    c.add_argument("--module-width", type=float, default=0.33, dest="module_width")
    c.add_argument("--module-height", type=float, default=15.0, dest="module_height")
    c.add_argument("--no-text", action="store_true", dest="no_text")
    c.add_argument("--specimen", action="store_true", dest="specimen",
                   help="stamp SPECIMEN — NOT A CREDENTIAL under the symbol (default: off)")
    c.add_argument("--no-specimen", action="store_true", dest="no_specimen",
                   help="accepted for backwards compatibility; stamping is already off by default")
    c.add_argument("--out", default=None, help="PNG output path or directory")
    c.add_argument("--outdir", default=None)
    c.set_defaults(func=cmd_code128)

    d = sub.add_parser("parse", help="decode a payload or symbol image")
    d.add_argument("payload", nargs="?", help="path to raw payload text")
    d.add_argument("--image", help="path to a PDF417 image")
    d.add_argument("--json", action="store_true")
    d.set_defaults(func=cmd_parse)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
