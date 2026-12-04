> **WARNING:** This is a design concept for study. It is not load rated and not a medical device. A failed coupler can let a wheel turn free or lock without warning and the user can fall. Do not fit it to a wheelchair in use. A qualified engineer and wheelchair tests decide what is fit to use.

# wheelchair-one-hand-coupler

[![ci](https://github.com/andrew-myers-collab/wheelchair-one-hand-coupler/actions/workflows/ci.yml/badge.svg)](https://github.com/andrew-myers-collab/wheelchair-one-hand-coupler/actions/workflows/ci.yml)

## Problem
A person who can push with one arm only needs both drive wheels to turn together, and the link between the
wheels is a torque-carrying joint. This project models a straight-sided splined axle coupler concept in
OpenSCAD and gives a Python calculator for spline bearing stress, tooth shear, and shaft torsion. It is a
teaching demonstration and is not load rated.

## How a one-arm drive links the wheels (concept only)
One arm turns one handrim. A cross shaft carries that torque to the other wheel so both wheels turn together.
This project models only one end of such a link: a male spline stub and a female spline sleeve with one
set-screw hole. The cross shaft, hubs, handrims, brakes, and release joints are out of scope.

## Quick start
```
python coupler.py presets
python coupler.py stress REF-6x23 --push-n 100 --material DEMO-PRINT-A
python coupler.py check samples/my.json
python coupler.py render            # needs OpenSCAD 2021.01 or newer
python -m unittest discover -s tests -t .
```
Real output:
```
Wrote presets/coupler_presets.json (5 synthetic presets, all valid; 1 warning: SHORT-6x23 CPL013)
REF-6x23: T 53.0 N*m | p 80.1 MPa | tau_tooth 12.0 MPa | tau_shaft 22.2 MPa
  ratios vs DEMO-PRINT-A (example numbers): bearing 4.01, tooth shear 0.80, shaft shear 1.48
  CPL101 warning: calculated stress is above the entered allowable
Demonstration only. Not load rated. Not a medical device.
```
Exit codes: 0 OK (warnings allowed); 1 any CPL error; 2 usage error, unknown preset, or file error.
Python 3.12 or newer, standard library only. `render` prints install help and exits 0 if OpenSCAD is missing.

## Parameters
Lengths in mm, forces in N, torque in N*m (N*mm inside), stress in MPa. The spline axis runs along Z.

| Parameter | Range | Default | Meaning |
|---|---|---|---|
| n_splines | 4..10, even | 6 | number of splines N |
| minor_d | 10..60 | 23 | minor diameter d |
| major_d | minor_d+1..minor_d+12 | 26 | major (outside) diameter D |
| spline_width | 2..12 | 6 | spline width B |
| chamfer | 0..1.0 | 0.3 | chamfer s on each spline edge |
| engage_len | 8..80 | 20 | engaged length L |
| fit_clearance | 0..0.6 | 0.2 | radial and side clearance on the female part (print fit) |
| sleeve_wall | 3..12 | 6 | female sleeve wall outside D |
| set_screw | M4, M5, M6 | M5 | set-screw hole size (tap drill 3.3 / 4.2 / 5.0) |

Presets: REF-6x23 (ISO 14 light series 6 x 23 x 26, B 6), SHORT-6x23, SIX-16, EIGHT-32, FOUR-12. Only
REF-6x23 is an ISO 14 size. The others are synthetic sizes, not from ISO 14.

## Stress method
One stated method. Defaults: R 265 mm, P 2.0, K 0.5.
- Mean diameter `d_s = (D + d) / 2` (mm). Spline height `h = (D - d) / 2`. Bearing height `h_st = h - 2 s`.
- Torque `T = F * R * P` (N*mm). F is the push force on the handrim, R the handrim radius, P a peak factor.
- Tangential force at the mean radius `F_t = 2 * T / d_s` (N).
- K is the fraction of splines that carry load.
- Bearing stress `p = F_t / (N * K * h_st * L)` (MPa).
- Spline root shear `tau_tooth = F_t / (N * K * B * L)` (MPa).
- Shaft torsion at the minor diameter `tau_shaft = 16 * T / (pi * d^3)` (MPa).
- With `--material`, the ratios are `p / allow_bearing`, `tau_tooth / allow_shear`, `tau_shaft / allow_shear`.

The program prints no pass or fail word, by design. Every `stress` output ends with the notice line.
In `--format json` the notice is the `notice` key, so the output stays valid JSON.

## Why the demo plastic fails the numbers
The reference case gives p 80.1 MPa against an example printed-plastic bearing allowable of 20 MPa
(ratio 4.01) and shaft shear 22.2 MPa against 15 MPa (ratio 1.48). The material file holds example
numbers only, not design data. The metal row (120 and 90 MPa) is also an example. Enter your own values.

## Check table
| ID | Level | Meaning |
|---|---|---|
| CPL001-CPL005 | error | unknown key, missing, not a number, out of range, bad choice |
| CPL010 | error | `N * B >= pi * d` (splines do not fit around the minor circle) |
| CPL011 | error | `h_st <= 0` (chamfers remove the bearing face) |
| CPL012 | error | `D - d < 2` (spline too shallow to print) |
| CPL013 | warning | `engage_len < 0.5 * d` |
| CPL014 | warning | `sleeve_wall < 0.25 * d` |
| CPL015 | error | `sleeve_wall <` set-screw nominal size |
| CPL101 | warning | any ratio above 1.0 |
| CPL102 | warning | `K > 0.75` |
| CPL103 | error | F, R, or P <= 0, or K outside (0, 1] |

Deviations from the written spec (it conflicts with its own demo and samples):
- CPL014 compares with `0.25 * d`, not `0.25 * D`. With `D`, the REF preset would warn, but the demo shows one warning only.
- CPL015 uses 1.0 times the nominal size, not 1.5. With 1.5 the default 6 mm wall with M5 would be an error.
- `major_d` may be `minor_d + 1` or more. Otherwise CPL012 (`D - d < 2`) can never fire.
- EIGHT-32 uses `sleeve_wall` 8 so that it gives no CPL014 warning.

## Sample renders
The CI `render` job builds `coupler.scad` with OpenSCAD and uploads the result as an artifact. In the first run on
GitHub Actions (2026-12-04) the job passed: 15 STL files and 5 PNG files. No part was printed or load tested.

## Human verification status
Not done. No person has done these checks yet:
- Hand-check the reference case and one other preset against a mechanical design textbook.
- Print the REF-6x23 coupon and record the fit at clearances 0.1, 0.2, 0.3 mm.
- Measure a printed spline profile with a caliper against the derived dimensions.
- Review the WARNING and README wording with a person who uses a one-arm-drive chair.

## Limits
No fatigue life, no involute splines, no load rating. K is an assumed value. No cross shaft, hub, handrim,
brake, or release joint. No fit to any wheelchair model. Chamfers are 45 degree cuts at the spline tip and a
small flare at the root. ISO 7176-8:2014 is named only to say that this project does not test to it.

## All data is synthetic
Presets, materials, and samples are synthetic example values.

## License
MIT. See `LICENSE`.

## References
1. ISO 14:1982, straight-sided splines for cylindrical shafts, internal centering (designation N x d x D).
2. ISO 7176-8:2014, wheelchairs, static, impact and fatigue strengths (not tested to here).
3. Autodesk Inventor Help 2025, spline formulas and load sharing K 0.5.
4. Torsion of a solid round shaft `tau = 16T / (pi d^3)`: any mechanics of materials textbook.
5. OpenSCAD 2021.01 User Manual.
