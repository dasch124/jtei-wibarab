#!/usr/bin/env python3
"""
xml_to_snippets.py

Reads all XML files in a directory, pretty-prints them (tab-indented),
syntax-highlights them with a Pygments preset style, and writes snippets
in selected formats (HTML, PNG, SVG).

This version uses ONLY Pygments configuration (no custom config.json).

Features:
- --preset: choose a Pygments style (e.g., monokai, github, solarized-dark).
- --outdir: choose output directory (created if missing).
- --formats: select one or more outputs: html,png,svg (comma-separated).
- --scale: PNG resolution scale factor (e.g., 2.0 for 2× “retina”).
- Font fallback for PNG/SVG: tries a list of common monospaced fonts.
- Optional overrides: --font-name, --font-size, --background.
- --list-presets: print available preset names and exit.

Requires:
  pip install pygments pillow
"""

import argparse
import os
import sys
import io
from xml.etree import ElementTree as ET

from pygments import highlight
from pygments.lexers import XmlLexer
from pygments.formatters import HtmlFormatter, ImageFormatter, SvgFormatter
from pygments.styles import get_style_by_name, get_all_styles

from PIL import Image


# ---------- Pretty-print (tabs) ----------
def indent_with_tabs(elem, level=0):
    """Indent XML tree with tabs (in-place)."""
    i = "\n" + ("\t" * level)
    if len(elem):
        if not elem.text or not elem.text.strip():
            elem.text = i + "\t"
        for child in elem:
            indent_with_tabs(child, level + 1)
            if not child.tail or not child.tail.strip():
                child.tail = i + "\t"
        if not elem[-1].tail or not elem[-1].tail.strip():
            elem[-1].tail = i
    else:
        if not elem.text or not elem.text.strip():
            elem.text = ""
        if not elem.tail or not elem.tail.strip():
            elem.tail = i


def pretty_xml_with_tabs(xml_text):
    """Parse and return tab-indented XML string."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        raise RuntimeError(f"XML parse error: {e}") from e
    indent_with_tabs(root, 0)
    return ET.tostring(root, encoding="unicode", short_empty_elements=False)


# ---------- Font fallback helpers ----------
DEFAULT_FONT_CANDIDATES = [
    "Consolas",
    "Menlo",
    "Monaco",
    "DejaVu Sans Mono",
    "Liberation Mono",
    "Courier New",
    "Courier",
]


def choose_image_font(snippet, style_cls, candidates, size_pt, bg):
    """
    Try to render with each candidate font; return the first that works.
    If none work, return None (ImageFormatter will then use its default).
    """
    for name in candidates:
        try:
            fmt = ImageFormatter(
                style=style_cls,
                font_name=name,
                font_size=size_pt,
                image_format="PNG",
                line_numbers=False,
                bg=bg,
            )
            highlight(snippet, XmlLexer(), fmt)  # test render
            return name
        except Exception:
            continue
    return None


# ---------- HTML / PNG / SVG generation ----------
def make_html(snippet, style_cls, font_stack, background, font_size_pt):
    formatter = HtmlFormatter(noclasses=True, style=style_cls, nowrap=True)
    highlighted = highlight(snippet, XmlLexer(), formatter)

    html = f"""<!doctype html>
<meta charset="utf-8">
<title>XML snippet</title>
<style>
  pre {{
    background: {background};
    color: #24292e;
    margin: 0;
    padding: 0;
    font: {font_size_pt}pt/1.45 {font_stack};
    white-space: pre;
    tab-size: 4;
  }}
</style>
<pre>{highlighted}</pre>
"""
    return html


def make_png_bytes(snippet, style_cls, font_candidates, font_name, font_size_pt, background, scale):
    bg = None if str(background).lower() == "transparent" else background

    # Build candidate order: preferred first, then fallbacks (de-duplicated)
    candidates = []
    if font_name:
        candidates.append(font_name)
    for f in font_candidates:
        if f not in candidates:
            candidates.append(f)

    chosen = choose_image_font(snippet, style_cls, candidates, font_size_pt, bg)

    fmt_kwargs = dict(
        style=style_cls,
        font_size=font_size_pt,
        image_format="PNG",
        line_numbers=False,
        bg=bg,
    )
    if chosen:
        fmt_kwargs["font_name"] = chosen

    img_formatter = ImageFormatter(**fmt_kwargs)
    png_raw = highlight(snippet, XmlLexer(), img_formatter)

    if scale and scale != 1.0:
        im = Image.open(io.BytesIO(png_raw))
        w, h = im.size
        im2 = im.resize((int(w * scale), int(h * scale)), resample=Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im2.save(buf, format="PNG")
        return buf.getvalue()

    return png_raw


def make_svg(snippet, style_cls, font_stack, background):
    svg_fmt = SvgFormatter(style=style_cls, fontfamily=font_stack, noclasses=True)
    svg_text = highlight(snippet, XmlLexer(), svg_fmt)

    # Inject background if not transparent
    if str(background).lower() != "transparent":
        svg_text = svg_text.replace(
            "<svg",
            f'<svg style="background:{background}"',
            1
        )
    return svg_text


# ---------- Helpers ----------
def parse_formats(s):
    allowed = {"html", "png", "svg"}
    parts = [p.strip().lower() for p in s.split(",")]
    sel = [p for p in parts if p in allowed]
    if not sel:
        raise ValueError(f"No valid formats selected from: {s}. Choose any of html,png,svg.")
    return sel


def main():
    ap = argparse.ArgumentParser(
        description="Pretty-print XML files to highlighted HTML/PNG/SVG snippets using Pygments presets only."
    )
    ap.add_argument("directory", help="Input directory containing .xml files")
    ap.add_argument(
        "--outdir",
        help="Output directory for generated files (default: input directory)",
        default=None,
    )
    ap.add_argument(
        "--formats",
        help="Comma-separated output formats: html,png,svg (default: html,png)",
        default="html,png",
    )
    ap.add_argument(
        "--preset",
        help="Pygments style preset name (e.g., monokai, github, solarized-dark). Default: default",
        default="default",
    )
    ap.add_argument(
        "--scale",
        type=float,
        help="PNG resolution scale factor (e.g., 2.0 for 2×, default: 1.0)",
        default=1.0,
    )
    ap.add_argument(
        "--font-name",
        help="Preferred monospaced font for PNG/SVG (e.g., Consolas)",
        default=None,
    )
    ap.add_argument(
        "--font-size",
        type=int,
        help="Font size in points (default: 14)",
        default=14,
    )
    ap.add_argument(
        "--font-candidates",
        help="Comma-separated font fallback list (default includes common monospace fonts)",
        default=",".join(DEFAULT_FONT_CANDIDATES),
    )
    ap.add_argument(
        "--background",
        help='Background color (CSS color). Use "transparent" for no background. If omitted, style preset default is used.',
        default=None,
    )
    ap.add_argument(
        "--list-presets",
        action="store_true",
        help="List available Pygments styles and exit",
    )
    args = ap.parse_args()

    if args.list_presets:
        print("\n".join(sorted(get_all_styles())))
        sys.exit(0)

    in_dir = os.path.abspath(args.directory)
    if not os.path.isdir(in_dir):
        print(f"Error: {in_dir} is not a directory", file=sys.stderr)
        sys.exit(1)
    out_dir = os.path.abspath(args.outdir) if args.outdir else in_dir
    os.makedirs(out_dir, exist_ok=True)

    # Build style class from preset
    try:
        style_cls = get_style_by_name(args.preset)
    except Exception as e:
        print(f"Error: unknown preset '{args.preset}'. Try --list-presets to see available styles.", file=sys.stderr)
        sys.exit(1)

    # Background handling: use override if provided; otherwise preset's background_color or transparent
    background = args.background if args.background is not None else getattr(style_cls, "background_color", "transparent")

    # Font stack for HTML/SVG
    font_candidates = [f.strip() for f in args.font_candidates.split(",") if f.strip()]
    font_stack = ", ".join(
        [f'"{f}"' if " " in f else f for f in ( ([args.font_name] if args.font_name else []) + font_candidates )]
        + ['"Lucida Console"', '"Courier New"', "monospace"]
    )

    # Parse formats
    try:
        formats = parse_formats(args.formats)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    # Process files
    for fname in sorted(os.listdir(in_dir)):
        if not fname.lower().endswith(".xml"):
            continue
        in_path = os.path.join(in_dir, fname)
        with open(in_path, "r", encoding="utf-8") as f:
            raw = f.read()

        pretty = pretty_xml_with_tabs(raw)
        base = os.path.splitext(fname)[0]

        if "html" in formats:
            html = make_html(pretty, style_cls, font_stack, background, args.font_size)
            out_html = os.path.join(out_dir, f"{base}.snippet.html")
            with open(out_html, "w", encoding="utf-8") as f:
                f.write(html)
            print(f"Wrote: {out_html}")

        if "png" in formats:
            png_bytes = make_png_bytes(
                pretty,
                style_cls,
                font_candidates,
                args.font_name,
                args.font_size,
                background,
                scale=args.scale,
            )
            out_png = os.path.join(out_dir, f"{base}.snippet.png")
            with open(out_png, "wb") as f:
                f.write(png_bytes)
            print(f"Wrote: {out_png}")

        if "svg" in formats:
            svg_text = make_svg(pretty, style_cls, font_stack, background)
            out_svg = os.path.join(out_dir, f"{base}.snippet.svg")
            with open(out_svg, "w", encoding="utf-8") as f:
                f.write(svg_text)
            print(f"Wrote: {out_svg}")


if __name__ == "__main__":
    main()