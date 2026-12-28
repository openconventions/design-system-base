"""The colour spaces of DTCG 2025.10 in sRGB, for the contrast rules of tools/ds.py.

The conversions and the gamut mapping follow CSS Color Module Level 4 (https://www.w3.org/TR/css-color-4/):
section 10.2 with its sample code (`conversions.js`, whose matrices are copied here) and section 13.2 with
the just-noticeable difference 0.02 of ΔEOK. Python standard library only.
"""

import math

D50 = (0.3457 / 0.3585, 1.0, (1.0 - 0.3457 - 0.3585) / 0.3585)
XYZ_TO_SRGB = ((12831 / 3959, -329 / 214, -1974 / 3959),
               (-851781 / 878810, 1648619 / 878810, 36519 / 878810),
               (705 / 12673, -2585 / 12673, 705 / 667))
SRGB_TO_XYZ = ((506752 / 1228815, 87881 / 245763, 12673 / 70218),
               (87098 / 409605, 175762 / 245763, 12673 / 175545),
               (7918 / 409605, 87881 / 737289, 1001167 / 1053270))
P3_TO_XYZ = ((608311 / 1250200, 189793 / 714400, 198249 / 1000160),
             (35783 / 156275, 247089 / 357200, 198249 / 2500400),
             (0, 32229 / 714400, 5220557 / 5000800))
A98_TO_XYZ = ((573536 / 994567, 263643 / 1420810, 187206 / 994567),
              (591459 / 1989134, 6239551 / 9945670, 374412 / 4972835),
              (53769 / 1989134, 351524 / 4972835, 4929758 / 4972835))
REC2020_TO_XYZ = ((63426534 / 99577255, 20160776 / 139408157, 47086771 / 278816314),
                  (26158966 / 99577255, 472592308 / 697040785, 8267143 / 139408157),
                  (0, 19567812 / 697040785, 295819943 / 278816314))
PROPHOTO_TO_XYZ_D50 = ((0.79776664490064230, 0.13518129740053308, 0.03134773412839220),
                       (0.28807482881940130, 0.71183523424187300, 0.00008993693872564),
                       (0, 0, 0.82510460251046020))
D50_TO_D65 = ((0.955473421488075, -0.02309845494876471, 0.06325924320057072),
              (-0.0283697093338637, 1.0099953980813041, 0.021041441191917323),
              (0.012314014864481998, -0.020507649298898964, 1.330365926242124))
XYZ_TO_LMS = ((0.8190224379967030, 0.3619062600528904, -0.1288737815209879),
              (0.0329836539323885, 0.9292868615863434, 0.0361446663506424),
              (0.0481771893596242, 0.2642395317527308, 0.6335478284694309))
LMS_TO_OKLAB = ((0.2104542683093140, 0.7936177747023054, -0.0040720430116193),
                (1.9779985324311684, -2.4285922420485799, 0.4505937096174110),
                (0.0259040424655478, 0.7827717124575296, -0.8086757549230774))
OKLAB_TO_LMS = ((1.0, 0.3963377773761749, 0.2158037573099136),
                (1.0, -0.1055613458156586, -0.0638541728258133),
                (1.0, -0.0894841775298119, -1.2914855480194092))
LMS_TO_XYZ = ((1.2268798758459243, -0.5578149944602171, 0.2813910456659647),
              (-0.0405757452148008, 1.1122868032803170, -0.0717110580655164),
              (-0.0763729366746601, -0.4214933324022432, 1.5869240198367816))
JND = 0.02  # ΔEOK below which CSS Color 4 takes two colours for the same


def times(matrix, vector):
    return [sum(m * v for m, v in zip(row, vector)) for row in matrix]


def signed(power):
    """A transfer function x → |x|^power that keeps the sign, for components outside 0 … 1."""
    return lambda c: math.copysign(abs(c) ** power, c)


def srgb_linear(c):
    return c / 12.92 if abs(c) <= 0.04045 else math.copysign(((abs(c) + 0.055) / 1.055) ** 2.4, c)


def srgb_encoded(c):
    return 12.92 * c if abs(c) <= 0.0031308 else math.copysign(1.055 * abs(c) ** (1 / 2.4) - 0.055, c)


def prophoto_linear(c):
    return c / 16 if abs(c) <= 16 / 512 else math.copysign(abs(c) ** 1.8, c)


def hue_rgb(hue):
    """The sRGB components of a fully saturated colour of a hue in degrees."""
    return [min(max(abs((hue / 60 + shift) % 6 - 3) - 1, 0), 1) for shift in (0, 4, 2)]


def hsl(h, s, l):
    chroma = (1 - abs(2 * l / 100 - 1)) * s / 100
    return [l / 100 + chroma * (c - 0.5) for c in hue_rgb(h)]


def hwb(h, w, b):
    if w + b >= 100:
        return [w / (w + b)] * 3
    return [c * (1 - (w + b) / 100) + w / 100 for c in hue_rgb(h)]


def polar(l, chroma, hue):
    return l, chroma * math.cos(math.radians(hue)), chroma * math.sin(math.radians(hue))


def lab_xyz(l, a, b):
    """CIE Lab (D50) in XYZ (D65)."""
    kappa, epsilon = 24389 / 27, 216 / 24389
    fy = (l + 16) / 116
    f = (fy + a / 500, fy, fy - b / 200)
    xyz = [c ** 3 if c ** 3 > epsilon else (116 * c - 16) / kappa for c in f]
    return times(D50_TO_D65, [c * white for c, white in zip(xyz, D50)])


def oklab_xyz(l, a, b):
    return times(LMS_TO_XYZ, [c ** 3 for c in times(OKLAB_TO_LMS, (l, a, b))])


def rgb_space(matrix, linear):
    return lambda *rgb: times(matrix, [linear(c) for c in rgb])


# The colour spaces of DTCG 2025.10 besides srgb: hsl and hwb are other forms of sRGB, the rest leads
# to XYZ (D65). `xyz` is the CSS name for xyz-d65.
SRGB_FORMS = {"hsl": hsl, "hwb": hwb}
XYZ_SPACES = {
    "srgb-linear": lambda *rgb: times(SRGB_TO_XYZ, rgb),
    "display-p3": rgb_space(P3_TO_XYZ, srgb_linear),
    "a98-rgb": rgb_space(A98_TO_XYZ, signed(563 / 256)),
    "rec2020": rgb_space(REC2020_TO_XYZ, signed(2.4)),
    "prophoto-rgb": lambda *rgb: times(D50_TO_D65, times(PROPHOTO_TO_XYZ_D50, [prophoto_linear(c) for c in rgb])),
    "lab": lab_xyz,
    "lch": lambda *lch: lab_xyz(*polar(*lch)),
    "oklab": oklab_xyz,
    "oklch": lambda *lch: oklab_xyz(*polar(*lch)),
    "xyz": lambda *xyz: xyz,
    "xyz-d65": lambda *xyz: xyz,
    "xyz-d50": lambda *xyz: times(D50_TO_D65, xyz),
}


def to_srgb(space, components):
    """sRGB components of a colour, outside 0 … 1 where sRGB does not have it; ValueError for a colour
    space that DTCG 2025.10 does not have."""
    if space == "srgb":
        return list(components)
    if space in SRGB_FORMS:
        return SRGB_FORMS[space](*components)
    if space not in XYZ_SPACES:
        raise ValueError(f"{space!r} is no colour space of DTCG 2025.10")
    return [srgb_encoded(c) for c in times(XYZ_TO_SRGB, XYZ_SPACES[space](*components))]


def oklab(srgb):
    lms = times(XYZ_TO_LMS, times(SRGB_TO_XYZ, [srgb_linear(c) for c in srgb]))
    return times(LMS_TO_OKLAB, [math.copysign(abs(c) ** (1 / 3), c) for c in lms])


def difference(a, b):
    """ΔEOK of two colours in sRGB components: their distance in OKLab."""
    return math.dist(oklab(a), oklab(b))


def clip(srgb):
    return [min(max(c, 0.0), 1.0) for c in srgb]


def gamut_mapped(srgb):
    """The colour as CSS shows it on an sRGB screen: itself, or the gamut mapping of CSS Color 4, which
    keeps lightness and hue and lowers the chroma until clipping makes no visible difference."""
    if all(-1e-6 <= c <= 1 + 1e-6 for c in srgb):
        return clip(srgb)
    lightness, a, b = oklab(srgb)
    if not 0 < lightness < 1:
        return [float(lightness >= 1)] * 3
    if difference(clip(srgb), srgb) < JND:
        return clip(srgb)
    low, high = 0.0, 1.0  # the part of the chroma that stays
    while high - low > 1e-4:
        part = (low + high) / 2
        current = to_srgb("oklab", (lightness, a * part, b * part))
        if difference(clip(current), current) < JND:
            low = part
        else:
            high = part
    return clip(to_srgb("oklab", (lightness, a * low, b * low)))
