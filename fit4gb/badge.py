"""Shields-style SVG badge generation (stdlib only)."""
from __future__ import annotations

from xml.sax.saxutils import escape

from .core import format_bytes


def _text_width(text: str) -> int:
    # Rough Verdana 11px average advance; good enough for a badge.
    return int(len(text) * 6.8) + 14


def make_badge(peak_bytes: int, budget_bytes: int,
               label: str = "Fit4GB") -> str:
    """Return an SVG badge: green pass / red fail.

    Text reads e.g. ``Fit4GB ✓ 1.80 GB / 4 GB`` (✗ when over budget).
    """
    passed = peak_bytes <= budget_bytes
    mark = "✓" if passed else "✗"
    left = f"{label} {mark}"
    right = f"{format_bytes(peak_bytes)} / {format_bytes(budget_bytes)}"
    left_w = _text_width(left)
    right_w = _text_width(right)
    width = left_w + right_w
    color = "#4c1" if passed else "#e05d44"
    title = escape(f"{left} {right}")
    left_e = escape(left)
    right_e = escape(right)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="20" role="img" aria-label="{title}">
  <title>{title}</title>
  <linearGradient id="s" x2="0" y2="100%">
    <stop offset="0" stop-color="#bbb" stop-opacity=".1"/>
    <stop offset="1" stop-opacity=".1"/>
  </linearGradient>
  <clipPath id="r"><rect width="{width}" height="20" rx="3" fill="#fff"/></clipPath>
  <g clip-path="url(#r)">
    <rect width="{left_w}" height="20" fill="#111"/>
    <rect x="{left_w}" width="{right_w}" height="20" fill="{color}"/>
    <rect width="{width}" height="20" fill="url(#s)"/>
  </g>
  <g fill="#fff" text-anchor="middle"
     font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="11">
    <text x="{left_w // 2}" y="14">{left_e}</text>
    <text x="{left_w + right_w // 2}" y="14">{right_e}</text>
  </g>
</svg>
'''
