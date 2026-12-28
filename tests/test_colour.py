"""Tests of tools/ds_colour.py: the colour spaces of DTCG 2025.10 in sRGB."""

import json
import shutil
import subprocess
import unittest

from test_ds import ROOT, colours, ds, srgb

colour = ds.ds_colour
# One colour in every space, the green #008000, from the web platform tests of CSS Color 4
# (css/css-color/<space>-001.html), which browsers are tested with.
GREEN = {
    "srgb-linear": (0, 0.21586, 0), "hsl": (120, 100, 25), "hwb": (120, 0, 49.8039),
    "lab": (46.2775, -47.5621, 48.5837), "lch": (46.2775, 67.9892, 134.3912),
    "oklab": (0.51975, -0.1403, 0.10768), "oklch": (0.51975, 0.17686, 142.495),
    "display-p3": (0.21604, 0.49418, 0.13151), "a98-rgb": (0.281363, 0.498012, 0.116746),
    "prophoto-rgb": (0.230479, 0.395789, 0.129968), "rec2020": (0.3323222, 0.5097924, 0.1917788),
    "xyz": (0.07719, 0.15438, 0.02573), "xyz-d65": (0.07719, 0.15438, 0.02573),
    "xyz-d50": (0.08312, 0.154746, 0.020961),
}
# Hot pink #ff00ff from the examples of the DTCG 2025.10 color module.
PINK = {
    "srgb-linear": (1, 0, 1), "lab": (60.17, 93.54, -60.5), "lch": (60.17, 111.4, 327.11),
    "oklab": (0.701, 0.2746, -0.169), "oklch": (0.7016, 0.3225, 328.363),
    "xyz-d65": (0.5929, 0.2848, 0.9699), "xyz-d50": (0.5791, 0.2831, 0.728),
}
# Asks the pinned Terrazzo, which writes css/tokens.css, for its sRGB form of the colours on stdin.
TERRAZZO = """
import { transformCSSValue } from "./node_modules/@terrazzo/token-tools/dist/css/index.js";
import Color from "./node_modules/colorjs.io/dist/color.js";
const colours = JSON.parse(await new Response(process.stdin).text());
console.log(JSON.stringify(colours.map(([colorSpace, components]) => {
  const css = transformCSSValue({ $type: "color", $value: { colorSpace, components } }, { tokensSet: {} });
  return new Color(css.srgb ?? css).to("srgb").coords;
})));
"""


def steps(rgb):
    return [round(c * 255) for c in rgb]


class Colour(unittest.TestCase):
    def test_every_colour_space_gives_the_known_srgb_colour(self):
        for known, expected in ((GREEN, [0, 128, 0]), (PINK, [255, 0, 255])):
            for space, components in known.items():
                with self.subTest(space, expected=expected):
                    self.assertEqual(steps(colour.clip(colour.to_srgb(space, components))), expected)
        for space in ("okhsv", "lab-d65", "cmyk", None):  # Terrazzo takes the first two, browsers do not
            with self.assertRaisesRegex(ValueError, "no colour space of DTCG"):
                colour.to_srgb(space, (0, 0, 0))

    def test_colours_outside_srgb_are_mapped_as_the_css_output_maps_them(self):
        cases = [("oklch", (lightness / 10, chroma / 20, hue)) for lightness in range(1, 10)
                 for chroma in (1, 3, 5, 7) for hue in range(0, 360, 40)]
        cases += [("rec2020", (r, g, b)) for r in (0, 1) for g in (0, 1) for b in (0, 1)]
        cases += [("lab", (50, 90, -90)), ("lch", (80, 120, 140)), ("oklab", (0.6, -0.3, 0.2))]
        run = subprocess.run([shutil.which("node"), "--input-type=module", "-e", TERRAZZO], cwd=ROOT,
                             input=json.dumps(cases), capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        for (space, components), written in zip(cases, json.loads(run.stdout), strict=True):
            ours = colour.gamut_mapped(colour.to_srgb(space, components))
            self.assertLess(max(abs(a - b) for a, b in zip(ours, written)), 1.5 / 255, (space, components))

    def test_a_hex_fallback_must_match_the_components(self):
        def problems(space, components, hex_value):
            value = {"colorSpace": space, "components": components, "hex": hex_value}
            return ds.colour_problems({"permutations": [colours(fg=value)]})

        self.assertEqual(problems("oklch", [0.51975, 0.17686, 142.495], "#008000"), [])
        self.assertEqual(problems("oklch", [0.52, 0.18, 142], "#008000"), [], "rounded components")
        self.assertEqual(problems("oklab", [0.01, 0, 0], "#010101"), [], "one step near black")
        found = problems("oklch", [0.95, 0.02, 180], "#000000")
        self.assertEqual(len(found), 1)
        self.assertIn("hex #000000 does not match the components (#e1f3ef)", found[0])
        # Outside sRGB the fallback may be clipped, as the examples of DTCG are, or mapped as in CSS.
        self.assertEqual(problems("display-p3", [1, 0, 1], "#ff00ff"), [])
        self.assertEqual(problems("display-p3", [0, 1, 0], "#00ff00"), [])
        self.assertEqual(problems("display-p3", [0, 1, 0], ds.hex_colour(
            colour.gamut_mapped(colour.to_srgb("display-p3", (0, 1, 0))))), [])
        self.assertEqual(len(problems("display-p3", [0, 1, 0], "#00c800")), 1)

    def test_the_lower_ratio_of_the_two_shipped_colours_counts(self):
        # The hex reaches 4.54 : 1 on white. The components, which the CSS ships, are a little lighter.
        near = {"colorSpace": "oklch", "components": [0.575, 0, 0], "hex": "#767676"}
        self.assertEqual(ds.colour_problems({"permutations": [colours(fg=near)]}), [])
        resolved = {"permutations": [colours(fg=near, surface__default=srgb("#ffffff"))]}
        config = {"contrast": {"pairs": [{"foreground": "fg", "background": "surface.default"}]}}
        report, problems = ds.contrast(resolved, {**config, "outputs": ["json", "contrast", "css"]})
        ratio = report["pairs"][0]["permutations"][0]["ratio"]
        self.assertLess(ratio, 4.5)
        self.assertEqual(problems, [
            f"fg on surface.default [default]: {ratio} : 1 is below 4.5 : 1 (text); measured from the components, "
            "which css/tokens.css ships, the hex values reach 4.54 : 1"])
        # Without the css output, products only get the hex.
        report, problems = ds.contrast(resolved, {**config, "outputs": ["json", "contrast", "ts"]})
        self.assertEqual((problems, report["pairs"][0]["permutations"][0]["ratio"]), ([], 4.54))


if __name__ == "__main__":
    unittest.main()
