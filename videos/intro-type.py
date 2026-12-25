# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools[woff]==4.60.1", "uharfbuzz==0.51.1"]
# ///
"""Writes the outlines of the letters in the promotional film (#1180): public/{type,mono}.json.

    uv run videos/intro-type.py [package of a variable font]

The film changes the width and the weight of single letters in every frame. A browser puts letters
on whole pixels, so they would tremble; as curves they don't. Each letter is taken at a grid of
widths and weights, and the film goes in a straight line between those, as the font itself does.
The letters of the terminals are in mono.json, in the two weights a terminal has.
"""

import itertools
import json
import sys
from io import BytesIO
from pathlib import Path

import uharfbuzz as hb  # ty: ignore[unresolved-import] it is only in the script's environment
from fontTools.pens.recordingPen import DecomposingRecordingPen  # ty: ignore[unresolved-import]
from fontTools.pens.svgPathPen import SVGPathPen  # ty: ignore[unresolved-import]
from fontTools.ttLib import TTFont  # ty: ignore[unresolved-import]

HERE = Path(__file__).parent
PACKAGES = HERE / "node_modules/@fontsource-variable"
WIDTHS = (50, 75, 100, 125, 150)
WEIGHTS = (300, 500, 700, 900)
# Kerning below this many units of the font is not seen.
SEEN = 2
LETTERS = "ACDEHIOPTWYabcdefghijklmnopqrstuvwxyz0123456789.,?-/ "


def save(name: str, found: dict) -> None:
    """Write `found` where the film reads it."""
    text = json.dumps(found, separators=(",", ":"))
    (HERE / "public" / name).write_text(text, encoding="utf-8")


def mono(folder: Path) -> None:
    """Write the letters of the terminals. A sign the font doesn't have is left to the browser."""
    [file] = folder.glob("files/*-latin-wght-normal.woff2")
    font = TTFont(file)
    letters: dict[str, list[str]] = {}
    for weight in (400, 700):
        glyphs = font.getGlyphSet(location={"wght": weight})
        for code, name in font.getBestCmap().items():
            pen = SVGPathPen(glyphs)
            glyphs[name].draw(pen)
            letters.setdefault(chr(code), []).append(pen.getCommands())
    save("mono.json", {"em": font["head"].unitsPerEm, "letters": letters})


def outline(glyph: object) -> tuple[str, list[float]]:
    """The curves of a glyph.

    Returns:
        A letter for every step, as in an SVG path, and the numbers of all steps.
    """
    pen = DecomposingRecordingPen(glyph.glyphSet)  # ty: ignore[unresolved-attribute]
    glyph.draw(pen)  # ty: ignore[unresolved-attribute]
    steps, spots = "", []
    for name, points in pen.value:
        if name == "qCurveTo":
            # Points between two curves are left out in the font.
            *controls, end = points
            for one, two in itertools.pairwise(controls):
                steps += "Q"
                spots += [*one, (one[0] + two[0]) / 2, (one[1] + two[1]) / 2]
            steps += "Q"
            spots += [*controls[-1], *end]
        else:
            steps += {"moveTo": "M", "lineTo": "L", "closePath": "Z", "curveTo": "C"}[name]
            spots += [value for point in points for value in point]
    return steps, [round(value, 1) for value in spots]


def kern(shaper: object, pair: str, alone: float) -> int:
    """How much closer the second letter of `pair` is than the width `alone` of the first.

    Returns:
        The difference in units of the font, 0 for a pair with a glyph of its own.
    """
    text = hb.Buffer()
    text.add_str(pair)
    text.guess_segment_properties()
    hb.shape(shaper, text, {"liga": False, "calt": False})
    if len(text.glyph_infos) != len(pair):
        return 0
    return round(text.glyph_positions[0].x_advance - alone)


def main(folder: Path) -> None:
    """Take the letters of the font in `folder` and write them for the film."""
    [file] = folder.glob("files/*-latin-standard-normal.woff2")
    font = TTFont(file)
    font.flavor = None
    plain = BytesIO()
    font.save(plain)
    shaper = hb.Font(hb.Face(plain.getvalue()))
    names = font.getBestCmap()
    letters = {letter: {"ops": "", "at": [], "wide": []} for letter in LETTERS}
    kerns = {one + two: [] for one, two in itertools.product(LETTERS, LETTERS)}
    for width, weight in itertools.product(WIDTHS, WEIGHTS):
        place = {"wdth": width, "wght": weight}
        glyphs = font.getGlyphSet(location=place)
        for letter, kept in letters.items():
            glyph = glyphs[names[ord(letter)]]
            steps, spots = outline(glyph)
            if kept["ops"] not in {"", steps}:
                sys.exit(f"{letter!r} has other curves at {place}")
            kept["ops"] = steps
            kept["at"].append(spots)
            kept["wide"].append(round(glyph.width, 1))
        shaper.set_variations(place)
        for pair, kept in kerns.items():
            kept.append(kern(shaper, pair, letters[pair[0]]["wide"][-1]))
    found = {
        "font": font["name"].getDebugName(1),
        "em": font["head"].unitsPerEm,
        "high": font["OS/2"].sCapHeight,
        "widths": WIDTHS,
        "weights": WEIGHTS,
        "letters": letters,
        "kerns": {pair: kept for pair, kept in kerns.items() if any(abs(k) > SEEN for k in kept)},
    }
    save("type.json", found)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else PACKAGES / "anybody")
    mono(PACKAGES / "jetbrains-mono")
