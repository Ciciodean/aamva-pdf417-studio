#!/usr/bin/env python3
"""
aamva_core.py — payload builder + parser for AAMVA PDF417 credentials
(U.S. states and Canadian provinces/territories).

Implements Annex D of the AAMVA DL/ID Card Design Standard (June 2025,
barcode version 11), backwards compatible with versions 01–10.

Intended use: generating SYNTHETIC test payloads for scanner, parser and QA
workflows. Generated barcodes are not credentials and carry no authority.
"""

from __future__ import annotations

import re

from datetime import date

import fonts as _fonts

# ---------------------------------------------------------------------------
# Jurisdictions — AAMVA-published ISO Issuer Identification Numbers
# ---------------------------------------------------------------------------
JURISDICTIONS: dict[str, dict] = {}


def _j(iin: str, name: str, code: str, country: str, version: str = "10",
       daj: str | None = None):
    """Register a jurisdiction.

    ``code`` is the tool's internal key. ``daj`` is the value written into the
    DAJ data element — for nearly every jurisdiction the two are identical, but
    AAMVA registers Newfoundland as NF while the modern postal code is NL.
    Passing ``daj=""`` marks an issuer with no two-letter jurisdiction code.
    """
    JURISDICTIONS[code] = {
        "iin": iin, "name": name, "code": code,
        "country": country, "default_version": version,
        "daj": code if daj is None else daj,
    }


# United States
for _args in [
    ("636033", "Alabama", "AL"), ("636059", "Alaska", "AK"), ("636026", "Arizona", "AZ"),
    ("636021", "Arkansas", "AR"), ("636014", "California", "CA"), ("636020", "Colorado", "CO"),
    ("636006", "Connecticut", "CT"), ("636011", "Delaware", "DE"),
    ("636043", "District of Columbia", "DC"), ("636010", "Florida", "FL"),
    ("636055", "Georgia", "GA"), ("636047", "Hawaii", "HI"), ("636050", "Idaho", "ID"),
    ("636035", "Illinois", "IL"), ("636037", "Indiana", "IN"), ("636018", "Iowa", "IA"),
    ("636022", "Kansas", "KS"), ("636046", "Kentucky", "KY"), ("636007", "Louisiana", "LA"),
    ("636041", "Maine", "ME"), ("636003", "Maryland", "MD"), ("636002", "Massachusetts", "MA"),
    ("636032", "Michigan", "MI"), ("636038", "Minnesota", "MN"), ("636051", "Mississippi", "MS"),
    ("636030", "Missouri", "MO"), ("636008", "Montana", "MT"), ("636054", "Nebraska", "NE"),
    ("636049", "Nevada", "NV"), ("636039", "New Hampshire", "NH"), ("636036", "New Jersey", "NJ"),
    ("636009", "New Mexico", "NM"), ("636001", "New York", "NY"),
    ("636004", "North Carolina", "NC"), ("636034", "North Dakota", "ND"),
    ("636023", "Ohio", "OH"), ("636058", "Oklahoma", "OK"), ("636029", "Oregon", "OR"),
    ("636025", "Pennsylvania", "PA"), ("636052", "Rhode Island", "RI"),
    ("636005", "South Carolina", "SC"), ("636042", "South Dakota", "SD"),
    ("636053", "Tennessee", "TN"), ("636015", "Texas", "TX"), ("636040", "Utah", "UT"),
    ("636024", "Vermont", "VT"), ("636000", "Virginia", "VA"), ("636045", "Washington", "WA"),
    ("636061", "West Virginia", "WV"), ("636031", "Wisconsin", "WI"), ("636060", "Wyoming", "WY"),
    ("604427", "American Samoa", "AS"), ("636019", "Guam", "GU"),
    ("604430", "Northern Mariana Islands", "MP"), ("604431", "Puerto Rico", "PR"),
    ("636062", "U.S. Virgin Islands", "VI"),
]:
    _j(*_args, country="USA")

# State Dept. (Diplomatic) has an IIN but NO two-letter DAJ jurisdiction code.
_j("636027", "State Dept. (Diplomatic)", "SDIP", country="USA", daj="")

# Canada — most in the 636xxx block, AB/QC/PE/territories in 6044xx
for _args in [
    ("604432", "Alberta", "AB"), ("636028", "British Columbia", "BC"),
    ("636048", "Manitoba", "MB"), ("636017", "New Brunswick", "NB"),
    ("636016", "Newfoundland and Labrador", "NL"), ("636013", "Nova Scotia", "NS"),
    ("604434", "Northwest Territories", "NT"), ("604433", "Nunavut", "NU"),
    ("636012", "Ontario", "ON"), ("604426", "Prince Edward Island", "PE"),
    ("604428", "Quebec", "QC"), ("636044", "Saskatchewan", "SK"),
    ("604429", "Yukon", "YT"),
]:
    _j(*_args, country="CAN",
       daj=("NF" if _args[1] == "Newfoundland and Labrador" else None))

# Mexico — AAMVA assigns IINs to two Mexican states (2026 register)
for _args in [
    ("636056", "Coahuila", "CU"), ("636057", "Hidalgo", "HL"),
]:
    _j(*_args, country="MEX")

IIN_TO_CODE = {v["iin"]: k for k, v in JURISDICTIONS.items()}

# ---------------------------------------------------------------------------
# Jurisdiction Version Number — what is actually known
# ---------------------------------------------------------------------------
# Researched 2026-12-07. Findings, with sources:
#
# 1. The field only exists from AAMVA version 03 (2005) onward. Pre-2005 cards
#    (v01 2000, v02 2003) use a 19-byte header with no jurisdiction-version
#    field at all; their header ends at "ANSI " + IIN + version, then the
#    subfile designator. Both the AAMVA-venue fixture and a real Oregon scan
#    below confirm it: bytes 17-18 read '02'/'DL', i.e. the entry count then
#    the subfile type.
#
# 2. AAMVA does not publish a register for this field, and neither does any
#    jurisdiction. The current standard (2026 DL/ID Card Design Standard,
#    Annex D) says only that it is a decimal 00-99 counted per jurisdiction
#    "beginning with Jurisdiction Version 00". AAMVA's own IIN page lists
#    IINs only. LEADTOOLS documents the value as "encoded by the issuing
#    authorities internally". A 2023 patent filing on barcode-based ID
#    verification states plainly that state-to-state differences are "hard to
#    observe and aren't publicly documented".
#
# 3. Every post-2005 sample that exists in public reached 00:
#      AAMVA 2025 Annex D worked example   IIN 636000 (VA)  v11  00
#      Florida HSMS official calibration   IIN 636010 (FL)  v09  00
#      Nevada real card scan               IIN 636049 (NV)  v03  00
#      New Jersey scan                     IIN 636036 (NJ)  v04  00
#      Ontario card decode                 IIN 636012 (ON)  v03  00
#      California parser fixtures          IIN 636001/636014 v08-09 00
#      North Carolina sample               IIN 636004 (NC)  v08  00
#    Zero counterexamples were found in any published source.
#
# So 00 is not a guess — it is what every observed post-2005 card carries.
# The tool still says where the number came from, and still lets it be typed
# in, because only a scan of the actual card is authoritative for that card.

# Jurisdictions with documented evidence of a value other than 00.
# Empty: no source establishes one. Adding a code here is the only way a
# jurisdiction yields something else, and it must come with a citation.
_JVER_OVERRIDES: dict[str, tuple[str, str]] = {}

# Cards from these AAMVA versions predate the field entirely.
_JVER_ABSENT_VERSIONS = ("01", "02")


def auto_jurisdiction_version(jurisdiction: str, version: str | None = None) -> dict:
    """Return the Jurisdiction Version Number and the evidence behind it.

    Keys: ``value``, ``reason``, ``confidence`` (``observed`` / ``documented`` /
    ``default``), ``source`` and ``field_present`` (False for v01/v02 cards,
    whose header has no such field).
    """
    code = (jurisdiction or "").upper()
    j = JURISDICTIONS.get(code)
    ver = str(version or (j["default_version"] if j else "10")).zfill(2)

    if ver in _JVER_ABSENT_VERSIONS:
        return {"value": "00", "field_present": False,
                "reason": f"AAMVA v{ver} cards have no jurisdiction-version field — "
                          "the header is 19 bytes and jumps straight from the version "
                          "to the subfile designator. The value is unused.",
                "confidence": "documented",
                "source": "AAMVA header layout, v01-v02"}

    if j is None:
        return {"value": "00", "field_present": True,
                "reason": "Unknown jurisdiction — 00 is the standard's starting value.",
                "confidence": "default", "source": "AAMVA Annex D"}

    if code in _JVER_OVERRIDES:
        value, why = _JVER_OVERRIDES[code]
        return {"value": value, "field_present": True, "reason": why,
                "confidence": "documented", "source": "jurisdiction evidence"}

    return {"value": "00", "field_present": True,
            "reason": "00 is what every published post-2005 card carries — the "
                      "standard's own worked example and every real scan found.",
            "confidence": "observed",
            "source": "AAMVA Annex D worked example + published card scans"}


# ---------------------------------------------------------------------------
# Element metadata
# ---------------------------------------------------------------------------
LABELS = {
    "DCA": "Vehicle class", "DCB": "Restriction codes", "DCD": "Endorsement codes",
    "DBA": "Expiration date", "DCS": "Family name", "DAC": "First name",
    "DAD": "Middle name(s)", "DBD": "Issue date", "DBB": "Date of birth",
    "DBC": "Sex", "DAY": "Eye colour", "DAU": "Height",
    "DAG": "Street address", "DAI": "City", "DAJ": "Jurisdiction code",
    "DAK": "Postal code", "DAQ": "Customer ID / licence number",
    "DCF": "Document discriminator", "DCG": "Country",
    "DDE": "Family name truncated", "DDF": "First name truncated",
    "DDG": "Middle name truncated", "DAH": "Address line 2", "DAZ": "Hair colour",
    "DCI": "Place of birth", "DCJ": "Audit information",
    "DCK": "Inventory control number", "DCU": "Name suffix",
    "DCE": "Weight range code", "DAW": "Weight (lb)", "DAX": "Weight (kg)",
    "DDA": "REAL ID compliance", "DDB": "Card revision date",
    "DDD": "Limited duration", "DDH": "Under 18 until", "DDI": "Under 19 until",
    "DDJ": "Under 21 until", "DDK": "Organ donor", "DDL": "Veteran",
    "DDM": "CDL indicator", "DDN": "Non-domiciled CDL", "DDO": "Enhanced credential",
    "DDP": "Permit indicator", "DAB": "Family name (legacy)", "DCT": "Given name (legacy)",
}

# Canonical encode order (mirrors the Annex D example ordering)
CANONICAL_ORDER = [
    "DAQ", "DCS", "DDE", "DAC", "DDF", "DAD", "DDG", "DCU",
    "DCA", "DCB", "DCD", "DBD", "DBB", "DBA", "DBC", "DAU", "DAY", "DAW", "DAX",
    "DAG", "DAH", "DAI", "DAJ", "DAK", "DCF", "DCG", "DCK",
    "DDA", "DDB", "DDD", "DDH", "DDI", "DDJ", "DDK", "DDL",
    "DDM", "DDN", "DDO", "DDP",
]

V11_ONLY = {"DDM", "DDN", "DDO", "DDP"}

MANDATORY_DL = ["DCA", "DCB", "DCD", "DBA", "DCS", "DAC", "DAD", "DBD", "DBB",
                "DBC", "DAY", "DAU", "DAG", "DAI", "DAJ", "DAK", "DAQ", "DCF",
                "DCG", "DDE", "DDF", "DDG"]
MANDATORY_ID = [f for f in MANDATORY_DL if f not in ("DCA", "DCB", "DCD")]

MAXLEN = {
    "DCS": 40, "DAC": 40, "DAD": 40, "DCU": 5, "DCA": 6, "DCB": 12, "DCD": 5,
    "DAQ": 25, "DCF": 25, "DAG": 35, "DAH": 35, "DAI": 20, "DAK": 9,
    "DAY": 3, "DAZ": 12, "DCK": 25, "DCI": 33, "DCJ": 25,
    "DAW": 3, "DAX": 3,
}

SEX_MAP = {"M": "1", "MALE": "1", "1": "1", "F": "2", "FEMALE": "2", "2": "2",
           "X": "9", "U": "9", "9": "9", "OTHER": "9", "UNSPECIFIED": "9"}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def jurisdiction_choices() -> list[dict]:
    out = []
    for code, j in JURISDICTIONS.items():
        out.append({"code": code, "name": j["name"], "iin": j["iin"],
                    "country": j["country"], "default_version": j["default_version"]})
    out.sort(key=lambda x: (x["country"], x["name"]))
    return out


def _iso_to_aamva(iso: str, country: str) -> str:
    """'2006-06-06' -> '06062006' (USA) or '20060606' (CAN)."""
    iso = iso.strip()
    if re.fullmatch(r"\d{8}", iso):
        return iso  # already an AAMVA date
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", iso)
    if not m:
        raise ValueError(f"Unrecognised date {iso!r} — use YYYY-MM-DD")
    y, mo, d = m.groups()
    if not (1900 <= int(y) <= 2100 and 1 <= int(mo) <= 12 and 1 <= int(d) <= 31):
        raise ValueError(f"Date out of range: {iso}")
    return f"{mo}{d}{y}" if country == "USA" else f"{y}{mo}{d}"   # CAN/MEX = CCYYMMDD


def _aamva_to_iso(raw: str, country: str) -> str | None:
    raw = raw.strip()
    if not re.fullmatch(r"\d{8}", raw):
        return None
    if country in ("CAN", "MEX"):
        y, mo, d = raw[0:4], raw[4:6], raw[6:8]
    else:
        mo, d, y = raw[0:2], raw[2:4], raw[4:8]
    try:
        date(int(y), int(mo), int(d))
        return f"{y}-{mo}-{d}"
    except ValueError:
        return None


def _fmt_height(value: str, country: str) -> str:
    v = value.strip().lower().replace("in", "").replace("cm", "").strip()
    if not v.isdigit():
        raise ValueError(f"Height must be numeric, got {value!r}")
    n = int(v)
    if country == "USA":
        # inches, 3-digit zero-padded -> '068 in'
        if n > 96:
            raise ValueError("US height is in inches (e.g. 68)")
        return f"{n:03d} in"
    # centimetres -> '181 cm'
    if n < 100:
        raise ValueError("Canadian height is in centimetres (e.g. 181)")
    return f"{n:03d} cm"


def _fmt_postal(value: str, country: str) -> str:
    v = value.strip().upper()
    if country in ("USA", "MEX"):
        # Mexican codigo postal is 5 digits, same shape as a US ZIP
        digits = re.sub(r"[^0-9]", "", v)
        if not digits:
            raise ValueError(f"{'US' if country == 'USA' else 'Mexican'} postal code must contain digits")
        if len(digits) > 9:
            raise ValueError("ZIP+4 cannot exceed 9 digits")
        return digits.ljust(9, "0")  # zero-fill to 9 per Annex D
    # Canada: A1A 1A1
    compact = re.sub(r"[^A-Z0-9]", "", v)
    if not re.fullmatch(r"[A-Z]\d[A-Z]\d[A-Z]\d", compact):
        raise ValueError("Canadian postal code must look like A1A 1A1")
    return f"{compact[0:3]} {compact[3:6]}"


def _clean_name(value: str) -> str:
    # AAMVA NAME field: uppercase, commas separate family/given in some fields
    return value.strip().upper()


def _truncate(value: str, eid: str, trunc_id: str, warnings: list) -> tuple[str, str]:
    limit = MAXLEN.get(eid)
    if limit and len(value) > limit:
        warnings.append(f"{eid} truncated to {limit} characters; {trunc_id} set to T")
        return value[:limit], "T"
    return value, "N"


# ---------------------------------------------------------------------------
# Validation & normalisation
# ---------------------------------------------------------------------------

def normalize_fields(profile: str, fields: dict, version: str,
                     country: str) -> tuple[dict, list[str], list[str]]:
    """Return (normalised fields, errors, warnings)."""
    errors: list[str] = []
    warnings: list[str] = []
    out: dict[str, str] = {}

    def get(k, default=""):
        return str(fields.get(k, default) or "").strip()

    # --- names ---------------------------------------------------------
    for eid, tid in (("DCS", "DDE"), ("DAC", "DDF"), ("DAD", "DDG")):
        raw = _clean_name(get(eid))
        if not raw:
            out[eid] = "NONE"
            out[tid] = "N"
            continue
        val, flag = _truncate(raw, eid, tid, warnings)
        out[eid] = val
        out[tid] = flag

    # --- core identifiers ----------------------------------------------
    daq = get("DAQ").upper()
    if daq:
        if len(daq) > 25:
            errors.append("DAQ (licence number) exceeds 25 characters")
        out["DAQ"] = daq

    dcf = get("DCF").upper()
    if not dcf:
        dcf = "SAMPLE-DCF-0001"
        warnings.append("DCF not supplied — using synthetic placeholder 'SAMPLE-DCF-0001'")
    if len(dcf) > 25:
        errors.append("DCF (document discriminator) exceeds 25 characters")
    out["DCF"] = dcf

    # --- dates -----------------------------------------------------------
    for eid in ("DBB", "DBD", "DBA", "DDB", "DDH", "DDI", "DDJ"):
        raw = get(eid)
        if not raw:
            continue
        try:
            out[eid] = _iso_to_aamva(raw, country)
        except ValueError as e:
            errors.append(f"{eid}: {e}")

    # Sanity: DOB before issue before expiry
    def iso(eid):
        v = out.get(eid)
        return _aamva_to_iso(v, country) if v else None

    dob, issued, expires = iso("DBB"), iso("DBD"), iso("DBA")
    if dob and issued and dob >= issued:
        warnings.append("Date of birth is not before issue date — check your inputs")
    if issued and expires and issued >= expires:
        warnings.append("Issue date is not before expiry date — check your inputs")

    # --- sex ---------------------------------------------------------------
    sex_raw = get("DBC").upper()
    if sex_raw:
        if sex_raw not in SEX_MAP:
            errors.append("DBC (sex) must be M/F/X or 1/2/9")
        else:
            out["DBC"] = SEX_MAP[sex_raw]

    # --- height / physical --------------------------------------------------
    if get("DAU"):
        try:
            out["DAU"] = _fmt_height(get("DAU"), country)
        except ValueError as e:
            errors.append(f"DAU: {e}")

    day = get("DAY").upper()
    if day:
        out["DAY"] = day[:3]

    # --- weight -------------------------------------------------------------
    # DAW is pounds, DAX is kilograms. Both are fixed 3-digit fields (F3N) and
    # the standard zero-fills them: "84 kg" is transmitted as "084", not "84".
    if get("DAW") or get("DAX"):
        wt = get("DAW") or get("DAX")
        key = "DAW" if get("DAW") else "DAX"
        digits = "".join(ch for ch in wt if ch.isdigit())
        if not digits:
            errors.append(f"{key}: weight must be numeric")
        elif len(digits.lstrip("0")) > 3 or int(digits) > 999:
            errors.append(f"{key}: weight must be 0-999")
        else:
            out[key] = digits.zfill(3)

    # --- address -----------------------------------------------------------
    if get("DAJ"):
        out["DAJ"] = get("DAJ").upper()[:2]
    if get("DAK"):
        try:
            out["DAK"] = _fmt_postal(get("DAK"), country)
        except ValueError as e:
            errors.append(f"DAK: {e}")
    for eid in ("DAG", "DAH", "DAI"):
        if get(eid):
            v = get(eid).upper()
            if len(v) > MAXLEN[eid]:
                warnings.append(f"{eid} truncated to {MAXLEN[eid]} characters")
                v = v[:MAXLEN[eid]]
            out[eid] = v

    # --- driving privileges -------------------------------------------------
    for eid in ("DCA", "DCB", "DCD"):
        if get(eid):
            out[eid] = get(eid).upper().replace(" ", "")

    # --- jurisdiction extras -------------------------------------------------
    if get("DCK"):
        out["DCK"] = get("DCK").upper()
    if get("DCU"):
        out["DCU"] = get("DCU").upper()
    for eid in ("DAZ",):
        if get(eid):
            out[eid] = get(eid).upper()[:12]

    # --- flags ---------------------------------------------------------------
    if country == "USA":
        dda = get("DDA").upper()
        if dda in ("F", "N"):
            out["DDA"] = dda
        if get("DDD").strip() in ("1", "Y", "YES", "TRUE"):
            out["DDD"] = "1"
    for eid in ("DDK", "DDL"):
        if get(eid).strip() in ("1", "Y", "YES", "TRUE"):
            out[eid] = "1"

    # 2025-only document type indicators
    if version == "11":
        for eid in ("DDM", "DDN", "DDO", "DDP"):
            if get(eid).strip() in ("1", "Y", "YES", "TRUE"):
                out[eid] = "1"
        if out.get("DDN") and not out.get("DDM"):
            warnings.append("DDN (non-domiciled) only valid when DDM (CDL) is present — dropped")
            out.pop("DDN", None)
    else:
        for eid in V11_ONLY:
            if get(eid).strip() in ("1", "Y", "YES", "TRUE"):
                warnings.append(f"{eid} is only defined from version 11 — omitted for v{version}")

    # --- country -------------------------------------------------------------
    out["DCG"] = country if country in ("USA", "CAN", "MEX") else "CAN"

    # --- mandatory filling ---------------------------------------------------
    mandatory = MANDATORY_DL if profile == "DL" else MANDATORY_ID
    for eid in mandatory:
        if eid in out:
            continue
        if eid in ("DDE", "DDF", "DDG"):
            out[eid] = "N"
        else:
            out[eid] = "NONE"
            warnings.append(f"Mandatory {eid} ({LABELS.get(eid, eid)}) not supplied — encoded as NONE")

    if profile != "DL":
        for eid in ("DCA", "DCB", "DCD"):
            out.pop(eid, None)

    # Real ID fields only make sense on US cards
    if country != "USA":
        for eid in ("DDA", "DDB", "DDD"):
            if eid in out:
                warnings.append(f"{eid} is a U.S. REAL ID element — omitted on Canadian cards")
                out.pop(eid)

    return out, errors, warnings


# ---------------------------------------------------------------------------
# Payload assembly
# ---------------------------------------------------------------------------

def build_payload(profile: str, jurisdiction: str, fields: dict,
                  version: str | None = None,
                  jurisdiction_version: str = "00",
                  extra_subfiles: list[dict] | None = None,
                  auto_under21: bool = False) -> dict:
    """Assemble a complete AAMVA payload.

    profile: 'DL' or 'ID'
    jurisdiction: two-letter code present in JURISDICTIONS
    version: '09' | '10' | '11' (defaults to the jurisdiction default)
    extra_subfiles: [{'type': 'ZV', 'fields': {'ZVA': '01'}}, ...]
    """
    if jurisdiction not in JURISDICTIONS:
        raise ValueError(f"Unknown jurisdiction code {jurisdiction!r}")
    j = JURISDICTIONS[jurisdiction]
    country = j["country"]
    version = (version or j["default_version"]).zfill(2)
    if version not in ("09", "10", "11"):
        raise ValueError("version must be 09, 10 or 11")

    # Jurisdiction Version Number is a FIXED two-byte field (Annex D, header
    # byte 8, length 2): a decimal 00-99 noting each jurisdiction's own
    # revisions to its barcode. Anything else corrupts the header — a
    # non-numeric string writes letters into the header, and a 3-digit value
    # shifts every subsequent byte, misaligning every subfile offset.
    jv = str(jurisdiction_version if jurisdiction_version is not None else "00").strip()
    if jv == "":
        jv = "00"
    if not jv.isdigit():
        raise ValueError(
            f"Jurisdiction version must be a decimal number 00-99, got {jurisdiction_version!r}")
    jv = jv.zfill(2)
    if len(jv) != 2:
        raise ValueError(
            f"Jurisdiction version must be exactly 2 digits (00-99), got {jurisdiction_version!r}")
    jurisdiction_version = jv

    fields = dict(fields)

    # optional convenience: derive the under-21 date
    if auto_under21 and fields.get("DBB") and not fields.get("DDJ"):
        iso = fields["DBB"]
        try:
            m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(iso))
            if m:
                y, mo, d = m.groups()
                fields["DDJ"] = f"{int(y) + 21:04d}-{mo}-{d}"
        except Exception:
            pass

    # Seed DAJ from the jurisdiction register when the caller did not supply it.
    # Uses the registered DAJ value (Newfoundland = NF), not the internal key.
    if not fields.get("DAJ") and j.get("daj"):
        fields["DAJ"] = j["daj"]

    norm, errors, warnings = normalize_fields(profile, fields, version, country)
    if errors:
        return {"ok": False, "errors": errors, "warnings": warnings, "payload": None}

    # ---- assemble subfiles ------------------------------------------------
    def ordered(fdict):
        known = [k for k in CANONICAL_ORDER if k in fdict]
        extra = sorted(k for k in fdict if k not in CANONICAL_ORDER)
        return known + extra

    subs: list[tuple[str, str]] = []
    body = "\n".join(f"{k}{norm[k]}" for k in ordered(norm)) + "\r"
    subs.append((profile, profile + body))

    for x in (extra_subfiles or []):
        stype = str(x.get("type", "")).upper()[:2]
        xf = {str(k).upper(): str(v) for k, v in (x.get("fields") or {}).items() if str(k).strip()}
        if not stype or not xf:
            continue
        xbody = "\n".join(f"{k}{v}" for k, v in sorted(xf.items())) + "\r"
        subs.append((stype, stype + xbody))

    # ---- header -------------------------------------------------------------
    n = len(subs)
    if n < 1 or n > 99:
        warnings.append("Subfile count outside 01–99")
    header = "@\n\x1e\r" + "ANSI " + j["iin"] + version + jurisdiction_version.zfill(2) + f"{n:02d}"

    # ---- designators (offsets depend on total designator length) -----------
    data_start = len(header) + 10 * n
    designators = []
    running = data_start
    for stype, block in subs:
        designators.append(f"{stype}{running:04d}{len(block):04d}")
        running += len(block)
        if len(block) > 9999:
            warnings.append(f"Subfile {stype} exceeds 4-digit length field")
        if running - len(block) > 9999:
            warnings.append("Payload exceeds 4-digit offset range")

    payload = header + "".join(designators) + "".join(b for _, b in subs)

    if len(payload) > 1100:
        warnings.append(f"Payload is {len(payload)} bytes — above the practical PDF417 "
                        "ceiling; consider trimming optional fields")

    return {
        "ok": True, "payload": payload, "errors": [],
        "warnings": warnings, "fields": norm,
        "header": {"iin": j["iin"], "version": version,
                   "jurisdiction_version": jurisdiction_version.zfill(2),
                   "subfiles": [s for s, _ in subs]},
        "country": country, "iso": j["name"],
    }


# ---------------------------------------------------------------------------
# Parser (decode any payload back into fields)
# ---------------------------------------------------------------------------

def parse_payload(text: str) -> dict:
    if not text.startswith("@"):
        raise ValueError("Not an AAMVA payload — must begin with '@'")
    if len(text) < 21:
        raise ValueError("Payload too short to contain a header")

    iin = text[9:15]
    version = text[15:17]
    # v01/v02 headers are 19 bytes and carry no jurisdiction-version field:
    # bytes 17-18 are the entry count and the start of the subfile type.
    has_jver = version not in ("01", "02")
    header = {
        "file_type": text[4:9].strip(),
        "iin": iin,
        "version": version,
        "jurisdiction_version": text[17:19] if has_jver else None,
        "jurisdiction_version_present": has_jver,
        "entries": int(text[19:21]) if has_jver and text[19:21].isdigit()
                   else (int(text[17:19]) if text[17:19].isdigit() else 0),
    }
    code = IIN_TO_CODE.get(iin)
    header["jurisdiction"] = JURISDICTIONS[code]["name"] if code else "UNKNOWN"
    header["jurisdiction_code"] = code or "??"

    # v01/v02 headers are 19 bytes; v03 and later are 21.
    designators, pos = [], (21 if has_jver else 19)
    for _ in range(header["entries"]):
        seg = text[pos:pos + 10]
        if len(seg) < 10 or not seg[2:6].isdigit() or not seg[6:10].isdigit():
            raise ValueError(f"Malformed subfile designator at byte {pos}: {seg!r}")
        designators.append({"type": seg[0:2], "offset": int(seg[2:6]),
                            "length": int(seg[6:10])})
        pos += 10

    subfiles, flat = {}, {}
    for d in designators:
        chunk = text[d["offset"]: d["offset"] + d["length"]]
        if chunk.startswith(d["type"]):
            chunk = chunk[2:]
        fields = {}
        for part in chunk.replace("\r", "\n").split("\n"):
            part = part.strip("\x00\r ")
            if len(part) < 4 or not part[:3].isalpha() or not part[:3].isupper():
                continue
            eid, val = part[:3], part[3:].strip()
            if eid in fields:
                continue
            fields[eid] = val
        subfiles[d["type"]] = fields
        for k, v in fields.items():
            flat.setdefault(k, v)

    if "DCT" in flat and "DAC" not in flat:
        flat["DAC"] = flat["DCT"]
    if "DAB" in flat and "DCS" not in flat:
        flat["DCS"] = flat["DAB"]

    country = flat.get("DCG") if flat.get("DCG") in ("USA", "CAN", "MEX") else None
    if not country:
        country = JURISDICTIONS[code]["country"] if code else "USA"

    rows = []
    for eid, val in flat.items():
        row = {"id": eid, "label": LABELS.get(eid, "jurisdiction-specific"),
               "raw": val, "value": val}
        if eid in ("DBB", "DBD", "DBA", "DDB", "DDH", "DDI", "DDJ"):
            iso = _aamva_to_iso(val, country)
            row["value"] = iso or val
        elif eid == "DBC":
            row["value"] = {"1": "M", "2": "F", "9": "X"}.get(val, val)
        elif eid == "DDA":
            row["value"] = {"F": "REAL ID compliant", "N": "non-compliant"}.get(val, val)
        elif eid in ("DDE", "DDF", "DDG"):
            row["value"] = {"T": "truncated", "N": "not truncated",
                            "U": "unknown"}.get(val, val)
        elif eid in ("DDK", "DDL"):
            # Annex D: these elements are either absent or "1". "1" means the
            # issuing authority's system of record marked the holder so.
            row["value"] = {"1": "yes"}.get(val, val)
        rows.append(row)

    derived = {
        "issuing_jurisdiction": f"{header['jurisdiction']} ({header['jurisdiction_code']})",
        "country": country,
        "date_order": ("CCYYMMDD (Canada/Mexico)" if country in ("CAN", "MEX")
                       else "MMDDCCYY (USA)"),
        "real_id": {"F": "compliant", "N": "non-compliant"}.get(flat.get("DDA", ""), "not stated"),
    }
    if "DBB" in flat:
        dob = _aamva_to_iso(flat["DBB"], country)
        if dob:
            derived["date_of_birth"] = dob
    if "DDJ" in flat:
        d = _aamva_to_iso(flat["DDJ"], country)
        if d:
            derived["turns_21_on"] = d

    return {"header": header, "subfiles": list(subfiles.keys()),
            "fields": rows, "derived": derived,
            "byte_length": len(text)}


# ---------------------------------------------------------------------------
# Render helpers
# ---------------------------------------------------------------------------
def symbol_width_mm(columns: int, x_mm: float) -> float:
    return (((columns + 4) * 17) + 2) * x_mm


def fit_columns(payload: str, security_level: int = 5) -> int:
    """Choose the column count that best uses the AAMVA symbol area.

    Nothing here needs a human. D.10 caps the PDF417 at 75.565 mm wide by
    38.1 mm high; D.5.4.5 fixes the error-correction level. Within that box the
    only remaining choice is how the payload is laid out — and a card barcode is
    wide and short by design. So: take the widest symbol that still fits the
    area, which gives the fewest and shortest rows and keeps X (the module
    width) as large as possible for scanner tolerance.

    Returns a column count in 2..20. Raises ValueError if the payload cannot be
    made to fit at any width, so callers can report it rather than clip a card.
    """
    from pdf417gen import encode

    # D.10 limits, with the standard's own numbers (mm).
    MAX_W_MM, MAX_H_MM, X_MM = 75.565, 38.1, 0.25
    best = None
    for cols in range(2, 21):
        if symbol_width_mm(cols, X_MM) > MAX_W_MM:
            continue
        try:
            codes = encode(payload, columns=cols, security_level=security_level)
        except Exception:  # noqa: BLE001 — too many rows at this width
            continue
        rows = len(codes)
        h_mm = rows * 3 * X_MM
        if h_mm > MAX_H_MM:
            continue
        # Widest first: fewer, shorter rows and a bigger X at print time.
        if best is None or cols > best:
            best = cols
    if best is None:
        raise ValueError(
            "This payload does not fit the AAMVA symbol area "
            f"({MAX_W_MM} × {MAX_H_MM} mm) at any column count. Shorten it.")
    return best


def symbol_area_report(payload: str, columns: int, security_level: int = 5) -> dict:
    """Describe the chosen symbol against the AAMVA area limits, for the UI."""
    from pdf417gen import encode
    try:
        rows = len(encode(payload, columns=columns, security_level=security_level))
    except Exception:  # noqa: BLE001
        rows = 0
    w = round(symbol_width_mm(columns, 0.25), 1)
    h = round(rows * 3 * 0.25, 1)
    return {"columns": columns, "rows": rows, "width_mm": w, "height_mm": h,
            "limit_width_mm": 75.565, "limit_height_mm": 38.1,
            "fits": w <= 75.565 and h <= 38.1}


def render_png(payload: str, columns: int | None = None, security_level: int = 5,
               scale: int = 4, ratio: int = 3, x_mm: float = 0.25,
               label: str | None = None, transparent: bool = False):
    """Render the payload to a PIL image (SPECIMEN labelling optional).

    transparent=True keeps the symbol on a clear alpha background so it can be
    placed on coloured card stock. The symbol itself is black either way.

    columns=None lets fit_columns() pick the layout, which is the normal path;
    passing an int overrides it for API callers who need a specific shape.
    """
    from pdf417gen import encode, render_image
    if columns is None:
        columns = fit_columns(payload, security_level)
    codes = encode(payload, columns=columns, security_level=security_level)
    img = render_image(codes, scale=scale, ratio=ratio, padding=24).convert("RGB")
    if transparent:
        # White becomes fully transparent, dark stays opaque black. A hard
        # threshold, not a graduated alpha: anti-aliased grey would blur the
        # module edges and make bar widths ambiguous to a scanner.
        import numpy as np
        from PIL import Image
        a = np.array(img.convert("RGB"), dtype=np.uint8)
        white = (a[:, :, 0] > 240) & (a[:, :, 1] > 240) & (a[:, :, 2] > 240)
        out = np.zeros((a.shape[0], a.shape[1], 4), dtype=np.uint8)  # black, alpha 0
        out[:, :, 3] = np.where(white, 0, 255)
        img = Image.fromarray(out, mode="RGBA")
    if label:
        from PIL import Image, ImageDraw, ImageFont
        # Reserve a clear band beneath the symbol so the label never touches it.
        band = 58
        w, h = img.size
        mode = "RGBA" if transparent else "RGB"
        bg = (0, 0, 0, 0) if transparent else (255, 255, 255)
        canvas = Image.new(mode, (w, h + band), bg)
        canvas.paste(img, (0, 0), img if transparent else None)
        draw = ImageDraw.Draw(canvas)
        font = _fonts.load(30, bold=True)
        bbox = draw.textbbox((0, 0), label, font=font)
        tw = bbox[2] - bbox[0]
        draw.text(((w - tw) / 2, h + 14), label, fill=(150, 30, 30), font=font)
        return canvas
    return img


def verify_roundtrip(image) -> tuple[bool, str]:
    """Decode a rendered image to confirm the symbol is readable."""
    import zxingcpp
    results = zxingcpp.read_barcodes(image)
    if not results:
        return False, ""
    txt = results[0].text
    # zxing renders control chars as <LF>/<RS>/<CR> in some modes
    for a, b in (("<LF>", "\n"), ("<RS>", "\x1e"), ("<CR>", "\r")):
        txt = txt.replace(a, b)
    return True, txt


def verify_symbol(image, expected_format: str = "PDF417") -> tuple[bool, str, str]:
    """Decode any supported symbol; return (ok, format, text)."""
    import zxingcpp
    results = zxingcpp.read_barcodes(image)
    for r in results:
        fmt = r.format.name
        if fmt.replace("-", "").lower() == expected_format.replace("-", "").lower():
            txt = r.text
            for a, b in (("<LF>", "\n"), ("<RS>", "\x1e"), ("<CR>", "\r")):
                txt = txt.replace(a, b)
            return True, fmt, txt
    if results:
        return False, results[0].format.name, results[0].text
    return False, "", ""


# ---------------------------------------------------------------------------
# Code 128 (1D) — support symbology, NOT an AAMVA-mandated technology
# ---------------------------------------------------------------------------
# Annex D mandates PDF417 only. Where a 1D barcode appears on a card it is
# jurisdiction-defined; issuers commonly use it for the inventory control
# number (DCK), the licence number, or the document discriminator.
# Codeset is auto-selected by the encoder (A/B/C); FNC1 is not applied.

CODE128_STANDARD_LAYOUTS = {
    "dck": {
        "label": "Inventory control number (DCK)",
        "fields": ["DCK"],
        "separator": "",
        "note": "Florida and several other issuers encode only the inventory "
                "control number in the 1D symbol — no personal data.",
    },
    "daq": {
        "label": "Licence / ID number (DAQ)",
        "fields": ["DAQ"],
        "separator": "",
        "note": "Common on retail scanners and older card designs.",
    },
    "daq_dcf": {
        "label": "Licence number + discriminator (DAQ-DCF)",
        "fields": ["DAQ", "DCF"],
        "separator": "-",
        "note": "Concatenated with a hyphen — a plausible but issuer-specific layout.",
    },
}


def build_code128_data(fields: dict, layout: str = "daq",
                       custom: str | None = None) -> dict:
    """Derive Code 128 content from already-normalised AAMVA fields."""
    # `custom` only applies when the custom layout was actually chosen. It is
    # sent alongside every build because the field stays in the form, so
    # honouring it unconditionally let a leftover custom string silently
    # replace the selected layout — the symbol would encode something the
    # user never asked for.
    if layout == "custom" and custom is not None and custom != "":
        data = str(custom)
        if not data.isprintable() or any(ord(c) > 126 for c in data):
            raise ValueError("Code 128 content must be printable ASCII")
        if len(data) > 48:
            raise ValueError("Code 128 content is too long — keep it under 48 characters "
                             "(the symbol would not fit a card at usable X-dimension)")
        return {"data": data, "layout": "custom", "label": "Custom", "note": ""}

    if layout == "custom":
        raise ValueError("Custom layout selected but no content supplied")

    spec = CODE128_STANDARD_LAYOUTS.get(layout)
    if not spec:
        raise ValueError(f"Unknown Code 128 layout {layout!r}")

    # Graceful degradation: if the requested layout cannot be satisfied from the
    # available fields, fall back through daq -> dck, rather than failing.
    # rather than failing the whole request.
    tried = []
    for cand in [layout, "daq", "dck"]:
        cspec = CODE128_STANDARD_LAYOUTS.get(cand)
        if not cspec:
            continue
        vals = [str(fields.get(e)) for e in cspec["fields"]
                if fields.get(e) and fields.get(e) != "NONE"]
        if len(vals) == len(cspec["fields"]):
            if cand != layout:
                note = (f"Layout '{layout}' had no usable value; "
                        f"used '{cand}' instead. {cspec['note']}")
            else:
                note = cspec["note"]
            return {"data": cspec["separator"].join(vals), "layout": cand,
                    "label": cspec["label"], "note": note}
        tried.append(cand)
    raise ValueError(
        "No Code 128 content could be derived — supply an inventory control "
        "number (DCK), licence number (DAQ), or document discriminator (DCF), "
        "or switch to the Custom / GS1-128 mode")

    spec = CODE128_STANDARD_LAYOUTS.get(layout)
    parts = []
    for eid in spec["fields"]:
        v = fields.get(eid)
        if not v or v == "NONE":
            raise ValueError(f"Layout {layout!r} needs {eid}, but no value is available")
        parts.append(str(v))
    data = spec["separator"].join(parts)
    if len(data) > 48:
        raise ValueError(f"Derived content is {len(data)} characters — too long for a card")
    return {"data": data, "layout": layout, "label": spec["label"],
            "note": spec["note"]}


def render_code128(data: str, module_width: float = 0.33,
                   module_height: float = 15.0, quiet_zone: float = 6.5,
                   font_size: int = 10, write_text: bool = False,
                   label: str | None = None, start_set: str | None = None,
                   fnc1_first: bool = False, transparent: bool = False):
    """Render Code 128 to a PIL image using the native engine.

    Delegates to code128_core so the symbol is produced from the ISO/IEC 15417
    pattern table rather than an opaque library, and so the same engine that
    is instrumented in the UI produces the file.
    """
    import code128_core as c128

    if not data:
        raise ValueError("No data supplied for Code 128")

    enc = c128.encode_code128(data, start_set=start_set, fnc1_first=fnc1_first)

    # Convert physical mm to pixels at 300 dpi for a faithful aspect ratio
    dpi = 300
    module_px = max(1, round(module_width / 25.4 * dpi))
    bar_px = max(10, round(module_height / 25.4 * dpi))

    img = c128.render_symbol(enc, module_px=module_px, bar_height_px=bar_px,
                             show_hri=write_text, dpi=dpi,
                             transparent=transparent)

    if label:
        from PIL import Image, ImageDraw, ImageFont
        band = 54
        w, h = img.size
        mode = "RGBA" if transparent else "RGB"
        bg = (0, 0, 0, 0) if transparent else (255, 255, 255)
        canvas = Image.new(mode, (w, h + band), bg)
        canvas.paste(img, (0, 0), img if transparent else None)
        draw = ImageDraw.Draw(canvas)
        font = _fonts.load(28, bold=True)
        bbox = draw.textbbox((0, 0), label, font=font)
        draw.text(((w - (bbox[2] - bbox[0])) / 2, h + 12), label,
                  fill=(150, 30, 30), font=font)
        return canvas
    return img


def code128_geometry(data: str, module_width_mm: float = 0.33) -> dict:
    """Symbol width, fit and encoding facts from the native engine."""
    import code128_core as c128
    enc = c128.encode_code128(data)
    g = c128.geometry(enc, x_mm=module_width_mm)
    return {
        "codewords_est": enc.symbol_chars,
        "modules": g["total_modules"],
        "module_width_mm": module_width_mm,
        "width_mm": g["width_mm_incl_quiet"],
        "width_mm_bars_only": g["width_mm_bars_only"],
        "quiet_zone_mm": g["quiet_zone_mm_each_side"],
        "min_height_mm": g["min_height_mm"],
        "fits_card": g["fits_card"],
        "start_set": enc.start_set,
        "check_value": enc.check_value,
        "notes": g["notes"],
    }



# ---------------------------------------------------------------------------
# ID-1 card-back composition: BOTH barcodes on one canvas
# ---------------------------------------------------------------------------
def render_card_back(payload: str, code128_data: str | None = None,
                     columns: int = 10, security_level: int = 5,
                     module_width: float = 0.33, module_height: float = 7.0,
                     dpi: int = 300, jurisdiction: str = "",
                     profile: str = "DL", version: str = "",
                     footer: str = ""):
    """Compose an ID-1 (85.60 × 53.98 mm) card-back preview showing BOTH symbols:
    the AAMVA PDF417 (2D, full identity payload) and a Code 128 (1D, support data).

    Returns a PIL RGB image. ``code128_data=None`` renders the PDF417 alone.
    """
    from PIL import Image, ImageDraw, ImageFont

    W = round(85.60 / 25.4 * dpi)          # 1011 px @300 dpi
    H = round(53.98 / 25.4 * dpi)          #  638 px @300 dpi
    card = Image.new("RGB", (W, H), (242, 245, 248))
    d = ImageDraw.Draw(card)

    def F(size, bold=True):
        return _fonts.load(size, bold=bold)

    def fit(img, box_w, box_h):
        """Resize preserving aspect ratio to fit inside box_w × box_h."""
        s = min(box_w / img.width, box_h / img.height)
        if s >= 1:
            return img
        return img.resize((max(1, round(img.width * s)),
                           max(1, round(img.height * s))), Image.LANCZOS)

    def centered_x(img):
        return (W - img.width) // 2

    ink = (25, 35, 45)
    sub = (95, 110, 125)
    red = (178, 34, 34)

    # ---- PDF417 (2D) -------------------------------------------------------
    head = f"PDF417 — AAMVA {profile.upper()}/ID data (Annex D)"
    if jurisdiction:
        head = f"{jurisdiction} · " + head
    d.text((24, 26), head, fill=sub, font=F(19, bold=False))

    pdf = render_png(payload, columns=columns, security_level=security_level,
                     scale=3, ratio=3, label=None)
    pdf = fit(pdf, W - 2 * 110, 300)
    card.paste(pdf, (centered_x(pdf), 66))

    # ---- Code 128 (1D) -----------------------------------------------------
    y = 66 + pdf.height + 22
    if code128_data:
        d.text((24, y), "Code 128 — jurisdiction-defined 1D symbol "
                        "(e.g. inventory control number)", fill=sub, font=F(19, bold=False))
        c128 = render_code128(code128_data, module_width=module_width,
                              module_height=module_height, write_text=False,
                              font_size=9, label=None)
        c128 = fit(c128, W - 2 * 250, H - y - 60 - 20)
        card.paste(c128, (centered_x(c128), y + 34))
    else:
        d.text((24, y), "Code 128 — none requested", fill=sub, font=F(19, bold=False))

    # ---- footer ------------------------------------------------------------
    d.rectangle((0, H - 44, W, H), fill=(255, 255, 255))
    if footer:
        d.text((24, H - 36), footer, fill=red, font=F(21, bold=True))
    return card
