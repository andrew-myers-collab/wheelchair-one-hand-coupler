#!/usr/bin/env python3
"""Splined axle coupler concept: parameter checks, presets, renders, stress calculator.

Teaching demonstration only. Not load rated. Not a medical device.
Standard library only.
"""
import argparse
import json
import math
import os
import shutil
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NOTICE = "Demonstration only. Not load rated. Not a medical device."
SCREW = {"M4": (4.0, 3.3), "M5": (5.0, 4.2), "M6": (6.0, 5.0)}  # nominal, tap drill
KEYS = ["n_splines", "minor_d", "major_d", "spline_width", "chamfer",
        "engage_len", "fit_clearance", "sleeve_wall", "set_screw"]
DEFAULTS = {"n_splines": 6, "minor_d": 23, "major_d": 26, "spline_width": 6, "chamfer": 0.3,
            "engage_len": 20, "fit_clearance": 0.2, "sleeve_wall": 6, "set_screw": "M5"}
# Plain ranges. major_d is checked against minor_d separately.
RANGES = {"n_splines": (4, 10), "minor_d": (10, 60), "spline_width": (2, 12),
          "chamfer": (0, 1.0), "engage_len": (8, 80), "fit_clearance": (0, 0.6),
          "sleeve_wall": (3, 12)}
COUPON_LEN = 8
COUPON_GAP = 10
STUB_EXTRA = 5
SLEEVE_EXTRA = 10

PRESETS = {
    "REF-6x23": dict(DEFAULTS),
    "SHORT-6x23": dict(DEFAULTS, engage_len=10),
    "SIX-16": dict(DEFAULTS, minor_d=16, major_d=20, spline_width=4, engage_len=16),
    "EIGHT-32": dict(DEFAULTS, n_splines=8, minor_d=32, major_d=36, spline_width=6,
                     engage_len=24, sleeve_wall=8),
    "FOUR-12": dict(DEFAULTS, n_splines=4, minor_d=12, major_d=15, spline_width=3, engage_len=12),
}
PRESET_NOTES = {
    "REF-6x23": "ISO 14 light series 6 x 23 x 26, B 6",
    "SHORT-6x23": "synthetic size, not from ISO 14 (short engagement)",
    "SIX-16": "synthetic size, not from ISO 14",
    "EIGHT-32": "synthetic size, not from ISO 14",
    "FOUR-12": "synthetic size, not from ISO 14",
}


def finding(code, severity, message):
    return {"id": code, "severity": severity, "message": message}


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def validate(params):
    """Return a list of findings for a parameter dict."""
    out = []
    for k in params:
        if k not in KEYS:
            out.append(finding("CPL001", "error", f"unknown key '{k}'"))
    for k in KEYS:
        if k not in params:
            out.append(finding("CPL002", "error", f"missing key '{k}'"))
    for k in KEYS:
        if k not in params:
            continue
        v = params[k]
        if k == "set_screw":
            if v not in SCREW:
                out.append(finding("CPL005", "error", f"set_screw must be one of {sorted(SCREW)}"))
            continue
        if not is_num(v):
            out.append(finding("CPL003", "error", f"'{k}' is not a number"))
            continue
        if k == "major_d":
            continue
        lo, hi = RANGES[k]
        if not lo <= v <= hi:
            out.append(finding("CPL004", "error", f"'{k}' {v} is outside {lo}..{hi}"))
        elif k == "n_splines" and (v != int(v) or int(v) % 2):
            out.append(finding("CPL004", "error", "'n_splines' must be an even whole number"))
    d, big = params.get("minor_d"), params.get("major_d")
    if "major_d" in params:
        if not is_num(big):
            out.append(finding("CPL003", "error", "'major_d' is not a number"))
        elif is_num(d) and not d + 1 <= big <= d + 12:
            out.append(finding("CPL004", "error",
                               f"'major_d' {big} is outside minor_d+1..minor_d+12"))
    if any(f["severity"] == "error" for f in out):
        return out
    n, B, s = int(params["n_splines"]), params["spline_width"], params["chamfer"]
    L, wall = params["engage_len"], params["sleeve_wall"]
    g = derived(params)
    if n * B >= math.pi * d:
        out.append(finding("CPL010", "error", "splines do not fit around the minor circle"))
    if g["h_st"] <= 0:
        out.append(finding("CPL011", "error", "chamfers remove the bearing face"))
    if big - d < 2:
        out.append(finding("CPL012", "error", "spline is too shallow to print"))
    if L < 0.5 * d:
        out.append(finding("CPL013", "warning", "short engagement, end loading likely"))
    if wall < 0.25 * d:
        out.append(finding("CPL014", "warning", "sleeve wall is thin compared with the minor diameter"))
    if wall < SCREW[params["set_screw"]][0]:
        out.append(finding("CPL015", "error", "too few threads for the set screw"))
    return out


def derived(p):
    """Derived geometry for a valid parameter dict."""
    d, D, s, c = p["minor_d"], p["major_d"], p["chamfer"], p["fit_clearance"]
    h = (D - d) / 2
    return {
        "d_s": (D + d) / 2,
        "h": h,
        "h_st": h - 2 * s,
        "female_minor": d + 2 * c,
        "female_major": D + 2 * c,
        "female_slot": p["spline_width"] + 2 * c,
        "sleeve_od": D + 2 * c + 2 * p["sleeve_wall"],
        "sleeve_len": p["engage_len"] + SLEEVE_EXTRA,
        "stub_len": p["engage_len"] + STUB_EXTRA,
        "hole_d": SCREW[p["set_screw"]][1],
    }


def _male_profile_bbox(p):
    """Exact 2D bounding box of the male profile (centre circle plus rotated spline tips)."""
    n, D, d = int(p["n_splines"]), p["major_d"], p["minor_d"]
    w, s = p["spline_width"] / 2, p["chamfer"]
    tips = [(D / 2, w - s), (D / 2, -(w - s)), (D / 2 - s, w), (D / 2 - s, -w)]
    xs, ys = [d / 2, -d / 2], [d / 2, -d / 2]
    for i in range(n):
        a = 2 * math.pi * i / n
        for x, y in tips:
            xs.append(x * math.cos(a) - y * math.sin(a))
            ys.append(x * math.sin(a) + y * math.cos(a))
    return min(xs), max(xs), min(ys), max(ys)


def expected_bbox(p, part):
    """Return ((xmin, ymin, zmin), (xmax, ymax, zmax)) for a part."""
    g = derived(p)
    x0, x1, y0, y1 = _male_profile_bbox(p)
    r = g["sleeve_od"] / 2
    if part == "male":
        return (x0, y0, 0), (x1, y1, g["stub_len"])
    if part == "female":
        return (-r, -r, 0), (r, r, g["sleeve_len"])
    if part == "coupon":
        xf = p["major_d"] / 2 + COUPON_GAP + r
        return (x0, min(y0, -r), 0), (xf + r, max(y1, r), COUPON_LEN)
    raise ValueError(part)


def stress(p, push_n, rim_mm=265.0, peak=2.0, k=0.5, material=None):
    """Return the stress result dict. The caller checks CPL103 first."""
    g = derived(p)
    T = push_n * rim_mm * peak  # N*mm
    f_t = 2 * T / g["d_s"]
    n, B, L = int(p["n_splines"]), p["spline_width"], p["engage_len"]
    res = {
        "T_Nm": T / 1000,
        "d_s": g["d_s"],
        "h_st": g["h_st"],
        "F_t_N": f_t,
        "p_MPa": f_t / (n * k * g["h_st"] * L),
        "tau_tooth_MPa": f_t / (n * k * B * L),
        "tau_shaft_MPa": 16 * T / (math.pi * p["minor_d"] ** 3),
        "ratios": None,
    }
    if material:
        res["ratios"] = {"bearing": res["p_MPa"] / material["allow_bearing_MPa"],
                         "tooth_shear": res["tau_tooth_MPa"] / material["allow_shear_MPa"],
                         "shaft_shear": res["tau_shaft_MPa"] / material["allow_shear_MPa"]}
    return res


def input_findings(push_n, rim_mm, peak, k):
    if push_n <= 0 or rim_mm <= 0 or peak <= 0 or not 0 < k <= 1:
        return [finding("CPL103", "error", "F, R and P must be above 0 and K must be in (0, 1]")]
    out = []
    if k > 0.75:
        out.append(finding("CPL102", "warning", "K above 0.75 assumes very even load sharing"))
    return out


# STL reading and checks

def read_stl_bbox(path):
    """Return (min_xyz, max_xyz) of an ASCII or binary STL file."""
    with open(path, "rb") as f:
        data = f.read()
    pts = []
    if len(data) >= 84 and len(data) == 84 + 50 * struct.unpack("<I", data[80:84])[0]:
        for i in range(struct.unpack("<I", data[80:84])[0]):
            off = 84 + 50 * i + 12
            for v in range(3):
                pts.append(struct.unpack("<3f", data[off + 12 * v: off + 12 * v + 12]))
    else:
        for line in data.decode("ascii", "replace").splitlines():
            t = line.split()
            if len(t) == 4 and t[0] == "vertex":
                pts.append(tuple(float(x) for x in t[1:]))
    if not pts:
        raise ValueError("no vertices in STL")
    return tuple(min(q[i] for q in pts) for i in range(3)), tuple(max(q[i] for q in pts) for i in range(3))


def bbox_matches(actual, expected, tol=0.5):
    return all(abs(a - e) <= tol for pa, pe in zip(actual, expected) for a, e in zip(pa, pe))


# Output helpers

def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def fmt_finding(f):
    return f"{f['id']}: {f['message']}"


def cmd_check(args):
    try:
        p = load_json(args.file)
    except (OSError, ValueError) as e:
        print(f"error: cannot read {args.file}: {e}", file=sys.stderr)
        return 2
    if not isinstance(p, dict):
        print("error: file must hold a JSON object", file=sys.stderr)
        return 2
    fs = validate(p)
    errors = [f for f in fs if f["severity"] == "error"]
    if errors:
        for f in fs:
            print(fmt_finding(f))
        return 1
    print("OK")
    for k, v in derived(p).items():
        print(f"  {k} = {v:.4g}")
    for f in fs:
        print(fmt_finding(f))
    return 0


def preset_file_data():
    sets = {n: {k: str(v) for k, v in p.items()} for n, p in PRESETS.items()}
    return {"parameterSets": sets, "fileFormatVersion": "1"}


def cmd_presets(args):
    warns = []
    for name, p in PRESETS.items():
        for f in validate(p):
            if f["severity"] == "error":
                print(f"{name} {fmt_finding(f)}")
                return 1
            warns.append(f"{name} {f['id']}")
    path = os.path.join(HERE, "presets", "coupler_presets.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(preset_file_data(), f, indent=2)
        f.write("\n")
    w = f"{len(warns)} warning{'s' if len(warns) != 1 else ''}"
    if warns:
        w += ": " + ", ".join(warns)
    print(f"Wrote presets/coupler_presets.json ({len(PRESETS)} synthetic presets, all valid; {w})")
    return 0


def find_openscad():
    exe = shutil.which("openscad")
    if exe:
        return exe
    for base in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")):
        c = os.path.join(base, "OpenSCAD", "openscad.exe")
        if base and os.path.isfile(c):
            return c
    return None


def cmd_render(args):
    names = list(PRESETS)
    if args.only:
        if args.only not in PRESETS:
            print(f"error: unknown preset '{args.only}'", file=sys.stderr)
            return 2
        names = [args.only]
    exe = find_openscad()
    if not exe:
        print("OpenSCAD not found. Install it from https://openscad.org/downloads.html "
              "(Ubuntu: sudo apt-get install openscad xvfb) and run this command again.")
        return 0
    out_dir = os.path.join(HERE, "out")
    os.makedirs(out_dir, exist_ok=True)
    scad = os.path.join(HERE, "coupler.scad")
    bad = 0
    for name in names:
        p = PRESETS[name]
        defs = []
        for k in KEYS:
            v = p[k]
            defs += ["-D", f'{k}="{v}"' if k == "set_screw" else f"{k}={v}"]
        for part in ("male", "female", "coupon"):
            stl = os.path.join(out_dir, f"{name}_{part}.stl")
            r = subprocess.run([exe, "-o", stl, "-D", f'part="{part}"'] + defs + [scad],
                               capture_output=True, text=True)
            if r.returncode != 0:
                print(f"FAIL {name} {part}: {r.stderr.strip()[-200:]}")
                bad += 1
                continue
            ok = bbox_matches(read_stl_bbox(stl), expected_bbox(p, part))
            print(f"{'ok' if ok else 'FAIL'} {name}_{part}.stl bounding box")
            bad += 0 if ok else 1
        png = os.path.join(out_dir, f"{name}_iso.png")
        r = subprocess.run([exe, "-o", png, "--imgsize=800,600", "--autocenter", "--viewall",
                            "--camera=0,0,0,55,0,25,0", "-D", 'part="coupon"'] + defs + [scad],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print(f"FAIL {name} png: {r.stderr.strip()[-200:]}")
            bad += 1
    return 1 if bad else 0


def cmd_stress(args):
    key = args.target
    if key in PRESETS:
        p, label = PRESETS[key], key
    elif os.path.isfile(key):
        try:
            p = load_json(key)
        except (OSError, ValueError) as e:
            print(f"error: cannot read {key}: {e}", file=sys.stderr)
            return 2
        if not isinstance(p, dict):
            print("error: file must hold a JSON object", file=sys.stderr)
            return 2
        label = os.path.splitext(os.path.basename(key))[0]
    else:
        print(f"error: '{key}' is not a preset or a file", file=sys.stderr)
        return 2
    material, mat_name = None, args.material
    if mat_name:
        try:
            mats = load_json(os.path.join(HERE, "samples", "materials.json"))
        except (OSError, ValueError) as e:
            print(f"error: cannot read materials file: {e}", file=sys.stderr)
            return 2
        if mat_name not in mats:
            print(f"error: unknown material '{mat_name}' (known: {', '.join(sorted(mats))})",
                  file=sys.stderr)
            return 2
        material = mats[mat_name]
    inputs = {"push_n": args.push_n, "rim_mm": args.rim_mm, "peak": args.peak, "k": args.k,
              "material": mat_name}
    fs = validate(p) + input_findings(args.push_n, args.rim_mm, args.peak, args.k)
    result = {"preset": label, "inputs": inputs}
    if not any(f["severity"] == "error" for f in fs):
        r = stress(p, args.push_n, args.rim_mm, args.peak, args.k, material)
        if r["ratios"] and any(v > 1.0 for v in r["ratios"].values()):
            fs.append(finding("CPL101", "warning", "calculated stress is above the entered allowable"))
        result.update(r)
    result["findings"] = fs
    failed = any(f["severity"] == "error" for f in fs)
    if args.format == "json":
        result["notice"] = NOTICE
        print(json.dumps(result))
        return 1 if failed else 0
    if "T_Nm" in result:
        print(f"{label}: T {result['T_Nm']:.1f} N*m | p {result['p_MPa']:.1f} MPa | "
              f"tau_tooth {result['tau_tooth_MPa']:.1f} MPa | tau_shaft {result['tau_shaft_MPa']:.1f} MPa")
        if result["ratios"]:
            q = result["ratios"]
            print(f"  ratios vs {mat_name} (example numbers): bearing {q['bearing']:.2f}, "
                  f"tooth shear {q['tooth_shear']:.2f}, shaft shear {q['shaft_shear']:.2f}")
    for f in fs:
        print(f"  {f['id']} {f['severity']}: {f['message']}")
    print(NOTICE)
    return 1 if failed else 0


def build_parser():
    ap = argparse.ArgumentParser(prog="coupler.py", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="validate a parameter file")
    c.add_argument("file")
    c.set_defaults(fn=cmd_check)
    sub.add_parser("presets", help="validate presets and write the parameter set file").set_defaults(fn=cmd_presets)
    r = sub.add_parser("render", help="render STL and PNG files with OpenSCAD")
    r.add_argument("--only")
    r.set_defaults(fn=cmd_render)
    s = sub.add_parser("stress", help="stress calculator")
    s.add_argument("target")
    s.add_argument("--push-n", type=float, required=True)
    s.add_argument("--rim-mm", type=float, default=265.0)
    s.add_argument("--peak", type=float, default=2.0)
    s.add_argument("--k", type=float, default=0.5)
    s.add_argument("--material")
    s.add_argument("--format", choices=["text", "json"], default="text")
    s.set_defaults(fn=cmd_stress)
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
