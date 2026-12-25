"""Pixel art for Name Ten: the shield every list gets, and the seal only a god bestows.

Everything is painted on a 64 by 64 grid and scaled up without smoothing, so
the same list always gives the same picture. The signs are emblems, chosen for
what they stood for; nothing here is meant to be read as hieroglyphic text.
"""

from __future__ import annotations

import hashlib
import io
import random
from base64 import b64encode

from PIL import Image, ImageDraw

N = 64
NIGHT = (7, 7, 10)


def seed_of(keys: list[str]) -> int:
    return int(hashlib.sha256("\n".join(sorted(keys)).encode()).hexdigest()[:12], 16)


def _shade(color, factor):
    return tuple(min(255, int(value * factor)) for value in color)


def _stamp(image: Image.Image, rows: list[str], cx: int, cy: int, color, scale: int = 1) -> None:
    left, top = cx - len(rows[0]) * scale // 2, cy - len(rows) * scale // 2
    draw = ImageDraw.Draw(image)
    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            if cell == "X":
                x, y = left + c * scale, top + r * scale
                draw.rectangle([x, y, x + scale - 1, y + scale - 1], fill=color)


# ---- the seal -------------------------------------------------------------------------

PIGMENT = {"lapis": (30, 58, 138), "turquoise": (52, 160, 156), "gold": (227, 179, 65), "carnelian": (176, 62, 38),
           "malachite": (36, 112, 74), "ebony": (24, 21, 27), "bone": (240, 232, 212), "ochre": (190, 122, 44)}
BEADS = ["lapis", "turquoise", "gold", "carnelian", "malachite", "bone", "ochre"]

SIGNS = {  # small signs for the runner-up claim
    "moon": ["XX......XX", "XXX....XXX", ".XXX..XXX.", "..XXXXXX..", "....XX...."],
    "star": ["....XX....", "....XX....", "XXXXXXXXXX", "..XXXXXX..", "..XX..XX..", ".XX....XX."],
    "djed": ["XXXXXXXX", "........", "XXXXXXXX", "........", "XXXXXXXX", "...XX...", "...XX...", ".XXXXXX."],
    "ankh": ["..XXXX..", "..X..X..", "..X..X..", "...XX...", "XXXXXXXX", "...XX...", "...XX...", "...XX..."],
    "feather": ["...XX...", "..XXXX..", "..XXXX..", "..XXXX..", "..XXX...", "...XX...", "...X....", "...X...."],
    "sun": ["..XXXX..", ".XXXXXX.", "XXXXXXXX", "XXXXXXXX", ".XXXXXX.", "..XXXX.."],
    "lotus": ["...XX...", "X..XX..X", "XX.XX.XX", "XXXXXXXX", ".XXXXXX.", "...XX...", "...XX..."],
    "eye": ["..XXXXXX..", "XX..XX..XX", "X...XX...X", "XX..XX..XX", "..XXXXXX..", "...X..X...", "..XX...XX."],
    "was": [".XXX..", "XXXX..", "..XX..", "..XX..", "..XX..", "..XX..", "..XX..", ".X..X."],
}


def _thoth(d, ink, lit):  # an ibis, his bird, under the moon
    d.arc([24, 5, 39, 17], 10, 170, fill=lit, width=2)
    d.ellipse([28, 5, 35, 12], fill=lit)
    d.ellipse([25, 19, 31, 24], fill=ink)
    d.line([(25, 22), (21, 25), (19, 30)], fill=ink, width=1)
    d.line([(26, 22), (22, 25), (20, 29)], fill=ink, width=1)
    d.line([(30, 23), (32, 27), (30, 31)], fill=ink, width=2)
    d.ellipse([28, 28, 43, 37], fill=ink)
    d.polygon([(39, 29), (46, 37), (40, 37)], fill=lit)
    d.line([(34, 37), (34, 43), (31, 43)], fill=ink)
    d.line([(38, 37), (38, 43), (35, 43)], fill=ink)


def _seshat(d, ink, lit):  # the seven-pointed sign she wears, under inverted horns
    d.line([(32, 20), (32, 43)], fill=ink, width=2)
    for x, y in ((32, 12), (25, 15), (39, 15), (22, 22), (42, 22), (26, 29), (38, 29)):
        d.line([(32, 21), (x, y)], fill=ink, width=2)
    d.ellipse([30, 19, 34, 23], fill=lit)
    d.arc([21, 6, 43, 28], 195, 345, fill=lit, width=2)


def _ptah(d, ink, lit):  # his sceptre: was, djed and ankh in one
    d.rectangle([31, 12, 32, 43], fill=ink)
    d.polygon([(26, 11), (32, 7), (37, 10), (37, 13), (30, 13), (26, 14)], fill=ink)
    d.rectangle([36, 6, 37, 9], fill=ink)
    for y in (17, 21, 25):
        d.rectangle([24, y, 39, y + 1], fill=lit)
    d.ellipse([27, 28, 36, 36], outline=lit, width=2)
    d.rectangle([24, 37, 39, 38], fill=lit)
    d.line([(29, 43), (31, 40)], fill=ink)
    d.line([(34, 43), (32, 40)], fill=ink)


def _isis(d, ink, lit):  # the throne that writes her name, between open wings
    d.polygon([(27, 12), (31, 12), (31, 24), (38, 24), (38, 33), (27, 33)], fill=ink)
    d.rectangle([33, 27, 36, 31], fill=lit)
    for i in range(4):
        d.line([(25, 35 + i * 2), (18 + i, 25 + i * 4)], fill=lit)
        d.line([(39, 35 + i * 2), (46 - i, 25 + i * 4)], fill=lit)
    d.rectangle([25, 35, 39, 36], fill=ink)
    d.rectangle([28, 38, 36, 39], fill=ink)
    d.rectangle([31, 41, 33, 42], fill=ink)


def _osiris(d, ink, lit):  # the crook and flail, crossed under the white crown
    d.polygon([(28, 22), (36, 22), (35, 14), (33, 9), (31, 9), (29, 14)], fill=lit)
    d.ellipse([30, 6, 34, 10], fill=lit)
    d.line([(24, 43), (38, 27)], fill=ink, width=2)
    d.arc([36, 21, 43, 29], 150, 20, fill=ink, width=2)
    d.line([(40, 43), (26, 27)], fill=ink, width=2)
    for x in (20, 23, 26):
        d.line([(26, 27), (x, 35)], fill=ink)
        d.point((x, 36), fill=lit)


def _sekhmet(d, ink, lit):  # a lioness's face under the sun disc
    d.ellipse([26, 5, 37, 16], fill=lit)
    d.ellipse([20, 17, 26, 23], fill=ink)
    d.ellipse([37, 17, 43, 23], fill=ink)
    d.polygon([(22, 20), (41, 20), (43, 29), (37, 39), (32, 42), (26, 39), (20, 29)], fill=ink)
    d.rectangle([25, 27, 28, 28], fill=NIGHT)
    d.rectangle([35, 27, 38, 28], fill=NIGHT)
    d.polygon([(30, 32), (33, 32), (32, 34), (31, 34)], fill=NIGHT)
    d.line([(31, 34), (31, 37)], fill=NIGHT)
    d.line([(28, 38), (35, 38)], fill=NIGHT)


def _hathor(d, ink, lit):  # a sistrum, her rattle, with cow horns and sun
    d.arc([21, 1, 42, 19], 15, 165, fill=ink, width=2)
    d.ellipse([28, 6, 35, 13], fill=lit)
    d.arc([25, 18, 38, 36], 180, 360, fill=ink, width=2)
    d.line([(25, 27), (25, 33)], fill=ink, width=2)
    d.line([(37, 27), (37, 33)], fill=ink, width=2)
    for y in (24, 28):
        d.line([(22, y), (41, y)], fill=lit)
    d.rectangle([25, 32, 38, 34], fill=ink)
    d.rectangle([30, 35, 33, 43], fill=ink)


def _horus(d, ink, lit):  # the falcon, wearing the double crown's height
    d.polygon([(30, 14), (30, 6), (33, 4), (34, 14)], fill=lit)
    d.ellipse([27, 13, 37, 22], fill=ink)
    d.polygon([(28, 17), (24, 20), (28, 21)], fill=lit)
    d.point((30, 17), fill=NIGHT)
    d.polygon([(28, 20), (37, 19), (42, 30), (43, 43), (38, 38), (31, 37), (27, 29)], fill=ink)
    d.line([(35, 24), (41, 38)], fill=lit)
    d.line([(33, 26), (38, 36)], fill=lit)
    d.line([(32, 37), (32, 42), (28, 42)], fill=ink)
    d.line([(36, 38), (36, 42), (33, 42)], fill=ink)


def _set(d, ink, lit):  # the Set animal: square ears, curved snout
    d.polygon([(33, 17), (31, 5), (35, 5), (37, 17)], fill=ink)
    d.polygon([(38, 18), (40, 6), (44, 7), (41, 20)], fill=ink)
    d.polygon([(30, 17), (42, 17), (43, 28), (40, 42), (29, 42), (32, 29), (28, 26)], fill=ink)
    d.line([(31, 21), (25, 24), (21, 30), (21, 34)], fill=ink, width=4)
    d.rectangle([33, 20, 35, 21], fill=lit)
    d.rectangle([29, 39, 41, 40], fill=lit)
    d.rectangle([31, 35, 41, 36], fill=lit)


def _amun(d, ink, lit):  # his two tall plumes over a hidden, empty face
    for x in (24, 33):
        d.polygon([(x, 27), (x, 9), (x + 3, 5), (x + 7, 9), (x + 7, 27)], fill=ink)
        d.line([(x + 3, 9), (x + 3, 26)], fill=lit)
    d.rectangle([22, 28, 42, 31], fill=lit)
    d.arc([23, 24, 41, 43], 0, 180, fill=ink, width=2)


GOD_ART = {  # painter, frame, field choices, ink, highlight, the small sign other lists carry for this claim
    "thoth": (_thoth, "cartouche", ("lapis", "malachite"), "bone", "gold", "moon"),
    "seshat": (_seshat, "stela", ("malachite", "lapis"), "gold", "bone", "star"),
    "ptah": (_ptah, "pylon", ("malachite", "lapis"), "gold", "bone", "djed"),
    "isis": (_isis, "cartouche", ("carnelian", "lapis"), "gold", "turquoise", "ankh"),
    "osiris": (_osiris, "stela", ("malachite", "ebony"), "gold", "bone", "feather"),
    "sekhmet": (_sekhmet, "stela", ("carnelian", "ebony"), "gold", "bone", "sun"),
    "hathor": (_hathor, "cartouche", ("turquoise", "carnelian"), "bone", "gold", "lotus"),
    "horus": (_horus, "pylon", ("lapis", "carnelian"), "gold", "bone", "eye"),
    "set": (_set, "pylon", ("ebony", "carnelian"), "ochre", "bone", "was"),
    "amun": (_amun, "cartouche", ("ebony", "lapis"), "gold", "turquoise", "sun"),
}


def _frame(kind: str) -> Image.Image:
    mask = Image.new("1", (N, N))
    draw = ImageDraw.Draw(mask)
    if kind == "cartouche":
        draw.rounded_rectangle([13, 1, 50, 56], radius=18, fill=1)
    elif kind == "stela":
        draw.pieslice([10, 1, 53, 44], 180, 360, fill=1)
        draw.rectangle([10, 22, 53, 56], fill=1)
    else:
        draw.polygon([(16, 1), (47, 1), (53, 56), (10, 56)], fill=1)
    return mask


def _rim(mask: Image.Image, depth: int):
    px = mask.load()
    for y in range(N):
        for x in range(N):
            if px[x, y] and any(not (0 <= x + dx < N and 0 <= y + dy < N and px[x + dx, y + dy])
                                for dx in (-depth, 0, depth) for dy in (-depth, 0, depth)):
                yield x, y


def seal(god: str, keys: list[str], second: str | None = None) -> Image.Image:
    """The seal of a god, with one bead in the base for each of the ten books."""
    paint, frame, fields, ink, lit, _ = GOD_ART[god]
    rnd = random.Random(seed_of(keys))
    field, gold = PIGMENT[rnd.choice(fields)], PIGMENT["gold"]
    step, shift = rnd.choice((3, 4, 5)), rnd.randrange(5)
    image = Image.new("RGB", (N, N), NIGHT)
    px, mask = image.load(), _frame(frame)
    inside = mask.load()
    for y in range(N):
        for x in range(N):
            if inside[x, y]:
                px[x, y] = _shade(field, .84) if (x + shift) % step == 0 and (y + shift) % step == 0 else field
    for x, y in _rim(mask, 2):
        px[x, y] = _shade(field, .6)
    for x, y in _rim(mask, 1):
        px[x, y] = gold if (x + y) % 3 else _shade(gold, .65)  # the twisted rope
    paint(ImageDraw.Draw(image), PIGMENT[ink], PIGMENT[lit])
    if second in GOD_ART and second != god:
        _stamp(image, SIGNS[GOD_ART[second][5]], 32, 49, PIGMENT[lit])
    draw = ImageDraw.Draw(image)
    draw.rectangle([10, 57, 53, 62], fill=gold)
    draw.rectangle([11, 58, 52, 61], fill=NIGHT)
    for index, key in enumerate(sorted(keys)):
        color = PIGMENT[BEADS[int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) % len(BEADS)]]
        draw.rectangle([12 + index * 4, 58, 14 + index * 4, 61], fill=color)
    return image


# ---- the shield -----------------------------------------------------------------------

TINCTURES = {"or": (227, 179, 65), "argent": (236, 230, 214), "gules": (176, 46, 38), "azure": (38, 78, 150),
             "vert": (42, 112, 72), "sable": (22, 20, 26), "purpure": (108, 52, 120)}
METALS = ("or", "argent")
COLOURS = ("gules", "azure", "vert", "sable", "purpure")
DIVISIONS = {"plain": "", "per_pale": "Per pale ", "per_fess": "Per fess ", "per_bend": "Per bend ",
             "quarterly": "Quarterly ", "per_chevron": "Per chevron ", "per_saltire": "Per saltire "}
CHARGES = {
    "book": [".XXXXX..XXXXX.", "X.....XX.....X", "X.XXX.XX.XXX.X", "X.....XX.....X", "X.XXX.XX.XXX.X",
             "X.....XX.....X", "X.XXX.XX.XXX.X", "X.....XX.....X", ".XXXXXXXXXXXX.", "......XX......"],
    "eye": ["....XXXXXX....", "..XX......XX..", ".X...XXXX...X.", "X...XX..XX...X", "X..XX.XX.XX..X",
            "X..XX.XX.XX..X", "X...XX..XX...X", ".X...XXXX...X.", "..XX......XX..", "....XXXXXX...."],
    "tower": ["XX.XX..XX.XX", "XXXXXXXXXXXX", ".XXXXXXXXXX.", ".XXXXXXXXXX.", ".XXX.XX.XXX.", ".XXXXXXXXXX.",
              ".XXXXXXXXXX.", ".XXXX..XXXX.", ".XXX....XXX.", ".XXX....XXX.", "XXXX....XXXX"],
    "flame": [".....X......", "....XX......", "....XXX.....", "...XXXX..X..", "..XXXXXX.X..", "..XXX.XXXX..",
              ".XXX...XXXX.", ".XX..X..XXX.", ".XX.XXX..XX.", ".XX.XXX..XX.", "..XXXXXXXX..", "...XXXXXX..."],
    "star": [".....XX.....", ".....XX.....", "....XXXX....", "XXXXXXXXXXXX", ".XXXXXXXXXX.", "..XXXXXXXX..",
             "...XXXXXX...", "..XXXXXXXX..", "..XXX..XXX..", ".XX......XX.", "XX........XX"],
    "key": [".XXXX...", "XX..XX..", "X....X..", "XX..XX..", ".XXXX...", "..XX....", "..XX....", "..XXXX..",
            "..XX....", "..XXXX..", "..XX...."],
    "crescent": ["....XXXX..", "..XXXX....", ".XXX......", ".XX.......", "XXX.......", "XXX.......", ".XX.......",
                 ".XXX......", "..XXXX....", "....XXXX.."],
    "tree": ["....XXXX....", "..XXXXXXXX..", ".XXXX.XXXXX.", "XXXXXXXX.XXX", "XX.XXXXXXXXX", ".XXXXXXXXXX.",
             "...XXXXXX...", ".....XX.....", ".....XX.....", ".....XX.....", "...XXXXXX..."],
}


def check_blazon(raw) -> dict | None:
    """A drawable blazon, or None. Charges must contrast with the field: metal on colour."""
    if not isinstance(raw, dict):
        return None
    field, charges = raw.get("field"), raw.get("charges")
    if not isinstance(field, list) or not isinstance(charges, list) or not 1 <= len(charges) <= 3:
        return None
    if not all(isinstance(value, str) for value in [*field, *charges]) or not set(charges) <= set(CHARGES):
        return None
    division, tincture = raw.get("division"), raw.get("tincture")
    if not isinstance(division, str) or division not in DIVISIONS or tincture not in METALS:
        return None
    if len(field) != (1 if division == "plain" else 2) or len(set(field)) != len(field) or not set(field) <= set(COLOURS):
        return None
    return {"division": division, "field": field, "charges": charges, "tincture": tincture}


def fallback_blazon(keys: list[str]) -> dict:
    rnd = random.Random(seed_of(keys))
    division = rnd.choice(list(DIVISIONS))
    return {"division": division, "field": rnd.sample(COLOURS, 1 if division == "plain" else 2),
            "charges": rnd.sample(list(CHARGES), rnd.choice((1, 1, 3))), "tincture": rnd.choice(METALS)}


def blazon_text(blazon: dict) -> str:
    names = [("an " if charge[0] in "aeiou" else "a ") + charge for charge in blazon["charges"]]
    listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    field = " and ".join(blazon["field"])
    start = DIVISIONS[blazon["division"]] + field
    return f"{start[0].upper()}{start[1:]}, {listed} {blazon['tincture'].replace('or', 'Or')}"


def _side(kind: str, x: int, y: int) -> int:
    cx, cy = 31.5, 29.5
    return {"plain": 0, "per_pale": x > cx, "per_fess": y > cy, "per_bend": y - 4 > x - 6,
            "quarterly": (x > cx) != (y > cy), "per_chevron": y > cy - 10 + abs(x - cx) * .9,
            "per_saltire": abs(x - cx) > abs(y - cy)}[kind]


def shield(blazon: dict, keys: list[str]) -> Image.Image:
    rnd = random.Random(seed_of(keys))
    step, shift = rnd.choice((3, 4, 5)), rnd.randrange(5)
    mask = Image.new("1", (N, N))
    ImageDraw.Draw(mask).polygon([(6, 3), (57, 3), (57, 36), (52, 45), (43, 53), (32, 60), (31, 60), (20, 53),
                                  (11, 45), (6, 36)], fill=1)
    image, inside = Image.new("RGB", (N, N), NIGHT), mask.load()
    px = image.load()
    field = [TINCTURES[name] for name in blazon["field"]]
    for y in range(N):
        for x in range(N):
            if inside[x, y]:
                color = field[int(_side(blazon["division"], x, y))]
                px[x, y] = _shade(color, .82) if (x + shift) % step == 0 and (y + shift) % step == 0 else color
    metal = TINCTURES[blazon["tincture"]]
    for depth, factor in ((2, 1), (1, .8)):
        for x, y in _rim(mask, depth):
            px[x, y] = _shade(metal, factor)
    spots = {1: [(32, 29)], 2: [(20, 27), (44, 27)], 3: [(20, 20), (44, 20), (32, 41)]}[len(blazon["charges"])]
    for (cx, cy), charge in zip(spots, blazon["charges"]):
        _stamp(image, CHARGES[charge], cx, cy, metal, 2 if len(spots) == 1 else 1)
    return image


def png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def data_url(image: Image.Image) -> str:
    return "data:image/png;base64," + b64encode(png(image)).decode()
