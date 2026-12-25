# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools[woff]==4.60.1", "uharfbuzz==0.51.1"]
# ///
"""Writes the outlines of the promotional film's letters (#1180): type.json and mono.json in public/.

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
from fontTools.pens.svgPathPen import SVGPathPen  # ty: ignore[unresolved-import]
from fontTools.pens.recordingPen import DecomposingRecordingPen  # ty: ignore[unresolved-import]
from fontTools.ttLib import TTFont  # ty: ignore[unresolved-import]

HERE = Path(__file__).parent
PACKAGES = HERE / "node_modules/@fontsource-variable"
WIDTHS = (50, 75, 100, 125, 150)
WEIGHTS = (300, 500, 700, 900)
LETTERS = "ACDEHIOPTWYabcdefghijklmnopqrstuvwxyz0123456789.,?-/ "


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
    found = {"em": font["head"].unitsPerEm, "letters": letters}
    (HERE / "public/mono.json").write_text(
        json.dumps(found, separators=(",", ":")), encoding="utf-8"
    )
    print(font["name"].getDebugName(1), len(letters), "letters")


def main(folder: Path) -> None:
    """Take the letters of the font in `folder` and write them for the film."""
    [file] = folder.glob("files/*-latin-standard-normal.woff2")
    font = TTFont(file)
    font.flavor = None
    plain = BytesIO()
    font.save(plain)
    shaper = hb.Font(hb.Face(plain.getvalue()))
    names = font.getBestCmap()
    grid = [{"wdth": width, "wght": weight} for width in WIDTHS for weight in WEIGHTS]
    letters = {letter: {"ops": "", "at": [], "wide": []} for letter in LETTERS}
    kerns: dict[str, list[int]] = {
        pair: [] for pair in map("".join, itertools.product(LETTERS, LETTERS))
    }
    for place in grid:
        glyphs = font.getGlyphSet(location=place)
        for letter, kept in letters.items():
            pen = DecomposingRecordingPen(glyphs)
            glyphs[names[ord(letter)]].draw(pen)
            ops, spots = "", []
            for name, points in pen.value:
                if name == "qCurveTo":
                    # Points between two curves are left out in the font.
                    *controls, end = points
                    for one, two in itertools.pairwise(controls):
                        ops += "Q"
                        spots += [*one, (one[0] + two[0]) / 2, (one[1] + two[1]) / 2]
                    ops += "Q"
                    spots += [*controls[-1], *end]
                else:
                    ops += {"moveTo": "M", "lineTo": "L", "closePath": "Z", "curveTo": "C"}[name]
                    spots += [value for point in points for value in point]
            if kept["ops"] not in ("", ops):
                sys.exit(f"{letter!r} has other curves at {place}")
            kept["ops"] = ops
            kept["at"].append([round(value, 1) for value in spots])
            kept["wide"].append(round(glyphs[names[ord(letter)]].width, 1))
        shaper.set_variations(place)
        for pair, kept in kerns.items():
            text = hb.Buffer()
            text.add_str(pair)
            text.guess_segment_properties()
            hb.shape(shaper, text, {"liga": False, "calt": False})
            alone = letters[pair[0]]["wide"][-1]
            kept.append(
                round(text.glyph_positions[0].x_advance - alone)
                if len(text.glyph_infos) == 2
                else 0
            )
    found = {
        "font": font["name"].getDebugName(1),
        "em": font["head"].unitsPerEm,
        "high": font["OS/2"].sCapHeight,
        "widths": WIDTHS,
        "weights": WEIGHTS,
        "letters": letters,
        "kerns": {pair: kern for pair, kern in kerns.items() if any(abs(k) > 2 for k in kern)},
    }
    (HERE / "public/type.json").write_text(
        json.dumps(found, separators=(",", ":")), encoding="utf-8"
    )
    print(found["font"], len(LETTERS), "letters,", len(found["kerns"]), "pairs")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else PACKAGES / "anybody")
    mono(PACKAGES / "jetbrains-mono")
