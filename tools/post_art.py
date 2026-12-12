#!/usr/bin/env python3
"""Draws the artwork for each post: one 1200x630 PNG per post in
assets/images/art/: a lineage graph. Source streams feed layers of tables,
and one path from a source to a published table, the audit trail, is traced
in the topic colour. No paint splatter, drips, glows, dots or rings: next to
the portrait they read as blood or a gun sight.

Hugo turns each PNG into the post's list thumbnail, its header image and its
share image (layouts/_partials/art/). Each post also gets NAME.paper.png, the same drawing in
dark ink on paper, which the light theme shows instead. The PNGs are committed, so a Hugo build
needs nothing but Hugo; the deploy workflow also runs this script first, so a
post pushed without its art still gets it.

A post's picture is seeded by its slug (front matter `slug`, else the file or
bundle name), so editing the title never changes it. The path colour comes
from the post's tags (see TOPICS). Front matter can override both:

    art:
      seed: "any text"     # a different composition
      color: "#4fd6ec"     # colour of the traced path
      accent: "#f2c14e"    # colour of the records in transit

Posts with `cover.image` keep their own image and get no art.

    python tools/post_art.py              draw art that is missing or out of date
    python tools/post_art.py --force      redraw everything
    python tools/post_art.py --preview "A title" --tags finance -o out.png

Standard library only (Python 3.9+), so no Pillow or numpy is needed.
"""

import argparse
import json
import math
import re
import struct
import sys
import time
import zlib
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content" / "posts"
OUT = ROOT / "assets" / "images" / "art"
MANIFEST = OUT / "manifest.json"

# Bump after changing the drawing code to redraw every post.
VERSION = 4

W, H = 1200, 630
BACKGROUND = "#0b0c0f"
INK = "#eceae4"
# The paper version (light theme): the same drawing in dark ink on the light
# page colour, with the grey strokes heavier, since thin dark lines on paper
# read fainter than thin light lines on ink.
PAPER, PAPER_INK = "#f3f0e8", "#131313"
RED, CYAN, GOLD = "#ff3b2b", "#4fd6ec", "#f2c14e"

# Path colour and in-transit colour per topic. The first topic that
# shares a tag with the post wins; posts with none of these tags get DEFAULT.
# `label` is the line above the title on the share image.
TOPICS = [
    {"name": "gxp", "label": "GxP · Databricks", "color": RED, "accent": CYAN,
     "tags": {"gxp", "data-integrity", "alcoa", "part-11", "validation", "csv",
              "compliance", "healthcare", "life-sciences", "hcls"}},
    {"name": "finance", "label": "Finance · Databricks", "color": GOLD, "accent": CYAN,
     "tags": {"finance", "banking", "reconciliation", "sox", "risk", "regulatory-reporting"}},
    {"name": "lakehouse", "label": "Lakehouse · Databricks", "color": CYAN, "accent": GOLD,
     "tags": {"delta-lake", "delta", "lakehouse", "medallion", "unity-catalog", "lakeflow",
              "spark", "databricks"}},
]
DEFAULT = {"name": "default", "label": "Databricks", "color": RED, "accent": CYAN}

M32 = 0xFFFFFFFF


# ---------------------------------------------------------------- randomness

def make_rng(text):
    """mulberry32, as in hero-art.js, seeded with the FNV-1a hash of `text`."""
    state = 0x811C9DC5
    for byte in text.encode("utf-8"):
        state = ((state ^ byte) * 0x01000193) & M32

    def rnd():
        nonlocal state
        state = (state + 0x6D2B79F5) & M32
        t = ((state ^ (state >> 15)) * (1 | state)) & M32
        t = ((t + ((t ^ (t >> 7)) * (61 | t))) & M32) ^ t
        return ((t ^ (t >> 14)) & M32) / 4294967296

    return rnd


def gauss(rnd):
    return (rnd() + rnd() + rnd() + rnd() - 2) / 2


def lerp(a, b, t):
    return a + (b - a) * t


def clamp(v, lo, hi):
    return min(hi, max(lo, v))


def hex_rgb(value):
    h = value.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


# ----------------------------------------------------------------- rendering

class Mask(dict):
    """Anti-aliased coverage of one colour, keyed by pixel index, so a shape
    built from many pieces is composited once. `add` compounds overlapping
    alpha like repeated paint; `union` keeps the strongest, so a stroke drawn
    as many short segments has no darker joints."""

    def __init__(self, w, h):
        super().__init__()
        self.w, self.h = w, h

    def add(self, i, a):
        m = self.get(i, 0.0)
        self[i] = m + a - m * a

    def union(self, i, a):
        if a > self.get(i, 0.0):
            self[i] = a

    def square(self, x, y, s, a):
        """fillRect(x, y, s, s), weighted by how much of each pixel it covers."""
        w, h = self.w, self.h
        for py in range(max(0, int(y)), min(h, int(math.ceil(y + s)))):
            cy = min(py + 1, y + s) - max(py, y)
            if cy <= 0:
                continue
            row = py * w
            for px in range(max(0, int(x)), min(w, int(math.ceil(x + s)))):
                cx = min(px + 1, x + s) - max(px, x)
                if cx > 0:
                    self.add(row + px, a * cx * cy)

    def disc(self, cx, cy, rad, a, union=False, soft=1.0):
        """A filled circle whose edge fades over `soft` pixels."""
        put = self.union if union else self.add
        if rad < 0.7:
            return self.square(cx - rad, cy - rad, rad * 2, a * math.pi / 4)
        w, h = self.w, self.h
        outer = rad + soft / 2
        for py in range(max(0, int(cy - outer)), min(h, int(cy + outer) + 1)):
            dy = py + 0.5 - cy
            span = outer * outer - dy * dy
            if span <= 0:
                continue
            span = math.sqrt(span)
            row = py * w
            for px in range(max(0, int(cx - span)), min(w, int(cx + span) + 1)):
                dx = px + 0.5 - cx
                cov = (outer - math.sqrt(dx * dx + dy * dy)) / soft
                if cov > 0:
                    put(row + px, a * (cov if cov < 1 else 1.0))

    def ellipse(self, cx, cy, rx, ry, rot, a):
        if rx < 0.7 and ry < 0.7:
            return self.disc(cx, cy, math.sqrt(rx * ry), a)
        w, h = self.w, self.h
        c, s = math.cos(rot), math.sin(rot)
        reach = max(rx, ry) + 1
        thin = min(rx, ry)
        for py in range(max(0, int(cy - reach)), min(h, int(cy + reach) + 1)):
            dy = py + 0.5 - cy
            row = py * w
            for px in range(max(0, int(cx - reach)), min(w, int(cx + reach) + 1)):
                dx = px + 0.5 - cx
                u, v = (dx * c + dy * s) / rx, (dy * c - dx * s) / ry
                cov = (1 - math.sqrt(u * u + v * v)) * thin + 0.5
                if cov > 0:
                    self.add(row + px, a * (cov if cov < 1 else 1.0))

    def segment(self, ax, ay, bx, by, width, a):
        """A line from a to b with round ends. Lines thinner than a pixel get
        proportionally fainter instead of thinner."""
        w, h = self.w, self.h
        half = max(width, 1.0) / 2
        fade = min(width, 1.0)
        vx, vy = bx - ax, by - ay
        length2 = vx * vx + vy * vy or 1e-9
        reach = half + 1
        for py in range(max(0, int(min(ay, by) - reach)), min(h, int(max(ay, by) + reach) + 1)):
            qy = py + 0.5 - ay
            row = py * w
            for px in range(max(0, int(min(ax, bx) - reach)), min(w, int(max(ax, bx) + reach) + 1)):
                qx = px + 0.5 - ax
                t = (qx * vx + qy * vy) / length2
                t = 0.0 if t < 0 else 1.0 if t > 1 else t
                dx, dy = qx - t * vx, qy - t * vy
                cov = half + 0.5 - math.sqrt(dx * dx + dy * dy)
                if cov > 0:
                    self.union(row + px, a * fade * (cov if cov < 1 else 1.0))

    def polyline(self, pts, width, a=1.0, alphas=None, widths=None):
        for k in range(len(pts) - 1):
            self.segment(pts[k][0], pts[k][1], pts[k + 1][0], pts[k + 1][1],
                         widths[k] if widths else width, alphas[k] if alphas else a)


class Canvas:
    def __init__(self, w, h, background):
        self.w, self.h = w, h
        self.channels = [array("f", [float(c)]) * (w * h) for c in hex_rgb(background)]

    def mask(self):
        return Mask(self.w, self.h)

    def paint(self, mask, color, alpha=1.0):
        r, g, b = self.channels
        cr, cg, cb = hex_rgb(color)
        for i, a in mask.items():
            a *= alpha
            r[i] += (cr - r[i]) * a
            g[i] += (cg - g[i]) * a
            b[i] += (cb - b[i]) * a

    def png(self):
        w, h = self.w, self.h
        rgb = bytearray(w * h * 3)
        for c, channel in enumerate(self.channels):
            rgb[c::3] = bytes(int(v + 0.5) for v in channel)
        stride = w * 3
        raw = b"".join(b"\x00" + rgb[y * stride:(y + 1) * stride] for y in range(h))

        def chunk(tag, data):
            return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & M32)

        return (b"\x89PNG\r\n\x1a\n"
                + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9))
                + chunk(b"IEND", b""))


def spline(pts, steps=24):
    """Catmull-Rom spline through the points, sampled into a polyline."""
    out = []
    for i in range(len(pts) - 1):
        p0, p1, p2 = pts[max(i - 1, 0)], pts[i], pts[i + 1]
        p3 = pts[i + 2] if i + 2 < len(pts) else p2
        for s in range(steps):
            t = s / steps
            t2, t3 = t * t, t * t * t
            out.append(tuple(
                0.5 * (2 * p1[k] + (-p0[k] + p2[k]) * t
                       + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                       + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                for k in (0, 1)))
    out.append(tuple(pts[-1]))
    return out


# ------------------------------------------------------------------- drawing

def bezier(p0, p1, p2, p3, steps=40):
    """A cubic Bezier as a polyline: a clean S-curve with no overshoot."""
    pts = []
    for k in range(steps + 1):
        t = k / steps
        u = 1 - t
        a, b, c, d = u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t
        pts.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                    a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return pts


def table(canvas, x, y, s, color, alpha, filled):
    """A table in the graph: a small square, hollow unless it is on the
    traced path. Squares, not dots or rings, so nothing reads as a target."""
    m = canvas.mask()
    if filled:
        m.square(x - s / 2, y - s / 2, s, 1.0)
    else:
        h = s / 2
        corners = [(x - h, y - h), (x + h, y - h), (x + h, y + h), (x - h, y + h)]
        for i in range(4):
            (ax, ay), (bx, by) = corners[i], corners[(i + 1) % 4]
            m.segment(ax, ay, bx, by, 1.4, 1.0)
    canvas.paint(m, color, alpha)


def compose(seed, color, accent, w=W, h=H, paper=False):
    """A lineage graph. Source streams run in from the left to raw tables,
    which feed refined tables and, at the right, the published ones. One path
    from a source to a published table is traced in the topic colour: the
    audit trail. The graph stays on the right, clear of the share image's
    text column and inside the card thumbnail's crop."""
    rnd = make_rng(seed)
    canvas = Canvas(w, h, PAPER if paper else BACKGROUND)
    ink = PAPER_INK if paper else INK
    # Quiet strokes: edges, source streams, tables
    q_edge, q_stream, q_table = (0.55, 0.45, 0.9) if paper else (0.18, 0.15, 0.45)
    # and drawn a little thicker, so they survive the thumbnail's scale-down
    lw = 1.5 if paper else 1.0
    if paper:
        # On paper, deepen the path colour a little (to the site's
        # light-theme red) and the light accent by about half
        def toward_ink(value, t):
            return "#" + "".join(f"{round(lerp(c, k, t)):02x}" for c, k in zip(hex_rgb(value), hex_rgb(PAPER_INK)))
        color, accent = toward_ink(color, 0.25), toward_ink(accent, 0.45)
    node = 14

    # Four layers of tables, narrowing toward the published layer.
    xs = [0.57, 0.69, 0.81, 0.93]  # first layer clears the 660px title column
    counts = [4 + int(rnd() * 3)]
    for _ in range(3):
        counts.append(max(1, min(counts[-1], counts[-1] - int(rnd() * 2.4))))
    layers = []
    for x, k in zip(xs, counts):
        ys = sorted(h * (0.14 + 0.7 * (j + 0.5 + (rnd() - 0.5) * 0.55) / k) for j in range(k))
        layers.append([(w * (x + (rnd() - 0.5) * 0.02), y) for y in ys])

    # Each table reads from one to three tables in the layer before it,
    # always including the one at about the same height.
    edges = []
    for li in range(1, len(layers)):
        prev = len(layers[li - 1])
        for ni in range(len(layers[li])):
            near = min(prev - 1, round(ni * (prev - 1) / max(1, len(layers[li]) - 1)))
            parents = {near} | {int(rnd() * prev) for _ in range(int(rnd() * 3))}
            edges += [(li - 1, p, li, ni) for p in sorted(parents)]

    # The traced path: from the published table with the most inputs, so the
    # trail runs through the busiest part of the graph, back to a source.
    last = len(layers) - 1
    fan_in = [sum(1 for a, p, b, n in edges if b == last and n == ni) for ni in range(len(layers[last]))]
    busiest = [ni for ni, f in enumerate(fan_in) if f == max(fan_in)]
    end = busiest[int(rnd() * len(busiest))]
    path = {(len(layers) - 1, end)}
    cur = end
    for li in range(len(layers) - 1, 0, -1):
        parents = [p for a, p, b, n in edges if b == li and n == cur]
        cur = parents[int(rnd() * len(parents))]
        path.add((li - 1, cur))

    lines, quiet = [], []
    for a, p, b, n in edges:
        (x0, y0), (x1, y1) = layers[a][p], layers[b][n]
        mid = (x0 + x1) / 2
        line = bezier((x0 + node * 0.65, y0), (mid, y0), (mid, y1), (x1 - node * 0.65, y1))
        hot = (a, p) in path and (b, n) in path
        m = canvas.mask()
        m.polyline(line, (2.0 if hot else 1.3) * lw)
        canvas.paint(m, color if hot else ink, 0.8 if hot else q_edge)
        lines.append(line)
        if not hot:
            quiet.append(line)

    # Source streams arrive calmly from the left edge.
    k = len(layers[0])
    for i, (x, y) in enumerate(layers[0]):
        y0 = h * (0.5 + (i / max(1, k - 1) - 0.5) * 0.9) + gauss(rnd) * h * 0.03
        line = spline([(-10, y0), (w * 0.24, y0), (w * 0.44, lerp(y0, y, 0.8)), (x - node * 0.65, y)], 16)
        hot = (0, i) in path
        m = canvas.mask()
        m.polyline(line, (1.8 if hot else 1.4) * lw)
        canvas.paint(m, color if hot else ink, 0.55 if hot else q_stream)
        lines.append(line)

    # A few records in transit between tables, each with a long fading trail;
    # off the traced path, where the accent would read as a gap.
    graph = quiet or lines[:len(edges)]
    for _ in range(3 + int(rnd() * 3)):
        line = graph[int(rnd() * len(graph))]
        j = 18 + int(rnd() * (len(line) - 22))
        tail = line[j - 16:j + 1]
        trail = canvas.mask()
        trail.polyline(tail, 2.0, alphas=[0.9 * ((q + 1) / len(tail)) ** 1.5 for q in range(len(tail))])
        canvas.paint(trail, accent, 0.85)

    for li, layer in enumerate(layers):
        for ni, (x, y) in enumerate(layer):
            hot = (li, ni) in path
            table(canvas, x, y, node, color if hot else ink, 0.95 if hot else q_table, hot)

    return canvas


# --------------------------------------------------------------- front matter

def parse_yaml(src):
    """Just enough YAML for front matter: nested maps, block and inline
    lists, quoted and plain scalars, block scalars (| and >)."""
    lines = src.splitlines()
    pos = 0

    def scalar(s):
        s = s.strip()
        if s[:1] in "\"'":
            q = s[0]
            end = s.find(q, 1)
            while q == "'" and end != -1 and s[end + 1:end + 2] == "'":
                end = s.find(q, end + 2)
            body = s[1:end if end != -1 else None]
            return json.loads(f'"{body}"') if q == '"' else body.replace("''", "'")
        s = re.sub(r"\s+#.*$", "", s)
        if s.startswith("[") and s.endswith("]"):
            items = re.findall(r'"[^"]*"|\'[^\']*\'|[^,]+', s[1:-1])
            return [scalar(x) for x in items if x.strip()]
        return {"true": True, "false": False, "null": None, "~": None}.get(s.lower(), s)

    def indent_of(line):
        return len(line) - len(line.lstrip(" "))

    def next_content():
        i = pos
        while i < len(lines) and (not lines[i].strip() or lines[i].lstrip().startswith("#")):
            i += 1
        return i

    def block(indent):
        nonlocal pos
        result = None
        while True:
            pos = next_content()
            if pos >= len(lines):
                break
            line = lines[pos]
            ind, text = indent_of(line), line.strip()
            if ind < indent:
                break
            if text == "-" or text.startswith("- "):
                if result is None:
                    result = []
                if not isinstance(result, list):
                    break
                item = text[1:].strip()
                if not item:
                    pos += 1
                    result.append(block(ind + 1))
                elif re.match(r"^[^\s\"'\[{][^:]*:(\s|$)", item):
                    lines[pos] = " " * (ind + 2) + item
                    result.append(block(ind + 2))
                else:
                    pos += 1
                    result.append(scalar(item))
                continue
            match = re.match(r"^(\"[^\"]+\"|'[^']+'|[^:]+?)\s*:(?:\s+(.*))?$", text)
            if result is None:
                result = {}
            if not match or not isinstance(result, dict):
                pos += 1
                continue
            key, rest = match.group(1).strip("\"'"), (match.group(2) or "").strip()
            pos += 1
            if rest[:1] in ("|", ">"):
                body = []
                while pos < len(lines) and (not lines[pos].strip() or indent_of(lines[pos]) > ind):
                    body.append(lines[pos].strip())
                    pos += 1
                result[key] = ("\n" if rest[0] == "|" else " ").join(body).strip()
            elif rest and not rest.startswith("#"):
                result[key] = scalar(rest)
            else:
                nxt = next_content()
                if nxt < len(lines) and indent_of(lines[nxt]) > ind:
                    result[key] = block(indent_of(lines[nxt]))
                elif nxt < len(lines) and indent_of(lines[nxt]) == ind and lines[nxt].strip().startswith("-"):
                    result[key] = block(ind)
                else:
                    result[key] = None
        return result

    return block(0) or {}


def front_matter(path):
    text = path.read_text(encoding="utf-8-sig")
    if text.startswith("---"):
        end = text.find("\n---", 3)
        return parse_yaml(text[3:end])
    if text.startswith("+++"):
        import tomllib  # Python 3.11+
        end = text.find("\n+++", 3)
        return tomllib.loads(text[3:end])
    if text.lstrip().startswith("{"):
        return json.JSONDecoder().raw_decode(text.lstrip())[0]
    return {}


# ----------------------------------------------------------------- the posts

def topic_for(tags):
    if isinstance(tags, str):
        tags = [tags]
    tags = {str(t).lower() for t in tags or []}
    return next((t for t in TOPICS if t["tags"] & tags), DEFAULT)


def check_color(value, where):
    if not re.fullmatch(r"#(?:[0-9a-fA-F]{3}){1,2}", str(value)):
        sys.exit(f"{where}: art colour {value!r} is not a hex colour like \"#4fd6ec\"")
    return "#" + "".join(f"{c:02x}" for c in hex_rgb(str(value)))


def spec_for(key, matter, where):
    """Everything the picture depends on. A post is redrawn when this changes."""
    art = matter.get("art") if isinstance(matter.get("art"), dict) else {}
    topic = topic_for(matter.get("tags"))
    color = check_color(art.get("color") or topic["color"], where)
    accent = art.get("accent")
    if accent:
        accent = check_color(accent, where)
    else:
        # Default accent, unless the path colour was overridden to something
        # close to it; then the site colour furthest from it.
        accent = topic["accent"]
        if sum((a - b) ** 2 for a, b in zip(hex_rgb(color), hex_rgb(accent))) < 90 ** 2:
            accent = max((RED, CYAN, GOLD), key=lambda c: sum((a - b) ** 2 for a, b in zip(hex_rgb(color), hex_rgb(c))))
    return {"seed": str(art.get("seed") or key), "color": color, "accent": accent,
            "topic": topic["name"], "label": topic["label"], "version": VERSION}


def posts():
    for path in sorted(CONTENT.rglob("*.md")):
        if path.name.startswith("_index"):
            continue
        matter = front_matter(path)
        name = path.parent.name if path.stem == "index" else path.stem
        yield path, str(matter.get("slug") or name), matter


def paper_out(out):
    """Where the paper version of `out` goes: name.png -> name.paper.png"""
    return out.with_name(out.stem + ".paper.png")


def render(spec, out):
    started = time.time()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(compose(spec["seed"], spec["color"], spec["accent"]).png())
    paper_out(out).write_bytes(compose(spec["seed"], spec["color"], spec["accent"], paper=True).png())
    return time.time() - started


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--force", action="store_true", help="redraw every post")
    parser.add_argument("--preview", metavar="TITLE", help="draw art for a title without a post")
    parser.add_argument("--tags", default="", help="comma-separated tags for --preview")
    parser.add_argument("-o", "--out", type=Path, help="output PNG for --preview")
    args = parser.parse_args()

    if args.preview:
        key = re.sub(r"[^a-z0-9]+", "-", args.preview.lower()).strip("-")
        spec = spec_for(key, {"tags": [t for t in args.tags.split(",") if t]}, "--preview")
        out = args.out or Path(f"{key}.png")
        print(f"{out}  ({spec['topic']}, {render(spec, out):.1f}s)")
        return

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    entries = manifest.get("posts", {})
    seen, changed = set(), False
    for path, key, matter in posts():
        where = path.relative_to(ROOT).as_posix()
        cover = matter.get("cover")
        if isinstance(cover, dict) and cover.get("image"):
            continue
        if key in seen:
            sys.exit(f"{where}: another post already uses the slug {key!r}")
        seen.add(key)
        spec = spec_for(key, matter, where)
        png = OUT / f"{key}.png"
        if not args.force and entries.get(key) == spec and png.exists() and paper_out(png).exists():
            continue
        print(f"drawing {png.relative_to(ROOT).as_posix()}  ({spec['topic']}) ...", end=" ", flush=True)
        print(f"{render(spec, png):.1f}s")
        entries[key] = spec
        changed = True

    for key in sorted(set(entries) - seen):
        (OUT / f"{key}.png").unlink(missing_ok=True)
        paper_out(OUT / f"{key}.png").unlink(missing_ok=True)
        del entries[key]
        print(f"removed art for {key} (no post needs it any more)")
        changed = True

    if changed or not MANIFEST.exists():
        OUT.mkdir(parents=True, exist_ok=True)
        with open(MANIFEST, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"posts": dict(sorted(entries.items()))}, indent=2, ensure_ascii=False) + "\n")
    else:
        print("post art is up to date")


if __name__ == "__main__":
    main()
