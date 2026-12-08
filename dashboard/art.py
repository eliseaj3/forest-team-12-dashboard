"""The dashboard's Brazil artwork: drawings only, no data and no numbers.

Tucana is the toucan constellation, so a toucan delivers the briefing. The
drawings are original SVG, embedded as images because Streamlit strips raw
SVG from a page; their movement travels inside them, and style.css places them.
Viewers who ask their device for reduced motion see no animation.
"""

import base64
import math
import re
from itertools import count

STOPS = ["How often?", "Why it matters", "Where?", "When?"]

STILL = "@media (prefers-reduced-motion: reduce) { * { animation: none !important; } }"

COVER_MOTION = """
.box-inside { opacity: 0; }
.wing { animation: flap 1.4s ease-in-out infinite alternate; }
.hover { animation: hover 2.8s ease-in-out infinite alternate; }
@keyframes flap { to { transform: scaleY(0.45); } }
@keyframes hover { to { transform: translateY(12px); } }
""" + STILL

# Fly in (1.1 s), land and open (to 1.75 s), then the box's light fills the
# screen (to 2.35 s). The whole layer then fades out, from FADE_AT.
FADE_AT, FADE_FOR = 2.4, 0.4
OPENING, BETWEEN = 1.0, 0.6  # share of those times: full length, then quicker
DELIVERY_MOTION = """
.box-inside { opacity: 0; animation: appear 0.1s linear 1.45s forwards; }
.drop { animation: fly-in 1.1s cubic-bezier(0.25, 0.7, 0.4, 1) both; }
.land { transform-origin: 0 110px; animation: land 0.3s ease-out 1.1s; }
.leave { animation: leave 0.9s ease-in 1.15s forwards; }
.cords { animation: vanish 0.1s linear 1.12s forwards; }
.flap-left { transform-origin: -74px 0; animation: open-left 0.35s ease-out 1.4s forwards; }
.flap-right { transform-origin: 74px 0; animation: open-right 0.35s ease-out 1.4s forwards; }
.reveal { transform-origin: 720px 580px; transform: scale(0); animation: reveal 0.6s ease-in 1.75s forwards; }
.wing { animation: flap 0.25s ease-in-out infinite alternate; }
@keyframes fly-in { from { transform: translate(-620px, -190px); } }
@keyframes land { 40% { transform: scale(1.07, 0.88); } }
@keyframes leave { to { transform: translate(620px, -420px); } }
@keyframes open-left { to { transform: rotate(-125deg); } }
@keyframes open-right { to { transform: rotate(125deg); } }
@keyframes reveal { to { transform: scale(22); } }
@keyframes appear { to { opacity: 1; } }
@keyframes vanish { to { opacity: 0; } }
@keyframes flap { to { transform: scaleY(0.45); } }
""" + STILL

_plays = count(1)

TOUCAN = """
<path d="M-96 4 L-172 -8 L-178 12 L-166 26 L-92 26 Z" fill="#14110F"/>
<path d="M-104 22 L-136 25 C-122 37 -100 39 -80 34 Z" fill="#D8412F"/>
<path d="M-112 10 C-70 -34 10 -50 62 -36 C92 -26 96 2 78 20 C50 50 -30 52 -112 10 Z" fill="#14110F"/>
<circle cx="80" cy="-28" r="35" fill="#14110F"/>
<path d="M72 -20 C90 -30 108 -22 110 -8 C108 14 88 28 66 26 C58 8 60 -10 72 -20 Z" fill="#FFF6DC"/>
<path d="M106 -54 C152 -76 212 -60 222 -12 C223 -2 216 2 209 -4 C190 -18 150 -16 106 -12 Z" fill="#FF8A1F"/>
<path d="M106 -13 C150 -17 190 -18 209 -4 C184 8 142 6 106 0 Z" fill="#DE5F0C"/>
<path d="M196 -46 C212 -38 220 -26 222 -12 C223 -2 216 2 209 -4 C204 -8 200 -10 195 -12 C201 -22 202 -34 196 -46 Z" fill="#14110F"/>
<path d="M102 -54 L109 -55 L109 1 L102 0 Z" fill="#14110F"/>
<circle cx="86" cy="-37" r="12" fill="#FF8A1F"/><circle cx="86" cy="-37" r="8" fill="#2463C5"/>
<circle cx="87" cy="-37" r="4.5" fill="#14110F"/><circle cx="89" cy="-39" r="1.6" fill="#FFF"/>
<g class="wing"><path d="M34 -14 C14 -84 -46 -132 -122 -138 C-112 -120 -114 -112 -126 -104
 C-104 -98 -102 -88 -110 -78 C-86 -72 -82 -62 -86 -50 C-62 -42 -46 -20 -30 2 Z" fill="#332C27"/></g>
"""

CORDS = '<path class="cords" d="M-14 38 L-62 112 M22 38 L62 112" stroke="#FFF6DC" stroke-width="3" fill="none"/>'

# The box's top edge is y = 0 and its bottom y = 110, centered on x = 0. The
# sticker borrows the green, yellow and blue of Brazil's flag.
BOX = """
<g class="box-inside"><path d="M-72 2 L-54 -18 L54 -18 L72 2 Z" fill="#6E4219"/></g>
<rect x="-74" y="0" width="148" height="110" rx="3" fill="#CF9250"/>
<rect x="44" y="0" width="30" height="110" fill="#B87B3C"/>
<rect x="-10" y="0" width="20" height="40" fill="#EFD3A4"/>
<rect x="-62" y="52" width="54" height="38" rx="2" fill="#0A7A50"/>
<path d="M-35 56 L-12 71 L-35 86 L-58 71 Z" fill="#FFCB2E"/><circle cx="-35" cy="71" r="8" fill="#1B3F91"/>
<text x="2" y="70" font-size="13" font-weight="700" fill="#4A2B0E" font-family="sans-serif">TUCANA</text>
<path d="M4 86 L11 78 L18 86 M24 86 L31 78 L38 86" stroke="#4A2B0E" stroke-width="3" fill="none"/>
<g class="flap flap-left"><rect x="-76" y="-7" width="76" height="9" rx="2" fill="#E0A768"/></g>
<g class="flap flap-right"><rect x="0" y="-7" width="76" height="9" rx="2" fill="#D69B5A"/></g>
"""


def _image(name: str, box: str, width: int, height: int, body: str, motion: str) -> str:
    """One drawing as an <img>; decorative, so it has no alt text to read out."""
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}" width="{width}" '
        f'height="{height}"><style>{motion}</style>{body}</svg>'
    )
    data = base64.b64encode(svg.encode()).decode()
    return f'<img class="{name}" alt="" src="data:image/svg+xml;base64,{data}">'


def _pavement(width: int, top: int, height: int) -> str:
    """Black and cream waves, after Copacabana's promenade."""
    stripe = height / 3
    parts = [f'<rect x="0" y="{top}" width="{width}" height="{height + 60}" fill="#14110F"/>']

    def edge(center, phase, xs):
        return [
            f"{x} {center + stripe * 0.34 * math.sin(2 * math.pi * x / 150 + phase):.1f}"
            for x in xs
        ]

    xs = range(0, width + 1, 10)
    for row in range(4):
        center = top + stripe * (row + 0.35)
        outline = edge(center, 0, xs) + edge(center + stripe * 0.42, -0.9, reversed(xs))
        parts.append(f'<path d="M{" L".join(outline)} Z" fill="#F7F0DF"/>')
    return "".join(parts)


def _rio(width: int, ground: int, sun_x: int, sun_y: int, sun_r: int) -> str:
    """Sun, bay and the Sugarloaf skyline, standing on `ground`."""
    g, x = ground, sun_x
    return f"""
<rect width="{width}" height="{g + 200}" fill="#07392C"/>
<circle cx="{x}" cy="{sun_y}" r="{sun_r + 46}" fill="#0B5240"/>
<circle cx="{x}" cy="{sun_y}" r="{sun_r}" fill="#FFCB2E"/>
<path d="M{x - 520} {g} C{x - 420} {g - 50} {x - 380} {g - 60} {x - 310} {g - 66}
 C{x - 270} {g - 150} {x - 225} {g - 190} {x - 190} {g - 186} C{x - 140} {g - 178} {x - 130} {g - 80} {x - 100} {g - 58}
 C{x - 40} {g - 84} {x + 10} {g - 76} {x + 60} {g - 50} C{x + 130} {g - 70} {x + 170} {g - 130} {x + 230} {g - 136}
 C{x + 290} {g - 130} {x + 330} {g - 70} {x + 640} {g - 5} L{x + 640} {g} Z" fill="#0A6148"/>
<path d="M0 {g - 22} C{width * .25:.0f} {g - 40} {width * .4:.0f} {g - 12} {width * .6:.0f} {g - 26}
 S{width * .9:.0f} {g - 36} {width} {g - 20} L{width} {g + 5} L0 {g + 5} Z" fill="#1B3F91"/>
"""


def cover_scene() -> str:
    """The cover's backdrop: the art sits on the right, clear of the title."""
    body = (
        _rio(1200, 490, 930, 235, 165) + _pavement(1200, 490, 70)
        + f'<g transform="translate(915 190)"><g class="hover">{TOUCAN}{CORDS}'
        + f'<g transform="translate(0 112)">{BOX}</g></g></g>'
    )
    return _image("scene", "0 0 1200 560", 1200, 560, body, COVER_MOTION)


def delivery(pace: float = OPENING) -> str:
    """Full-screen transition: the toucan drops a box, which opens onto the next page.

    `pace` scales every time in the animation: OPENING from the cover, BETWEEN
    for the quicker trips from page to page.
    """
    motion = re.sub(
        r"(\d+\.?\d*)s\b", lambda time: f"{float(time[1]) * pace:.3f}s", DELIVERY_MOTION
    )
    body = (
        _rio(1440, 740, 720, 400, 250) + _pavement(1440, 740, 160)
        + f'<g transform="translate(720 584) scale(1.6)"><g class="drop"><g class="land">{BOX}</g></g></g>'
        + f'<g transform="translate(720 405) scale(1.6)"><g class="drop"><g class="leave">{CORDS}{TOUCAN}</g></g></g>'
        + '<circle class="reveal" cx="720" cy="580" r="60" fill="#F7F5F0"/>'
        # A browser reuses an identical image mid-animation; the number makes
        # each delivery a new image, so it always plays from the start.
        + f"<!-- {next(_plays)} -->"
    )
    return (
        f'<div class="delivery" style="--fade-at:{FADE_AT * pace:.2f}s;--fade-for:{FADE_FOR * pace:.2f}s">'
        f'{_image("flight", "0 0 1440 900", 1440, 900, body, motion)}</div>'
    )


def route(start: int, stop: int, pace: float = OPENING) -> str:
    """Progress along the four screens; the box slides from `start` to `stop`.

    Stops are numbered 0 to 3, and -1 is the cover. The slide waits for the
    full-screen delivery, played at the same `pace`, to clear.
    """
    def place(index):
        return 0 if index < 0 else 12.5 + 25 * index

    stops = "".join(
        f'<li class="{"here" if i == stop else "done" if i < stop else "ahead"}">{name}</li>'
        for i, name in enumerate(STOPS)
    )
    parcel = _image("parcel", "-80 -12 160 126", 160, 126, BOX, ".box-inside { opacity: 0; }")
    return f"""<div class="route" style="--from:{place(start)}%;--to:{place(stop)}%;--wait:{FADE_AT * pace:.2f}s"
 role="img" aria-label="Stop {stop + 1} of {len(STOPS)}: {STOPS[stop]}">
<div class="road"></div><div class="travelled"></div>
{parcel}<ol>{stops}</ol></div>"""
