import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import unittest

import coupler as C

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BAD = ("safe", "pass", "rated for", "certified", "approved")


def run(*args):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "coupler.py"), *args],
                       capture_output=True, text=True, cwd=ROOT)
    return r.returncode, r.stdout, r.stderr


def ids(findings):
    return sorted(f["id"] for f in findings)


def ref(**kw):
    p = dict(C.DEFAULTS)
    p.update(kw)
    return p


def inv(name):
    return os.path.join(ROOT, "samples", "invalid", name)


class Validation(unittest.TestCase):
    def test_cpl001_unknown_key(self):
        self.assertEqual(ids(C.validate(ref(extra=1))), ["CPL001"])

    def test_cpl002_missing(self):
        p = ref()
        del p["chamfer"]
        self.assertEqual(ids(C.validate(p)), ["CPL002"])

    def test_cpl003_not_number(self):
        self.assertEqual(ids(C.validate(ref(minor_d="abc"))), ["CPL003"])
        self.assertEqual(ids(C.validate(ref(chamfer=True))), ["CPL003"])

    def test_cpl004_range(self):
        self.assertEqual(ids(C.validate(ref(engage_len=200))), ["CPL004"])
        self.assertEqual(ids(C.validate(ref(n_splines=5))), ["CPL004"])
        self.assertEqual(ids(C.validate(ref(major_d=40))), ["CPL004"])

    def test_cpl005_choice(self):
        self.assertEqual(ids(C.validate(ref(set_screw="M8"))), ["CPL005"])

    def _sample(self, name, code):
        code_out, out, _ = run("check", inv(name))
        self.assertEqual(code_out, 1)
        self.assertEqual([l.split(":")[0] for l in out.splitlines()], [code])

    def test_sample_cpl010(self):
        self._sample("cpl010.json", "CPL010")

    def test_sample_cpl011(self):
        self._sample("cpl011.json", "CPL011")

    def test_sample_cpl012(self):
        self._sample("cpl012.json", "CPL012")

    def test_sample_cpl015(self):
        self._sample("cpl015.json", "CPL015")

    def test_sample_cpl014_warning(self):
        code, out, _ = run("check", inv("cpl014_warning.json"))
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("OK"))
        self.assertIn("CPL014:", out)

    def test_cpl013_short_preset(self):
        self.assertEqual(ids(C.validate(C.PRESETS["SHORT-6x23"])), ["CPL013"])

    def test_all_presets_valid(self):
        for name, p in C.PRESETS.items():
            self.assertFalse([f for f in C.validate(p) if f["severity"] == "error"], name)
        self.assertEqual(len(C.PRESETS), 5)


class Geometry(unittest.TestCase):
    def test_derived_values(self):
        g = C.derived(ref())
        self.assertAlmostEqual(g["d_s"], 24.5)
        self.assertAlmostEqual(g["h"], 1.5)
        self.assertAlmostEqual(g["h_st"], 0.9)

    def test_female_clearances(self):
        g = C.derived(ref(fit_clearance=0.3, spline_width=6))
        self.assertAlmostEqual(g["female_minor"], 23.6)
        self.assertAlmostEqual(g["female_major"], 26.6)
        self.assertAlmostEqual(g["female_slot"], 6.6)

    def test_sleeve_od_and_lengths(self):
        g = C.derived(ref())
        self.assertAlmostEqual(g["sleeve_od"], 26 + 0.4 + 12)
        self.assertEqual(g["sleeve_len"], 30)
        self.assertEqual(g["stub_len"], 25)

    def test_bbox_male(self):
        lo, hi = C.expected_bbox(ref(), "male")
        self.assertAlmostEqual(hi[0], 13)
        self.assertAlmostEqual(lo[0], -13)
        self.assertAlmostEqual(hi[2], 25)
        self.assertLess(hi[1], 13)  # a six-spline tip does not reach D/2 on Y

    def test_bbox_female(self):
        lo, hi = C.expected_bbox(ref(), "female")
        self.assertAlmostEqual(hi[0], 19.2)
        self.assertAlmostEqual(hi[2], 30)
        self.assertAlmostEqual(lo[1], -19.2)

    def test_bbox_coupon(self):
        lo, hi = C.expected_bbox(ref(), "coupon")
        self.assertAlmostEqual(hi[2], 8)
        self.assertAlmostEqual(hi[0] - lo[0], 26 + 10 + 38.4)


class Stress(unittest.TestCase):
    def setUp(self):
        self.p = C.PRESETS["REF-6x23"]

    def test_reference_case(self):
        r = C.stress(self.p, 100)
        self.assertAlmostEqual(r["p_MPa"], 80.12, delta=0.01)
        self.assertAlmostEqual(r["tau_tooth_MPa"], 12.02, delta=0.01)
        self.assertAlmostEqual(r["tau_shaft_MPa"], 22.19, delta=0.01)
        self.assertAlmostEqual(r["F_t_N"], 4326.53, delta=0.01)

    def test_torque_units(self):
        r = C.stress(self.p, 100)
        self.assertAlmostEqual(r["T_Nm"], 53.0)
        self.assertAlmostEqual(r["F_t_N"] * r["d_s"] / 2, 53000)  # N*mm

    def test_k_halves_p_doubles(self):
        a = C.stress(self.p, 100, k=0.5)["p_MPa"]
        b = C.stress(self.p, 100, k=0.25)["p_MPa"]
        self.assertAlmostEqual(b / a, 2.0)

    def test_tau_shaft_hand_value(self):
        want = 16 * 53000 / (math.pi * 23 ** 3)
        self.assertAlmostEqual(C.stress(self.p, 100)["tau_shaft_MPa"], want)

    def test_ratios(self):
        mats = json.load(open(os.path.join(ROOT, "samples", "materials.json")))
        q = C.stress(self.p, 100, material=mats["DEMO-PRINT-A"])["ratios"]
        self.assertAlmostEqual(q["bearing"], 4.006, delta=0.001)
        self.assertAlmostEqual(q["tooth_shear"], 0.801, delta=0.001)
        self.assertAlmostEqual(q["shaft_shear"], 1.479, delta=0.001)

    def test_cpl101(self):
        code, out, _ = run("stress", "REF-6x23", "--push-n", "100", "--material", "DEMO-PRINT-A")
        self.assertEqual(code, 0)
        self.assertIn("CPL101 warning: calculated stress is above the entered allowable", out)
        code, out, _ = run("stress", "REF-6x23", "--push-n", "10", "--material", "DEMO-METAL-B")
        self.assertNotIn("CPL101", out)

    def test_cpl102(self):
        code, out, _ = run("stress", "REF-6x23", "--push-n", "100", "--k", "0.9")
        self.assertEqual(code, 0)
        self.assertIn("CPL102", out)

    def test_cpl103(self):
        for extra in (["--push-n", "0"], ["--push-n", "5", "--k", "1.5"],
                      ["--push-n", "5", "--rim-mm", "-1"], ["--push-n", "5", "--peak", "0"]):
            code, out, _ = run("stress", "REF-6x23", *extra)
            self.assertEqual(code, 1, extra)
            self.assertIn("CPL103", out)

    def test_closing_line(self):
        _, out, _ = run("stress", "REF-6x23", "--push-n", "100")
        self.assertEqual(out.splitlines()[-1], C.NOTICE)

    def test_usage_errors(self):
        self.assertEqual(run("stress", "NOPE", "--push-n", "1")[0], 2)
        self.assertEqual(run("stress", "REF-6x23", "--push-n", "1", "--material", "X")[0], 2)
        self.assertEqual(run("check", "missing.json")[0], 2)
        self.assertEqual(run("render", "--only", "NOPE")[0], 2)


class Output(unittest.TestCase):
    def test_json_keys(self):
        _, out, _ = run("stress", "REF-6x23", "--push-n", "100", "--format", "json")
        d = json.loads(out)
        for k in ("preset", "inputs", "T_Nm", "d_s", "h_st", "F_t_N", "p_MPa", "tau_tooth_MPa",
                  "tau_shaft_MPa", "ratios", "findings"):
            self.assertIn(k, d)
        self.assertIsNone(d["ratios"])

    def test_text_line_format(self):
        _, out, _ = run("stress", "REF-6x23", "--push-n", "100")
        self.assertEqual(out.splitlines()[0], "REF-6x23: T 53.0 N*m | p 80.1 MPa | "
                         "tau_tooth 12.0 MPa | tau_shaft 22.2 MPa")

    def test_preset_file_format(self):
        code, out, _ = run("presets")
        self.assertEqual(code, 0)
        self.assertIn("1 warning: SHORT-6x23 CPL013", out)
        with open(os.path.join(ROOT, "presets", "coupler_presets.json"), encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual(d["fileFormatVersion"], "1")
        self.assertEqual(sorted(d["parameterSets"]), sorted(C.PRESETS))
        self.assertEqual(d["parameterSets"]["REF-6x23"]["set_screw"], "M5")

    def test_stl_read_ascii_and_binary(self):
        tris = [((0, 0, 0), (2, 0, 0), (0, 3, 4)), ((1, 1, 1), (2, 2, 2), (-1, 0, 5))]
        with tempfile.TemporaryDirectory() as d:
            a = os.path.join(d, "a.stl")
            with open(a, "w") as f:
                f.write("solid t\n")
                for t in tris:
                    f.write("facet normal 0 0 0\nouter loop\n")
                    for v in t:
                        f.write("vertex %g %g %g\n" % v)
                    f.write("endloop\nendfacet\n")
                f.write("endsolid t\n")
            b = os.path.join(d, "b.stl")
            with open(b, "wb") as f:
                f.write(b"\0" * 80 + struct.pack("<I", len(tris)))
                for t in tris:
                    f.write(struct.pack("<3f", 0, 0, 0))
                    for v in t:
                        f.write(struct.pack("<3f", *v))
                    f.write(b"\0\0")
            want = ((-1, 0, 0), (2, 3, 5))
            self.assertEqual(C.read_stl_bbox(a), want)
            self.assertEqual(C.read_stl_bbox(b), want)
            self.assertTrue(C.bbox_matches(C.read_stl_bbox(a), want))

    def test_no_forbidden_words(self):
        outs = [run("stress", "REF-6x23", "--push-n", "100", "--material", "DEMO-PRINT-A")[1],
                run("stress", "REF-6x23", "--push-n", "100", "--format", "json")[1],
                run("stress", "SHORT-6x23", "--push-n", "0")[1],
                run("presets")[1],
                run("check", inv("cpl014_warning.json"))[1],
                run("check", inv("cpl010.json"))[1],
                open(os.path.join(ROOT, "presets", "coupler_presets.json")).read()]
        for out in outs:
            text = out.replace("Not load rated", "").lower()
            for w in BAD:
                self.assertNotIn(w, text)


class Scad(unittest.TestCase):
    def setUp(self):
        self.src = open(os.path.join(ROOT, "coupler.scad"), encoding="utf-8").read()

    def test_no_minkowski(self):
        self.assertNotIn("minkowski", self.src)

    def test_parts_and_params(self):
        for w in ('part = "male"', '"female"', '"coupon"'):
            self.assertIn(w, self.src)
        for k in C.KEYS:
            self.assertIn(k + " =", self.src)

    def test_readme_warning(self):
        text = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
        self.assertTrue(text.startswith("> **WARNING:** This is a design concept for study."))


if __name__ == "__main__":
    unittest.main()
