// Straight-sided splined axle coupler concept. OpenSCAD 2021.01.
// Teaching demonstration. Not load rated. Not a medical device.
// Spline axis along Z. Lengths in mm.
part = "male";        // "male" | "female" | "coupon"
n_splines = 6;
minor_d = 23;
major_d = 26;
spline_width = 6;
chamfer = 0.3;
engage_len = 20;
fit_clearance = 0.2;
sleeve_wall = 6;
set_screw = "M5";     // "M4" | "M5" | "M6"

$fn = 96;
coupon_len = 8;
coupon_gap = 10;

function screw_hole(s) = s == "M4" ? 3.3 : (s == "M6" ? 5.0 : 4.2);
function sleeve_od() = major_d + 2 * fit_clearance + 2 * sleeve_wall;

// One spline: a square with the two tip corners cut at 45 degrees
// and a small root flare. Built from square() only.
module spline_2d() {
    w = spline_width / 2;
    s = chamfer;
    difference() {
        translate([0, -w]) square([major_d / 2, spline_width]);
        if (s > 0) for (m = [-1, 1])
            translate([major_d / 2, m * w]) rotate(45) square(s * sqrt(2), center = true);
    }
    if (s > 0) for (m = [-1, 1])
        translate([minor_d / 2, m * w]) rotate(45) square(s * sqrt(2), center = true);
}

module male_2d() {
    circle(d = minor_d);
    for (i = [0 : n_splines - 1]) rotate(i * 360 / n_splines) spline_2d();
}

module female_bore_2d() {
    c = fit_clearance;
    circle(d = minor_d + 2 * c);
    for (i = [0 : n_splines - 1])
        rotate(i * 360 / n_splines)
            translate([0, -(spline_width / 2 + c)])
                square([major_d / 2 + c, spline_width + 2 * c]);
}

module male(len) {
    linear_extrude(height = len) male_2d();
}

module female(len, hole = true) {
    difference() {
        cylinder(d = sleeve_od(), h = len);
        translate([0, 0, -1]) linear_extrude(height = len + 2) female_bore_2d();
        // Set-screw hole, radial, 5 mm from the open end (z = 0).
        if (hole)
            translate([0, 0, 5]) rotate([0, 90, 0])
                cylinder(d = screw_hole(set_screw), h = sleeve_od(), $fn = 32);
    }
}

if (part == "male") {
    male(engage_len + 5);
} else if (part == "female") {
    female(engage_len + 10);
} else if (part == "coupon") {
    male(coupon_len);
    translate([major_d / 2 + coupon_gap + sleeve_od() / 2, 0, 0]) female(coupon_len, false);
}
