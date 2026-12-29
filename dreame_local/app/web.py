"""Web-UI / REST-API (HA-Ingress oder direkt auf Port 8099)."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import math
import re
import struct
import zlib
from pathlib import Path
from typing import Any

from aiohttp import web

import events
from device import (Device, ERROR_IMAGES, ERROR_IMAGE_DIR, MODE, SUCTION, WATER, WETNESS_MODELS, WETNESS_VALUES, wetness_name,
                    list_archive, mode_values, upload_root)
import backups
import mapblob
import obstacles
import mapactions
import roomattrs
import shortcuts
from mapview import floor_kinds, from_frame_map, map_markers, path_fit, path_points, path_shift, render_png, robot_marker, room_bboxes

log = logging.getLogger("web")


# ---------------------------------------------------------------- UI-Bausteine
# Gemeinsame Teile beider Seiten (Icons, CSS, JS-Helfer, Seitenrahmen). Keine externen
# Ressourcen: System-Schriften, Inline-SVG, relative URLs (Ingress-tauglich).
_ICONS = {
    "play": '<path d="M8 5.5v13l10.5-6.5z"/>',
    "pause": '<path d="M8.5 5.5v13M15.5 5.5v13"/>',
    "stop": '<rect x="6.5" y="6.5" width="11" height="11" rx="1.5"/>',
    "dock": '<path d="M4 11.5 12 5l8 6.5M6.5 10v8.5h11V10"/>',
    "locate": '<circle cx="12" cy="12" r="3"/><path d="M12 3.5v3M12 17.5v3M3.5 12h3M17.5 12h3"/>',
    "refresh": '<path d="M19 8.5A7.5 7.5 0 0 0 6 7M5 4v3.5h3.5M5 15.5A7.5 7.5 0 0 0 18 17M19 20v-3.5h-3.5"/>',
    "map": '<path d="M9 5 4 7v12l5-2 6 2 5-2V5l-5 2zM9 5v12M15 7v12"/>',
    "sun": '<circle cx="12" cy="12" r="3.8"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6 7 7M17 17l1.4 1.4M18.4 5.6 17 7M7 17l-1.4 1.4"/>',
    "moon": '<path d="M19 14.5A7.5 7.5 0 0 1 9.5 5 7.5 7.5 0 1 0 19 14.5z"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "minus": '<path d="M5 12h14"/>',
    "rot": '<path d="M5 12a7 7 0 1 0 2.2-5.1M4.5 4.5v4h4"/><path d="M12 8.5 14.5 12 12 15.5 9.5 12z" fill="currentColor" stroke="none"/>',
    "edit": '<path d="m5 19 1-4L15.5 5.5a2 2 0 0 1 3 3L9 18z"/>',
    "merge": '<path d="M6 4.5c0 5 6 5 6 9.5v5.5M18 4.5c0 5-6 5-6 9.5"/>',
    "split": '<path d="M4 12h16" stroke-dasharray="2 3"/><path d="m8 8 4-4 4 4M8 16l4 4 4-4"/>',
    "eye": '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/>',
    "eye-off": '<path d="M3 3l18 18M10.2 6a9 9 0 0 1 1.8-.5c6 0 9.5 6.5 9.5 6.5a16 16 0 0 1-2.6 3.4M6.6 7.6A16 16 0 0 0 2.5 12S6 18.5 12 18.5a9 9 0 0 0 3.2-.6"/>',
    "copy": '<rect x="8.5" y="8.5" width="11" height="11" rx="2"/><path d="M15.5 8.5V6.5a2 2 0 0 0-2-2h-7a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h2"/>',
    "reply": '<path d="M6 5v8a2 2 0 0 0 2 2h10M14 11l4 4-4 4"/>',
    "trash": '<path d="M5 7h14M9.5 7V5h5v2M7 7l1 12h8l1-12"/>',
    "x": '<path d="m6 6 12 12M18 6 6 18"/>',
    "alert": '<path d="M12 4 3 19.5h18zM12 10v4.5M12 17.2v.1"/>',
    "info": '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5M12 8v.1"/>',
    "rooms": '<rect x="4" y="4" width="7" height="7" rx="1"/><rect x="13" y="4" width="7" height="7" rx="1"/><rect x="4" y="13" width="7" height="7" rx="1"/><rect x="13" y="13" width="7" height="7" rx="1"/>',
    "zones": '<rect x="4" y="6" width="16" height="12" rx="1.5" stroke-dasharray="3 2.5"/>',
    "wall": '<path d="M4.5 18.5 19.5 5.5"/>',
    "sort-asc": '<path d="M12 19V5M6.5 10.5 12 5l5.5 5.5"/>',
    "sort-desc": '<path d="M12 5v14M6.5 13.5 12 19l5.5-5.5"/>',
    "ob-base": '<path d="M13 3 6 13.5h5L10 21l8-11h-5.5z"/>',
    "ob-scale": '<rect x="5" y="4" width="14" height="16" rx="2"/><path d="M8.5 9a4 4 0 0 1 7 0"/><path d="m12 9 1.5-1.5"/>',
    "ob-power_strip": '<rect x="3.5" y="9" width="17" height="6" rx="1.5"/><path d="M8 11.5v1M12 11.5v1M16 11.5v1"/>',
    "ob-wire": '<path d="M4 15c3-8 5 6 8-1s5 1 8-5"/>',
    "ob-toy": '<circle cx="12" cy="12" r="7"/><path d="M12 5c-2 3-2 11 0 14M5 12h14"/>',
    "ob-shoes": '<path d="M4 16.5V9l4 1.5 3 3h6c2 0 3 1.2 3 3v.5H4z"/><path d="M4 16.5h16"/>',
    "ob-sock": '<path d="M9 4h6v8l4 4a3 3 0 0 1-4 4l-6-6z"/>',
    "ob-trash_can": '<path d="M5 7h14M9.5 7V5h5v2M7 7l1 12h8l1-12"/>',
    "ob-fabric": '<path d="M4 6c3 2 5-2 8 0s5-2 8 0v12c-3-2-5 2-8 0s-5 2-8 0z"/>',
    "ob-thread": '<circle cx="12" cy="12" r="7"/><path d="M5.500 9.500c4 2 9 2 13 0M5.500 14.500c4 2 9 2 13 0"/>',
    "ob-stain": '<path d="M12 4c3 4 6 6.500 6 10a6 6 0 0 1-12 0c0-3.500 3-6 6-10z"/>',
    "ob-fixed_furniture": '<rect x="5" y="8" width="14" height="9" rx="2"/><path d="M7.500 17v2M16.500 17v2"/>',
    "ob-permanent_stain": '<path d="M12 4c3 4 6 6.500 6 10a6 6 0 0 1-12 0c0-3.500 3-6 6-10z"/><path d="m9.500 12.500 5 5M14.500 12.500l-5 5"/>',
    "ob-fluid_stain": '<path d="M12 4c3 4 6 6.500 6 10a6 6 0 0 1-12 0c0-3.500 3-6 6-10z"/><path d="M9 14.500a3 3 0 0 0 3 3"/>',
    "ob-dried_stain": '<path d="M6 13c0-4 3-7 6-7s6 3 6 7-2 5-6 5-6-1-6-5z"/><path d="M9.500 12h.1M14 11h.1M12 14.500h.1"/>',
    "ob-large_particle": '<circle cx="9" cy="14" r="3.500"/><circle cx="16" cy="9.500" r="2.500"/><circle cx="16.500" cy="16.500" r="1.500"/>',
    "ob-pet": '<circle cx="8" cy="9" r="1.700"/><circle cx="16" cy="9" r="1.700"/><circle cx="12" cy="6.500" r="1.700"/><path d="M7 16c0-3 2.500-5 5-5s5 2 5 5c0 2-1.500 2.500-5 2.500S7 18 7 16z"/>',
    "ob-pet_supplies": '<path d="M5 10h14l-1.500 9h-11z"/><path d="M7 10c0-2.500 2-4 5-4s5 1.500 5 4"/>',
    "ob-cleaning_tool": '<path d="M14 4l-1.500 7"/><path d="M8 11h9l1 3H7z"/><path d="M8 14l-.5 6M12 14v6M16 14l.5 6"/>',
    "ob-pen": '<path d="m6 18 .8-3.500L16.500 4.800l2.700 2.700L9.500 17.200z"/><path d="m14.500 6.800 2.700 2.700"/>',
    "ob-obstacle": '<circle cx="12" cy="12" r="7.500"/><path d="M12 8v5M12 15.500v.1"/>',
    "ob-unknown": '<circle cx="12" cy="12" r="8"/><path d="M9.500 9.500a2.500 2.500 0 1 1 3.500 2.300c-.7.400-1 1-1 1.700M12 17v.1"/>',
    "mk-obs": '<circle cx="12" cy="12" r="8"/><path d="M12 8v5M12 16v.1"/>',
    "mk-bolt": '<path d="M13 3 6 13.5h5L10 21l8-11h-5.5z"/>',
    "mk-carpet": '<rect x="4" y="6" width="16" height="12" rx="1"/><path d="m10 6-6 8M15 6 4 18M20 8l-8 10"/>',
    "mk-furn": '<rect x="5" y="8" width="14" height="9" rx="2"/><path d="M7.5 17v2M16.5 17v2"/>',
    "mk-target": '<circle cx="12" cy="12" r="7.5"/><circle cx="12" cy="12" r="2"/>',
    "rt-0": '<rect x="4" y="4" width="16" height="16" rx="1.5"/><path d="M4 12h6M14 12h6M12 4v4"/>',
    "rt-1": '<path d="M5 11V8a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v3M3.5 12.5a1.5 1.5 0 0 1 3 0V15h11v-2.5a1.5 1.5 0 0 1 3 0V17.5h-17zM6 17.5V19M18 17.5V19"/>',
    "rt-2": '<path d="M3.5 18.5V6M3.5 14h17v4.5M20.5 14v-2.5a2 2 0 0 0-2-2H11v4.5"/><circle cx="7" cy="11" r="1.6"/>',
    "rt-3": '<path d="M3.5 13.5h17M5.5 13.5V20M18.5 13.5V20M6.5 13.5v-2a3.5 3.5 0 0 1 7 0v2"/><circle cx="10" cy="6" r="2.2"/><rect x="15" y="8.5" width="4" height="5" rx=".8"/>',
    "rt-4": '<path d="M5 10h14v6a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3zM3 10h2M19 10h2M9 6.5c0-1 1-1 1-2M13 6.5c0-1 1-1 1-2"/>',
    "rt-5": '<path d="M8 4v6a2 2 0 0 0 2 2v8M6 4v5M10 4v5M16 20V4c-2 1.5-3 4-3 7h3"/>',
    "rt-6": '<path d="M4 12h16v2.5a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4zM6 12V6.5a2 2 0 0 1 3.5-1.3M7 18.5 6 20M17 18.5l1 1.5"/>',
    "rt-7": '<path d="M8 14.5h8l-1 5.5H9zM12 14.5V9.5M12 11c-3.2 0-4.2-3-3-5.5 2.2.2 3.2 2.5 3 5.5zM12 9c3.2 0 4.2-3 3-5.5-2.2.2-3.2 2.5-3 5.5z"/>',
    "rt-8": '<ellipse cx="8" cy="15.5" rx="2.4" ry="3.6"/><path d="M6.4 9.4h.01M8.2 8.8h.01M9.8 9.6h.01"/><ellipse cx="16" cy="9.5" rx="2.4" ry="3.6"/><path d="M14.4 3.4h.01M16.2 2.8h.01M17.8 3.6h.01"/>',
    "rt-9": '<rect x="5" y="3.5" width="14" height="17" rx="2"/><circle cx="12" cy="13.5" r="4"/><path d="M8 7h.01M11 7h.01"/>',
    "rt-10": '<path d="M4 11h16v8a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1zM4 11l1.5-2.5M20 11l-1.5-2.5"/><rect x="7" y="4.5" width="4" height="6.5" rx=".8"/><circle cx="15.5" cy="8.5" r="2.5"/>',
    "rt-11": '<rect x="6" y="11" width="12" height="4" rx="1.5"/><circle cx="8" cy="7" r="1.5"/><circle cx="16" cy="7" r="1.5"/><path d="M8 15v4M16 15v4"/>',
    "rt-12": '<rect x="6" y="3.5" width="12" height="8.5" rx="1"/><path d="M12 12v2.5M9 14.5h6"/><rect x="5.5" y="17" width="13" height="3.5" rx=".8"/><path d="M8 18.8h.01M10.5 18.8h.01M13 18.8h.01M15.5 18.8h.01"/>',
    "rt-13": '<path d="M6.5 8v8M17.5 8v8M3.5 10v4M20.5 10v4M6.5 12h11"/>',
    "rt-14": '<rect x="3.5" y="8" width="17" height="9" rx="4"/><path d="M8 10.5v4M6 12.5h4M15.5 11.5h.01M17.5 13.5h.01"/>',
    "rt-15": '<path d="M3.5 18V8M3.5 14.5h17V18M20.5 14.5v-2a2 2 0 0 0-2-2H10v4.5"/><path d="M16 4.5a3 3 0 1 1-3 3 2.2 2.2 0 0 0 3-3z"/>',
    "batt": '<rect x="2.5" y="8" width="16" height="8" rx="2"/><path d="M21 11v2M6 11v2M9.5 11v2"/>',
    "vac": '<circle cx="9" cy="16.5" r="3"/><path d="M12 16.5h5.5a2 2 0 0 0 2-2V9M9 13.5V4.5h-3M19.5 9h-3"/>',
    "mop": '<path d="M14.5 3.5 10 12.5M6 12.5h8.5l2 3.5H4zM6 16l-1 4.5M9 16v4.5M12 16v4.5M15 16l1 4.5"/>',
    "mk-dir": '<path d="M4 12h16M4 12l3-3M4 12l3 3M20 12l-3-3M20 12l-3 3"/>',
}


def _sprite() -> str:
    symbols = "".join(
        f'<symbol id="i-{k}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" '
        f'stroke-linecap="round" stroke-linejoin="round">{v}</symbol>'
        for k, v in _ICONS.items()
    )
    return f'<svg width="0" height="0" style="position:absolute" aria-hidden="true" focusable="false"><defs>{symbols}</defs></svg>'


_DARK_VARS = r"""--bg:#14181c;--surface:#1c2127;--surface-2:#262c33;--line:#333b44;--line-strong:#78838e;--ink:#eceff2;--muted:#a4adb6;--accent:#5cc4dc;--accent-hover:#7ad2e6;--on-accent:#06242c;--accent-soft:#1d3b44;--accent-ink:#8fdcee;--ok:#62d08a;--warn:#f0b44c;--warn-soft:#3a2f14;--danger:#ff8a80;--on-danger:#2a0805;--danger-soft:#3d1f1d;--map-bg:#0f1317;--path:#ff9d5c;--focus:#8fdcee;--shadow:0 1px 2px rgb(0 0 0/.3),0 6px 18px rgb(0 0 0/.35);--scrim:rgb(0 0 0/.14);color-scheme:dark;"""

BASE_CSS = r"""
:root{
  --bg:#f3f1ec;--surface:#fff;--surface-2:#ebe8e1;--line:#d9d5ca;--line-strong:#7d786c;
  --ink:#1d2125;--muted:#565b61;--accent:#0b5f73;--accent-hover:#094d5f;--on-accent:#fff;--accent-soft:#d6eaf0;--accent-ink:#0b5f73;
  --ok:#1b6e3c;--warn:#7a4f00;--warn-soft:#f6e8c8;--danger:#b3261e;--on-danger:#fff;--danger-soft:#f7dcd9;
  --map-bg:#e4e1d9;--path:#c2410c;--focus:#0b5f73;--scrim:transparent;
  --z-nogo:#c0182b;--z-nomop:#1f4eb4;--z-clean:#0f7a35;--ov-ink:#14181c;--ov-sel:#0b1d26;
  --shadow:0 1px 2px rgb(20 24 28/.06),0 6px 18px rgb(20 24 28/.08);
  --r:12px;--r-sm:8px;--hdr:3.5rem;--field-h:2.5rem;--field-sm:2.5rem;
  --font:ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
  --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  color-scheme:light;
}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){@@DARK@@}}
:root[data-theme=dark]{@@DARK@@}
*,*::before,*::after{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:1rem/1.45 var(--font);font-variant-numeric:tabular-nums;accent-color:var(--accent)}
:where(h1,h2,h3,p,ul,dl,dd,pre){margin:0}
ul{padding:0;list-style:none}
[hidden]{display:none!important}
::selection{background:var(--accent-soft);color:var(--ink)}
:focus-visible{outline:2px solid var(--focus);outline-offset:2px}
*{scrollbar-color:var(--line-strong) transparent;scrollbar-width:thin}
.sr-only{position:absolute;width:1px;height:1px;margin:-1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.skip{position:absolute;left:.5rem;top:-3rem;z-index:60;padding:.5rem .8rem;border-radius:var(--r-sm);background:var(--ink);color:var(--bg)}
.skip:focus{top:.5rem}
.ic{width:1.25rem;height:1.25rem;flex:none}
.muted{color:var(--muted)}

/* Kopfzeile */
.top{display:flex;align-items:center;flex-wrap:wrap;gap:.5rem .75rem;padding:.6rem max(1rem,env(safe-area-inset-right)) .4rem max(1rem,env(safe-area-inset-left))}
.brand{white-space:nowrap;display:flex;align-items:baseline;gap:.5rem;font-weight:650;letter-spacing:-.01em;margin-right:auto}
.brand small{font-weight:400;font-size:.8125rem;color:var(--muted)}
.nav{display:flex;flex-wrap:wrap;gap:.25rem;order:5;width:100%}
.nav a{display:inline-flex;align-items:center;gap:.45rem;min-height:2.5rem;padding:.4rem .9rem;border-radius:999px;color:var(--muted);text-decoration:none;font-weight:600;font-size:.9375rem;transition:background-color .15s,color .15s}
.nav a:hover{background:var(--surface-2);color:var(--ink)}
.nav a[aria-current=page]{background:var(--accent-soft);color:var(--accent-ink)}
.pill{display:inline-flex;align-items:center;gap:.5rem;padding:.3rem .75rem;border-radius:999px;background:var(--surface);border:1px solid var(--line);font-size:.8125rem;font-weight:600}
.dot{width:.6rem;height:.6rem;border-radius:50%;background:var(--muted);flex:none}
.pill[data-s=online] .dot{background:var(--ok)}
.pill[data-s=offline] .dot{background:var(--danger)}
.pill[data-s=lost] .dot{background:var(--warn)}
.pill.pill-info{gap:.4rem;font-variant-numeric:tabular-nums}
.pill.pill-info .ic{width:1rem;height:1rem}
.pill.pill-info[data-low=true]{color:var(--danger)}
.icon-btn{display:inline-grid;place-items:center;width:2.5rem;height:2.5rem;border-radius:50%;border:1px solid transparent;background:transparent;color:var(--ink);cursor:pointer;transition:background-color .15s}
.icon-btn:hover{background:var(--surface-2)}
@media (min-width:44rem){
  .top{flex-wrap:nowrap;height:var(--hdr);padding-top:0;padding-bottom:0}
  .brand{margin-right:0}
  .nav{order:0;width:auto;margin-right:auto;margin-left:.5rem}
}

/* Schaltflächen und Felder */
.btn{display:inline-flex;align-items:center;justify-content:center;gap:.5rem;min-height:2.5rem;padding:.45rem .95rem;border-radius:var(--r-sm);border:1px solid var(--line-strong);background:var(--surface);color:var(--ink);font:inherit;font-weight:600;font-size:.9375rem;line-height:1.2;cursor:pointer;touch-action:manipulation;-webkit-tap-highlight-color:transparent;transition:background-color .15s,border-color .15s,color .15s,transform .15s}
.btn:hover:not(:disabled){background:var(--surface-2)}
.btn:active:not(:disabled){transform:translateY(1px)}
.btn:disabled{color:var(--muted);border-color:var(--line);background:transparent;cursor:not-allowed;opacity:.8}
.btn.primary{background:var(--accent);border-color:var(--accent);color:var(--on-accent)}
.btn.primary:hover:not(:disabled){background:var(--accent-hover);border-color:var(--accent-hover)}
.btn.primary:disabled{background:var(--surface-2);border-color:var(--line);color:var(--muted)}
.btn.danger{background:var(--danger);border-color:var(--danger);color:var(--on-danger)}
.btn.danger:hover:not(:disabled){filter:brightness(.92)}
.btn.quiet{border-color:transparent;background:transparent}
.btn.quiet:hover:not(:disabled){background:var(--surface-2)}
.btn.sm{min-height:2.125rem;padding:.25rem .65rem;font-size:.875rem}
.btn[aria-pressed=true]{background:var(--accent-soft);border-color:var(--accent);color:var(--accent-ink)}
.btn[aria-busy=true]{cursor:progress;opacity:.65}
@media (pointer:coarse){:root{--field-h:2.75rem;--field-sm:2.75rem}.btn,.btn.sm{min-height:2.75rem}.icon-btn{width:2.75rem;height:2.75rem}.nav a{min-height:2.75rem}}
.field{display:grid;gap:.3rem}
.field .switch{color:var(--ink);font-size:.9375rem}
.switch{display:inline-flex;align-items:center;gap:.6rem;min-height:2.5rem;cursor:pointer;font-weight:600;font-size:.9375rem}
.switch input{appearance:none;flex:none;width:2.5rem;height:1.5rem;margin:0;border-radius:99px;border:1px solid var(--line-strong);background:var(--surface-2);position:relative;cursor:pointer;transition:background-color .15s}
.switch input::after{content:"";position:absolute;left:.15rem;top:.15rem;width:1rem;height:1rem;border-radius:50%;background:var(--ink);transition:transform .15s}
.switch input:checked{background:var(--accent);border-color:var(--accent)}
.switch input:checked::after{transform:translateX(1rem);background:var(--on-accent)}
.switch input:focus-visible{outline:2px solid var(--focus);outline-offset:2px}
.field label{font-size:.875rem;font-weight:600;color:var(--muted)}
select,input[type=text],input[type=search]{width:100%;min-height:var(--field-h);padding:.45rem .75rem;border-radius:var(--r-sm);border:1px solid var(--line-strong);background:var(--surface);color:var(--ink);font:inherit;caret-color:var(--accent)}
select:disabled{opacity:.6}

/* Tabs */
.tabs{display:flex;flex-wrap:wrap;gap:.25rem;padding:.25rem;background:var(--surface-2);border-radius:999px}
.tabs [role=tab]{flex:1 1 auto;display:inline-flex;align-items:center;justify-content:center;gap:.45rem;min-height:2.5rem;padding:.35rem .6rem;border:0;border-radius:999px;background:transparent;color:var(--muted);font:inherit;font-weight:650;font-size:.9375rem;cursor:pointer;transition:background-color .15s,color .15s}
.tabs [role=tab]:hover{color:var(--ink)}
@media (pointer:coarse){.tabs [role=tab]{min-height:2.75rem}}
.tabs [role=tab][aria-selected=true]{background:var(--surface);color:var(--ink);box-shadow:var(--shadow)}

/* Flächen, Hinweise, Meldungen */
.box{background:var(--surface);border:1px solid var(--line);border-radius:var(--r);padding:1rem 1.1rem}
.box>h2,.box-title{font-size:.9375rem;font-weight:650;margin-bottom:.8rem}
.alert{display:flex;gap:.6rem;align-items:flex-start;padding:.7rem .9rem;border-radius:var(--r-sm);border:1px solid;font-size:.9375rem}
.alert .ic{margin-top:.1rem}
.alert.err{background:var(--danger-soft);border-color:var(--danger)}
.alert.err .ic{color:var(--danger)}
.alert.warn{background:var(--warn-soft);border-color:var(--warn)}
.alert.warn .ic{color:var(--warn)}
.errimg{display:block;margin-top:.5rem;width:160px;max-width:100%;height:auto;background:#fff;border-radius:12px;padding:6px}
.toasts{position:fixed;left:50%;bottom:max(1rem,env(safe-area-inset-bottom));transform:translateX(-50%);display:grid;gap:.5rem;width:min(30rem,calc(100vw - 2rem));z-index:50;pointer-events:none}
.toast{pointer-events:auto;display:flex;align-items:flex-start;gap:.6rem;padding:.7rem .75rem .7rem .9rem;border-radius:var(--r);background:var(--ink);color:var(--bg);box-shadow:var(--shadow);animation:rise .24s cubic-bezier(.16,1,.3,1)}
.toast.err{background:var(--danger);color:var(--on-danger)}
.toast strong{font-weight:700}
.toast span{flex:1;padding-top:.05rem;overflow-wrap:anywhere}
.toast-x{display:grid;place-items:center;width:1.75rem;height:1.75rem;margin:-.2rem 0;border:0;border-radius:50%;background:transparent;color:inherit;cursor:pointer;opacity:.8}
.toast-x:hover{opacity:1;background:rgb(127 127 127/.25)}
@keyframes rise{from{opacity:0;transform:translateY(.75rem)}to{opacity:1;transform:none}}
dialog{width:min(26rem,calc(100vw - 2rem));padding:0;border:1px solid var(--line);border-radius:16px;background:var(--surface);color:var(--ink);box-shadow:0 24px 64px rgb(0 0 0/.35)}
dialog::backdrop{background:rgb(12 16 20/.55)}
dialog[open]{animation:rise .2s cubic-bezier(.16,1,.3,1)}
dialog form{display:grid;gap:1rem;padding:1.25rem}
dialog h2{font-size:1.125rem;line-height:1.25;text-wrap:balance}
.dlg-body{display:grid;gap:.5rem;color:var(--muted);overflow-wrap:anywhere}
.dlg-body:empty{display:none}
.actions{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:.5rem}
@media (max-width:30rem){.nav{gap:0}.nav a{padding-inline:.5rem;gap:.3rem;font-size:.875rem}.tabs [role=tab]{padding-inline:.3rem;gap:.3rem;font-size:.8125rem}}
@keyframes fade{from{opacity:0}to{opacity:1}}
@media (prefers-reduced-motion:reduce){
  html{scroll-behavior:auto}
  .toast,dialog[open]{animation-name:fade;animation-duration:.12s}
  .btn:active:not(:disabled){transform:none}
}
"""

BASE_CSS = BASE_CSS.replace("@@DARK@@", _DARK_VARS)

COMMON_JS = r"""
const $=id=>document.getElementById(id);
async function j(url,opt){const r=await fetch(url,opt);const t=await r.text();try{return JSON.parse(t)}catch(e){throw new Error(r.ok?t.slice(0,200):'HTTP '+r.status)}}
const setText=(el,t)=>{if(el.textContent!==t)el.textContent=t};
// Nur schreiben, wenn sich etwas aendert: kein DOM-Rauschen bei jedem Poll.
const put=(el,k,v)=>{if(el[k]!==v)el[k]=v};
const attr=(el,k,v)=>{v=String(v);if(el.getAttribute(k)!==v)el.setAttribute(k,v)};
const POST=body=>({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
const ICON=n=>'<svg class="ic" aria-hidden="true" focusable="false"><use href="#i-'+n+'"/></svg>';
// Zyklisches Abfragen; pausiert im Hintergrund-Tab und holt beim Zurueckkehren sofort nach.
function poll(fn,ms,lazy){
  let t=null,busy=false;const cur=typeof ms==='function'?ms:()=>ms;
  const run=async()=>{clearTimeout(t);if(!document.hidden&&!busy){busy=true;try{await fn()}catch(e){}busy=false}t=setTimeout(run,cur())};
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)run()});
  if(lazy)t=setTimeout(run,cur());else run();
  return {now:run};
}
// toast(titel, detail?, kind?): Titel fett, Detail darunter in eigener Zeile.
function toast(title,detail,kind){
  kind=kind||'ok';
  const box=$('toasts'),t=document.createElement('div');
  t.className='toast '+kind;
  if(kind==='err')t.setAttribute('role','alert');
  t.innerHTML=ICON(kind==='err'||kind==='warn'?'alert':kind==='info'?'info':'check');
  const s=document.createElement('span'),b=document.createElement('strong');b.textContent=title;s.append(b);
  if(detail){s.append(document.createElement('br'));s.append(document.createTextNode(detail))}
  t.append(s);
  const x=document.createElement('button');x.type='button';x.className='toast-x';x.setAttribute('aria-label','Meldung schließen');x.innerHTML=ICON('x');x.onclick=()=>t.remove();t.append(x);
  box.append(t);while(box.children.length>3)box.firstChild.remove();
  if(kind!=='err')setTimeout(()=>t.remove(),kind==='warn'?8000:4500);
}
// Bestaetigungs-/Eingabedialog (natives <dialog>: Fokusfalle, Esc, Rueckgabe des Fokus).
function ask(o){return new Promise(res=>{
  const d=$('dlg'),ok=$('dlgOk'),inp=$('dlgInput');
  $('dlgTitle').textContent=o.title;
  const b=$('dlgBody');b.replaceChildren();
  for(const line of [].concat(o.body||[])){const p=document.createElement('p');p.textContent=line;b.append(p)}
  $('dlgField').hidden=!o.input;inp.required=!!o.input;
  if(o.input){$('dlgLabel').textContent=o.input.label;inp.value=o.input.value||''}
  ok.textContent=o.confirm||'OK';ok.className='btn '+(o.danger?'danger':'primary');
  $('dlgCancel').onclick=()=>d.close('cancel');
  d.onclick=e=>{if(e.target===d)d.close('cancel')};
  d.onclose=()=>res(d.returnValue==='ok'?(o.input?inp.value.trim():true):null);
  d.returnValue='';d.showModal();
  if(o.input){inp.focus();inp.select()}else (o.danger?$('dlgCancel'):ok).focus();
});}
// Tabs mit Pfeiltasten, Pos1/Ende; die Panels haengen ueber aria-controls an den Tabs.
function initTabs(){
  const tabs=[...document.querySelectorAll('[role=tab]')];
  function selectTab(t,focus){
    tabs.forEach(x=>{const on=x===t;x.setAttribute('aria-selected',on);x.tabIndex=on?0:-1;$(x.getAttribute('aria-controls')).hidden=!on});
    if(focus)t.focus();
  }
  tabs.forEach((t,i)=>{
    t.onclick=()=>selectTab(t);
    t.onkeydown=e=>{
      let n=-1;
      if(e.key==='ArrowRight')n=(i+1)%tabs.length;else if(e.key==='ArrowLeft')n=(i-1+tabs.length)%tabs.length;
      else if(e.key==='Home')n=0;else if(e.key==='End')n=tabs.length-1;
      if(n>=0){e.preventDefault();selectTab(tabs[n],true)}
    };
  });
}
// Befehl an den Roboter; then() holt danach den neuen Stand.
async function sendCmd(body,label,btn,then){
  if(btn){btn.disabled=true;btn.setAttribute('aria-busy','true')}
  try{
    const r=await j('api/command',POST(body));
    if(r.ok===false)throw new Error(r.error||'Befehl abgelehnt');
    toast(label+': gesendet');
  }catch(e){toast(label+' fehlgeschlagen.',e.message,'err')}
  finally{if(btn){btn.disabled=false;btn.removeAttribute('aria-busy')}if(then)setTimeout(then,500)}
}
(function(){
  const root=document.documentElement,mq=matchMedia('(prefers-color-scheme: dark)'),btn=$('theme');
  const eff=()=>root.dataset.theme||(mq.matches?'dark':'light');
  const paint=()=>{const dark=eff()==='dark';btn.setAttribute('aria-label',dark?'Helles Design verwenden':'Dunkles Design verwenden');btn.innerHTML=ICON(dark?'sun':'moon')};
  btn.onclick=()=>{const n=eff()==='dark'?'light':'dark';root.dataset.theme=n;try{localStorage.setItem('dl-theme',n)}catch(e){}paint()};
  mq.addEventListener('change',paint);paint();
})();
function setConn(s,failed){
  const k=failed?'lost':(s&&s.online?'online':'offline');
  attr($('conn'),'data-s',k);
  setText($('connText'),{lost:'Add-on nicht erreichbar',online:'Roboter online',offline:'Roboter offline'}[k]);
  attr($('conn'),'title',s&&s.clients&&s.clients.length?s.clients.map(c=>c.client_id).join(', '):'keine MQTT-Clients');
  const known=!failed&&s&&s.online&&s.state!==undefined;
  const bc=$('battChip'),sc=$('stateChip');
  if(bc){const b=s&&s.battery;bc.hidden=!(known&&b!=null);if(!bc.hidden){setText($('battChipText'),b+' %');attr(bc,'data-low',b<20);attr(bc,'title','Akkustand '+b+' %')}}
  if(sc){sc.hidden=!known;if(known){const raw=s.state||'UNKNOWN';setText($('stateChipText'),CHIP_ST[raw]||(ST_DE_MAP[raw])||raw);attr(sc,'title',raw);attr(sc,'data-ha',s.ha_state||'')}}
}
const CHIP_ST={CHARGING:'Aufladen',SMART_CHARGING:'Aufladen',CHARGING_COMPLETED:'Voll geladen',IDLE:'Bereit',WAITING_FOR_TASK:'Wartet',PAUSED:'Pausiert',
  SWEEPING:'Reinigen',MOPPING:'Reinigen',SWEEPING_AND_MOPPING:'Reinigen',SPOT_CLEANING:'Reinigen',SECOND_CLEANING:'Reinigen',RETURNING:'Rückfahrt',
  ERROR:'Fehler',WASHING:'Wäscht Pads',DRYING:'Trocknet',AUTO_EMPTYING:'Leert Behälter',UPGRADING:'Update',RETURNING_TO_WASH:'Rückfahrt',
  ENTERING_DOCK:'Rückfahrt',LEAVING_DOCK:'Startet',UNKNOWN:'Unbekannt'};
const LBL={
  suction:{quiet:'Leise',standard:'Standard',strong:'Max',turbo:'Turbo'},
  water:{low:'Fast trocken',medium:'Feucht',high:'Nass'},
  mode:{sweeping:'Saugen',mopping:'Wischen',sweeping_and_mopping:'Saugen und Wischen',mopping_after_sweeping:'Wischen nach dem Saugen'},
  state:{UNKNOWN:'Unbekannt',SWEEPING:'Saugt',IDLE:'Bereit',PAUSED:'Pausiert',ERROR:'Fehler',RETURNING:'Fährt zur Basis',CHARGING:'Lädt',MOPPING:'Wischt',
    DRYING:'Trocknet Wischpads',WASHING:'Wäscht Wischpads',RETURNING_TO_WASH:'Fährt zur Waschstation',BUILDING:'Erstellt Karte',SWEEPING_AND_MOPPING:'Saugt und wischt',
    CHARGING_COMPLETED:'Voll geladen',UPGRADING:'Firmware-Update',CLEAN_SUMMON:'Wird zur Reinigung gerufen',STATION_RESET:'Station wird zurückgesetzt',
    RETURNING_INSTALL_MOP:'Fährt zum Anbringen der Wischpads',RETURNING_REMOVE_MOP:'Fährt zum Abnehmen der Wischpads',WATER_CHECK:'Wasserkontrolle',
    CLEAN_ADD_WATER:'Wasser wird nachgefüllt',WASHING_PAUSED:'Wischpad-Reinigung pausiert',AUTO_EMPTYING:'Leert Staubbehälter',REMOTE_CONTROL:'Ferngesteuert',
    SMART_CHARGING:'Lädt (smart)',SECOND_CLEANING:'Zweiter Durchgang',HUMAN_FOLLOWING:'Folgt einer Person',SPOT_CLEANING:'Punktreinigung',
    RETURNING_AUTO_EMPTY:'Fährt zum Entleeren',WAITING_FOR_TASK:'Wartet auf Auftrag',STATION_CLEANING:'Station wird gereinigt',RETURNING_TO_DRAIN:'Fährt zum Abpumpen',
    DRAINING:'Wasser wird abgepumpt',AUTO_WATER_DRAINING:'Wasser wird automatisch abgepumpt',EMPTYING:'Wird entleert',DUST_BAG_DRYING:'Staubbeutel wird getrocknet',
    DUST_BAG_DRYING_PAUSED:'Staubbeutel-Trocknung pausiert',HEADING_TO_EXTRA_CLEANING:'Fährt zur Zusatzreinigung',EXTRA_CLEANING:'Zusatzreinigung',
    FINDING_PET_PAUSED:'Haustiersuche pausiert',FINDING_PET:'Sucht Haustier',SHORTCUT:'Raumliste läuft',MONITORING:'Überwachung',MONITORING_PAUSED:'Überwachung pausiert',
    INITIAL_DEEP_CLEANING:'Erste Tiefenreinigung',INITIAL_DEEP_CLEANING_PAUSED:'Erste Tiefenreinigung pausiert',SANITIZING:'Desinfiziert',
    SANITIZING_WITH_DRY:'Desinfiziert und trocknet',CHANGING_MOP:'Wechselt Wischpads',CHANGING_MOP_PAUSED:'Wischpad-Wechsel pausiert',
    FLOOR_MAINTAINING:'Bodenpflege',FLOOR_MAINTAINING_PAUSED:'Bodenpflege pausiert',REMOTE_PICKUP:'Wird abgeholt',ARRANGING_ITEMS:'Sortiert Gegenstände',
    PET_GUARDING:'Haustier-Bewachung',PET_GUARDING_PAUSED:'Haustier-Bewachung pausiert',INSTALLING_MOP:'Bringt Wischpads an',UNINSTALLING_MOP:'Nimmt Wischpads ab',
    INTELLIGENT_RECHARGING:'Lädt zwischendurch',ASSISTED_CLEANING:'Assistierte Reinigung',ENTERING_DOCK:'Fährt in die Basis',LEAVING_DOCK:'Verlässt die Basis',
    NAVIGATING_TO_CLIMBER:'Fährt zum Treppensteiger',DOCKING_TO_CLIMBER:'Dockt am Treppensteiger an',CLIMBER_DOCKED:'Am Treppensteiger',
    CLIMBER_NAVIGATING:'Fährt mit Treppensteiger',CLIMBING_STAIRS:'Steigt Treppe',CLIMBING_STAIRS_COMPLETED:'Treppe geschafft',CLIMBER_AT_DOCK:'Treppensteiger an Basis',
    CLIMBER_LEAVING_DOCK:'Treppensteiger verlässt Basis'}
};
/* Deutsche Anzeigenamen (Quelle: Tasshack-Übersetzung de.json); Rohwerte bleiben für die API unverändert. */
const lbl=(k,v)=>v==null||v===''?'–':((LBL[k]||{})[v]||(LBL[k]||{})[String(v).toUpperCase()]||v);
const ST_DE_MAP=LBL.state;
// Single Source of Truth fuer den Verbindungs-Indikator im Kopf: genau EIN Poller
// (api/state) in der gemeinsamen Shell speist Pill, Akku- und Status-Chip auf
// jeder Seite. Seiten-Skripte rufen setConn nicht selbst auf.
poll(async()=>{
  try{const s=await j('api/state?t='+Date.now());if(s.state===undefined)throw new Error('ungültige Antwort');setConn(s,false)}
  catch(e){setConn(null,true)}
},5000);
"""

_SHELL = r"""<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<meta http-equiv="cache-control" content="no-store">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<link rel="icon" href="data:,">
<title>@@TITLE@@</title>
<script>try{var t=localStorage.getItem('dl-theme');if(t==='dark'||t==='light')document.documentElement.dataset.theme=t}catch(e){}</script>
<style>@@CSS@@</style></head><body class="@@BODYCLASS@@">
@@SPRITE@@
<a class="skip" href="#main">Zum Inhalt springen</a>
<header class="top">
  <div class="brand">Dreame Local NG <small id="ver"></small></div>
  <nav class="nav" aria-label="Hauptnavigation">
    <a href="./"@@CUR_HOME@@><svg class="ic" aria-hidden="true" focusable="false"><use href="#i-dock"/></svg>Übersicht</a>
    <a href="rooms"@@CUR_ROOMS@@><svg class="ic" aria-hidden="true" focusable="false"><use href="#i-map"/></svg>Karte &amp; Räume</a>
    <a href="shortcuts"@@CUR_SHORTCUTS@@><svg class="ic" aria-hidden="true" focusable="false"><use href="#i-play"/></svg>Raumlisten</a>
    <a href="backups"@@CUR_BACKUPS@@><svg class="ic" aria-hidden="true" focusable="false"><use href="#i-map"/></svg>Sicherungen</a>
    <a href="diagnostics"@@CUR_DIAG@@><svg class="ic" aria-hidden="true" focusable="false"><use href="#i-info"/></svg>Diagnose</a>
  </nav>
  @@HDR_EXTRA@@<span class="pill" id="conn" data-s="unknown" role="status"><span class="dot"></span><span id="connText">Verbinde …</span></span>
  <span class="pill pill-info" id="battChip" hidden role="status"><svg class="ic" aria-hidden="true" focusable="false"><use href="#i-batt"/></svg><span id="battChipText">–</span></span>
  <span class="pill pill-info" id="stateChip" hidden role="status"><svg class="ic" aria-hidden="true" focusable="false"><use href="#i-mk-bolt"/></svg><span id="stateChipText">–</span></span>
  <button type="button" class="icon-btn" id="theme" aria-label="Darstellung wechseln"></button>
</header>
@@BODY@@
<div class="toasts" id="toasts" role="status" aria-live="polite"></div>
<dialog id="dlg" aria-labelledby="dlgTitle" aria-describedby="dlgBody"><form method="dialog">
  <h2 id="dlgTitle"></h2><div class="dlg-body" id="dlgBody"></div>
  <div class="field" id="dlgField" hidden><label for="dlgInput" id="dlgLabel"></label><input id="dlgInput" type="text" maxlength="60" autocomplete="off"></div>
  <div class="actions"><button type="button" class="btn" id="dlgCancel">Abbrechen</button><button type="submit" class="btn primary" id="dlgOk" value="ok">OK</button></div>
</form></dialog>
<noscript><p style="padding:1rem">Diese Oberfläche benötigt JavaScript.</p></noscript>
<script>@@COMMON_JS@@
@@PAGE_JS@@</script></body></html>"""


def _build_page(title: str, body_class: str, current: str, css: str, body: str, js: str, header_extra: str = "") -> str:
    html = (
        _SHELL.replace("@@TITLE@@", title)
        .replace("@@BODYCLASS@@", body_class)
        .replace("@@CUR_HOME@@", ' aria-current="page"' if current == "home" else "")
        .replace("@@CUR_ROOMS@@", ' aria-current="page"' if current == "rooms" else "")
        .replace("@@CUR_SHORTCUTS@@", ' aria-current="page"' if current == "shortcuts" else "")
        .replace("@@CUR_BACKUPS@@", ' aria-current="page"' if current == "backups" else "")
        .replace("@@CUR_DIAG@@", ' aria-current="page"' if current == "diag" else "")
        .replace("@@HDR_EXTRA@@", header_extra)
        .replace("@@SPRITE@@", _sprite())
        .replace("@@BODY@@", re.sub(r"@@i:([a-z-]+)@@", lambda m: _ic(m.group(1)), body))
        .replace("@@COMMON_JS@@", COMMON_JS)
        .replace("@@PAGE_JS@@", js)
        .replace("@@CSS@@", BASE_CSS + css)
    )
    return html


def _ic(name: str) -> str:
    return f'<svg class="ic" aria-hidden="true" focusable="false"><use href="#i-{name}"/></svg>'


# ------------------------------------------------------------------ Übersicht
_HOME_CSS = r"""
.wrap{max-width:62rem;margin:0 auto;padding:.5rem max(1rem,env(safe-area-inset-right)) 4rem max(1rem,env(safe-area-inset-left))}
.home{display:grid;grid-template-columns:minmax(0,1fr);gap:1rem;align-items:start}
@media (min-width:52rem){.home{grid-template-columns:minmax(0,1.15fr) minmax(0,1fr)}.home .wide{grid-column:1/-1}}
.status{display:grid;gap:1rem}
.state-line{display:flex;align-items:center;gap:.75rem;flex-wrap:wrap}
.state{font-size:1.75rem;font-weight:700;letter-spacing:-.02em;line-height:1.15}
.sub{color:var(--muted)}
.live{width:.75rem;height:.75rem;border-radius:50%;background:var(--muted);flex:none}
@media (prefers-reduced-motion:reduce){[data-ha=cleaning] .live{animation:none}}
[data-ha=cleaning] .live{background:var(--ok);animation:breathe 2.4s ease-in-out infinite}
[data-ha=docked] .live{background:var(--ok)}
[data-ha=returning] .live,[data-ha=paused] .live{background:var(--warn)}
[data-ha=error] .live{background:var(--danger)}
@keyframes breathe{50%{box-shadow:0 0 0 .45rem transparent;opacity:.55}0%,100%{box-shadow:0 0 0 0 var(--ok);opacity:1}}
.batt{display:flex;align-items:center;gap:.75rem}
.batt strong{min-width:3.25rem;font-weight:650}
.bar{flex:1;max-width:18rem;height:.625rem;border-radius:99px;background:var(--surface-2);border:1px solid var(--line);overflow:hidden}
.bar>i{display:block;height:100%;width:0;border-radius:99px;background:var(--ok);transition:width .7s cubic-bezier(.16,1,.3,1)}
.bar[data-low=true]>i{background:var(--danger)}
.meta{display:grid;grid-template-columns:repeat(auto-fit,minmax(7.5rem,1fr));gap:.75rem 1.25rem}
.meta dt{font-size:.8125rem;color:var(--muted)}
.meta dd{font-weight:600;overflow-wrap:anywhere}
.meta .full{grid-column:1/-1}
.stale .state,.stale .batt,.stale .meta{opacity:.5}
.cmds{display:grid;grid-template-columns:repeat(auto-fit,minmax(8.5rem,1fr));gap:.5rem}
.cmds .btn{min-height:2.75rem}
.params{display:flex;flex-wrap:wrap;gap:.9rem 1.1rem;align-items:end}
.params .field{flex:0 1 auto;min-width:0}
.params select{width:auto;max-width:100%}
pre{padding:.7rem .8rem;border-radius:var(--r-sm);background:var(--surface-2);font:.8125rem/1.45 var(--mono);overflow:auto;max-height:16rem}
"""

_HOME_BODY = r"""<main class="wrap" id="main" tabindex="-1">
<h1 class="sr-only">Übersicht</h1>
<div class="home" id="home">
  <div class="wide" style="display:grid;gap:.6rem" id="alerts">
    <div class="alert warn" id="lostAlert" role="alert" hidden>@@i:alert@@<div><strong>Add-on nicht erreichbar.</strong><br>Die Anzeige zeigt den letzten bekannten Stand; der Abruf wird automatisch wiederholt.</div></div>
    <div class="alert warn" id="offlineAlert" hidden>@@i:alert@@<div><strong>Roboter nicht verbunden.</strong><br>Er hat keine aktive Sitzung am lokalen Broker. Befehle erreichen ihn derzeit vermutlich nicht.</div></div>
    <div class="alert err" id="errAlert" role="alert" hidden>@@i:alert@@<div id="errText"></div><img id="errImg" class="errimg" alt="Erklärgrafik zur Meldung" hidden></div>
  </div>

  <section class="box status wide" id="status" aria-labelledby="stateLabel">
    <div class="state-line" data-ha="">
      <span class="live" aria-hidden="true"></span>
      <div>
        <p class="state" id="state"><span class="sr-only" id="stateLabel">Status: </span><span id="stateText">–</span></p>
        <p class="sub" id="substate"></p>
      </div>
    </div>
    <div class="batt"><span class="muted">Akku</span><strong id="battText">–</strong>
      <div class="bar" id="battBar" role="meter" aria-label="Akkustand" aria-valuemin="0" aria-valuemax="100"><i></i></div></div>
    <dl class="meta">
      <div><dt>Gereinigte Fläche</dt><dd id="area">–</dd></div>
      <div><dt>Reinigungszeit</dt><dd id="time">–</dd></div>
      <div><dt>Firmware</dt><dd id="fw">–</dd></div>
      <div class="full"><dt>MQTT-Clients</dt><dd id="clients">–</dd></div>
    </dl>
  </section>

  <section class="box wide" aria-labelledby="h-cmd">
    <h2 id="h-cmd">Steuerung</h2>
    <div class="cmds">
      <button type="button" class="btn primary" data-cmd="start">@@i:play@@Start</button>
      <button type="button" class="btn" data-cmd="pause">@@i:pause@@Pause</button>
      <button type="button" class="btn" data-cmd="return_to_base">@@i:dock@@Zur Basis</button>
      <button type="button" class="btn" data-cmd="stop">@@i:stop@@Stop</button>
      <button type="button" class="btn" data-cmd="locate">@@i:locate@@Finden</button>
    </div>
  </section>

  <section class="box wide" aria-labelledby="h-par">
    <h2 id="h-par">Reinigungsparameter</h2>
    <div class="params" id="params">
      <div class="field" id="f-cc" hidden><label for="cc">Individuelle Reinigung</label>
        <label class="switch"><input type="checkbox" id="cc" role="switch"><span id="ccText">Aus</span></label></div>
      <div class="field" id="f-cg" hidden><label for="cg">CleanGenius</label>
        <select id="cg"><option value="off">Aus</option><option value="routine_cleaning">An</option><option value="deep_cleaning">An &amp; Gründliche Reinigung</option></select></div>
      <div class="field" id="f-cgmode" hidden><label for="cgmode">Modus (CleanGenius)</label>
        <select id="cgmode"><option value="" disabled hidden>–</option><option value="vacuum_and_mop">Saugen und Wischen</option><option value="mop_after_vacuum">Erst saugen, dann wischen</option></select></div>
      <div class="field" id="f-suction"><label for="suction">Saugstärke</label>
        <select id="suction"><option value="" disabled hidden>–</option><option value="quiet">Leise</option><option value="standard">Standard</option><option value="strong">Max</option><option value="turbo">Turbo</option></select></div>
      <div class="field" id="f-wet" hidden><label for="wet">Wischfeuchtigkeit</label>
        <div><input type="range" id="wet" min="1" max="32" step="1" aria-describedby="wetHint"><output class="wetval" id="wetOut" for="wet"></output></div>
        <small class="muted" id="wetHint">1–5 fast trocken (Auswahlwert 5) · 6–26 feucht (16) · 27–32 nass (27)</small></div>
      <div class="field" id="f-water"><label for="water">Wischfeuchtigkeit</label>
        <select id="water"><option value="" disabled hidden>–</option><option value="low">Fast trocken</option><option value="medium">Feucht</option><option value="high">Nass</option></select></div>
      <div class="field" id="f-mode"><label for="mode">Modus</label>
        <select id="mode"><option value="" disabled hidden>–</option><option value="sweeping">Saugen</option><option value="mopping">Wischen</option><option value="sweeping_and_mopping">Saugen und Wischen</option></select></div>
    </div>
  </section>

</div>
</main>"""

_HOME_JS = r"""
const SUB_DE={cleaning:'Reinigung läuft',docked:'An der Basis',returning:'Unterwegs zur Basis',paused:'Reinigung pausiert',idle:'Bereit',error:'Eingriff nötig'};
let last={},fails=0;
function fmt(v,u){return v!=null&&v!==''?v+u:'–'}
function applyState(s,failed){
  $('home').classList.toggle('stale',!!failed);
  $('lostAlert').hidden=!failed;
  if(!s)return;
  $('ver').textContent=s.version?'v'+s.version:'';
  $('offlineAlert').hidden=failed||!!s.online;
  const raw=s.state||'UNKNOWN';
  $('stateText').textContent=lbl('state',raw);
  $('stateText').title=raw;
  $('substate').textContent=SUB_DE[s.ha_state]||'';
  document.querySelector('.state-line').dataset.ha=s.ha_state||'';
  const b=s.battery;
  $('battText').textContent=b!=null?b+' %':'–';
  const bar=$('battBar');bar.firstElementChild.style.width=(b!=null?Math.max(0,Math.min(100,b)):0)+'%';
  bar.dataset.low=b!=null&&b<20;
  if(b!=null)bar.setAttribute('aria-valuenow',b);else bar.removeAttribute('aria-valuenow');
  const err=s.error_title||s.error;
  $('errAlert').hidden=!err;
  if(err){const t=$('errText');t.replaceChildren();const st=document.createElement('strong');st.textContent='Fehler: ';t.append(st,err+(s.error_code!=null?' (Code '+s.error_code+')':''));if(s.error_desc){t.append(document.createElement('br'),s.error_desc)}const im=$('errImg');if(s.error_image){if(im.getAttribute('src')!==s.error_image)im.src=s.error_image;im.hidden=false}else{im.hidden=true;im.removeAttribute('src')}}
  $('area').textContent=fmt(s.cleaned_area,' m²');
  $('time').textContent=s.cleaning_time!=null ? s.cleaning_time+' min' : '–';
  $('fw').textContent=s.ver||'–';
  $('clients').textContent=(s.clients||[]).map(c=>c.client_id).join(', ')||'keine';
  for(const [id,key] of [['suction','suction'],['water','water']]){
    const el=$(id);if(s[key]&&document.activeElement!==el)el.value=s[key];
  }
  const modeSel=$('mode');
  if(Array.isArray(s.mode_options)){
    const want=s.mode_options.join('|');
    if(modeSel.dataset.opts!==want){
      modeSel.dataset.opts=want;
      modeSel.replaceChildren(Object.assign(new Option('–',''),{disabled:true,hidden:true}),...s.mode_options.map(o=>new Option(lbl('mode',o),o)));
    }
  }
  if(s.mode&&document.activeElement!==modeSel)modeSel.value=s.mode;
  // CleanGenius: bei "An" ersetzt die Modusauswahl Saugstärke, Wischfeuchtigkeit und Modus.
  // Individuelle Reinigung: die Raumwerte ersetzen die globalen Parameter, diese sind dann ausgegraut.
  const ccKnown=s.customized_cleaning!=null,cc=s.customized_cleaning===true&&s.customized_cleaning_available!==false;
  $('f-cc').hidden=!ccKnown;
  if(ccKnown&&document.activeElement!==$('cc'))$('cc').checked=cc;
  const cgBlock=!!s.cleangenius&&s.cleangenius!=='off';
  $('cc').disabled=cgBlock;
  $('ccText').textContent=cgBlock?'Nicht verfügbar (CleanGenius ist an)':cc?'Ein (Werte je Raum unter „Karte & Räume“)':'Aus';
  $('params').classList.toggle('cc-on',cc);
  for(const id of ['suction','water','mode','wet'])$(id).disabled=cc;
  for(const id of ['f-suction','f-water','f-wet','f-mode'])$(id).classList.add('perglobal');
  // Feuchtigkeit als Schieber 1..32, wo der Roboter einen Feuchtigkeitswert hat; sonst die Auswahl.
  const wetOn=s.wetness!=null;
  $('f-wet').hidden=!wetOn;
  if(wetOn){
    if(document.activeElement!==$('wet'))$('wet').value=s.wetness;
    showWet();
  }
  const cgOn=!!s.cleangenius&&s.cleangenius!=='off';
  $('f-cg').hidden=!s.cleangenius_available;
  $('f-cgmode').hidden=!(s.cleangenius_available&&cgOn);
  for(const id of ['f-suction','f-mode'])$(id).hidden=cgOn;
  $('f-water').hidden=cgOn||wetOn;
  if(wetOn)$('f-wet').hidden=cgOn;
  if(s.cleangenius&&document.activeElement!==$('cg'))$('cg').value=s.cleangenius;
  if(s.cleangenius_mode&&document.activeElement!==$('cgmode'))$('cgmode').value=s.cleangenius_mode;
}
const wetLabel=v=>v<=5?'Fast trocken':v>=27?'Nass':'Feucht';
function showWet(){const v=Number($('wet').value);$('wetOut').textContent=v+' · '+wetLabel(v);$('wet').title=wetLabel(v)+' ('+v+')'}
async function tick(){
  try{const s=await j('api/state?t='+Date.now());if(s.state===undefined)throw new Error('ungültige Antwort');last=s;fails=0;applyState(s,false)}
  catch(e){fails++;applyState(last.state!==undefined?last:null,true)}
}
const send=(body,label,btn)=>sendCmd(body,label,btn,tick);
document.querySelectorAll('button[data-cmd]').forEach(b=>b.onclick=()=>send({action:b.dataset.cmd},b.textContent.trim(),b));
for(const [id,prop,label] of [['suction','SUCTION_LEVEL','Saugstärke'],['water','WATER_VOLUME','Wischfeuchtigkeit'],['mode','CLEANING_MODE','Modus'],['cg','CLEANGENIUS','CleanGenius'],['cgmode','CLEANGENIUS_MODE','CleanGenius-Modus']]){
  const el=$(id);
  el.onchange=async()=>{
    if(!el.value)return;
    el.disabled=true;
    await send({set:prop,value:el.value},label+' '+(lbl(id,el.value)));
    el.disabled=false;
  };
}
$('wet').oninput=showWet;
$('wet').onchange=async()=>{const v=Number($('wet').value);$('wet').disabled=true;await send({set:'WETNESS_LEVEL',value:v},'Wischfeuchtigkeit '+v+' ('+wetLabel(v)+')');$('wet').disabled=false};
$('cc').onchange=async()=>{const el=$('cc'),want=el.checked;el.disabled=true;await send({set:'CUSTOMIZED_CLEANING',value:want},'Individuelle Reinigung '+(want?'ein':'aus'));el.disabled=false};
poll(tick,3000);
"""

PAGE = _build_page("Dreame Local NG", "home-page", "home", _HOME_CSS, _HOME_BODY, _HOME_JS)


# ---------------------------------------------------------------- Karte & Räume
_ROOMS_CSS = r"""
body.rooms-page{min-height:100vh}
.editor{display:flex;flex-direction:column;gap:.5rem;padding:0 max(.75rem,env(safe-area-inset-right)) 5rem max(.75rem,env(safe-area-inset-left))}
.stage{display:flex;flex-direction:column;gap:.5rem;position:sticky;top:0;z-index:5;background:var(--bg);padding:.4rem 0 .5rem}
.stage-bar{display:flex;flex-direction:column;gap:.35rem}
.stage-row{display:flex;align-items:center;gap:.5rem;min-height:2.125rem}
.maphint{flex:1 1 auto;min-width:0;font-size:.9375rem;font-weight:600}
.chip{display:inline-flex;align-items:center;gap:.4rem;padding:.2rem .6rem;border-radius:999px;background:var(--accent-soft);color:var(--accent-ink);font-size:.8125rem;font-weight:600;white-space:nowrap}
.chip::before{content:"";width:.5rem;height:.5rem;border-radius:50%;background:currentColor;animation:breathe2 1.4s ease-in-out infinite}
@keyframes breathe2{50%{opacity:.25}}
@media (prefers-reduced-motion:reduce){.chip::before{animation:none}}
.zoom{display:flex;align-items:center;flex:none}
.zoom .btn{min-width:2.75rem}
.stage-body{position:relative;height:36dvh;min-height:13rem}
.viewport{position:absolute;inset:0;overflow:auto;touch-action:none;display:flex;background:var(--map-bg);border:1px solid var(--line);border-radius:var(--r);overscroll-behavior:contain}
.zoomer{position:relative;flex:none;margin:auto;width:100%}
#mapimg{display:block;width:100%;height:100%;opacity:0;transition:opacity .35s ease-out}
#mapimg.ready{opacity:1}
.rotbox{position:absolute;left:50%;top:50%}
.zoomer::before{content:"";position:absolute;inset:0;background:var(--scrim);pointer-events:none}
.stage-msg{position:absolute;inset:0;display:grid;place-content:center;justify-items:center;gap:.6rem;padding:1.25rem;text-align:center;border:1px dashed var(--line-strong);border-radius:var(--r);background:var(--surface)}
.stage-msg h2{font-size:1.0625rem;text-wrap:balance}
.stage-msg p{color:var(--muted);max-width:28rem;overflow-wrap:anywhere}
.actionbar{display:flex;flex-wrap:wrap;align-items:center;gap:.4rem}
.actionbar .abhint{flex:1 1 11rem;min-width:0;font-size:.8125rem;line-height:1.35;order:0}
.actionbar .grp{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:.4rem;margin-left:auto}
.actionbar .btn{flex:0 1 auto;min-width:0;padding-inline:.6rem;overflow-wrap:anywhere}
@media (min-width:24rem){.actionbar .btn{white-space:nowrap}}
@media (max-height:34rem) and (orientation:landscape){.stage{position:static}.stage-body{height:75dvh}}

#overlay{--u:1;--ul:1;position:absolute;inset:0;width:100%;height:100%;touch-action:none}
#overlay.drawing{cursor:crosshair}
#overlay:focus-visible{outline-offset:-3px}
#overlay .room rect{fill:var(--c);fill-opacity:.22;stroke:rgb(0 0 0/.5);stroke-width:1px;vector-effect:non-scaling-stroke;cursor:pointer;transition:fill-opacity .12s}
#overlay .room:hover rect{fill-opacity:.4}
#overlay .room.sel rect{fill-opacity:.45;stroke:var(--ov-sel);stroke-width:3px}
#overlay.drawing .room rect{cursor:crosshair}
#overlay text{pointer-events:none;font:700 calc(var(--ul)*12px)/1 var(--font);fill:#fff;paint-order:stroke;stroke:rgb(0 0 0/.8);stroke-width:calc(var(--ul)*3px);stroke-linejoin:round;text-anchor:middle;dominant-baseline:central}
#overlay .zone text{font-size:calc(var(--ul)*11px);font-weight:650}
.zone rect{vector-effect:non-scaling-stroke;stroke-width:2px;pointer-events:none}
.z-nogo rect{fill:url(#hatch);stroke:var(--z-nogo)}
.z-nomop rect{fill:color-mix(in srgb,var(--z-nomop) 25%,transparent);stroke:var(--z-nomop);stroke-dasharray:6 4}
.z-clean rect{fill:color-mix(in srgb,var(--z-clean) 25%,transparent);stroke:var(--z-clean)}
.zone line{vector-effect:non-scaling-stroke;pointer-events:none;stroke-linecap:round}
.zone .halo{stroke:#fff;stroke-width:6px;stroke-opacity:.9}
.zone .core{stroke:var(--ov-ink);stroke-width:3px}
#pathLine{fill:none;stroke:var(--path);stroke-width:2px;stroke-opacity:.9;stroke-linejoin:round;vector-effect:non-scaling-stroke;pointer-events:none}
#gMarkers{pointer-events:none}
.mapname{display:inline-flex;align-items:center;gap:.4rem;min-height:2.125rem;max-width:min(22rem,100%);border-radius:var(--r-sm);border:1px solid var(--line-strong);background:var(--surface-2);color:var(--ink);align-self:center;flex:0 1 auto;min-width:0;padding-left:.8rem}
.mapname .ic{flex:none;width:1.05rem;height:1.05rem}
.mapname select{width:auto;min-width:0;flex:1 1 auto;min-height:2.125rem;padding:.25rem .8rem .25rem 0;border:0;background:transparent;font-weight:650;font-size:.9375rem;line-height:1.2;text-overflow:ellipsis;cursor:pointer}
.mapname:focus-within{outline:2px solid var(--accent);outline-offset:2px}
.mapname select:focus-visible{outline:none}
.mklegend{display:flex;flex-wrap:wrap;gap:.25rem;flex:1 1 auto;min-width:0}
@media (max-width:40rem){.mklegend .lb{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}.mklegend .btn{min-width:2.5rem;justify-content:center}}
.mklegend .btn{padding-inline:.5rem;gap:.3rem}
.mklegend .btn .ic{width:1.05rem;height:1.05rem}
.mklegend .btn:not([aria-pressed=true]){color:var(--muted)}
#overlay.hide-charger .mk-charger,#overlay.hide-carpet .mk-carpet,#overlay.hide-furn .mk-furn,#overlay.hide-pt .mk-pt,#overlay.hide-obs .mk-obs,#overlay.hide-dir .rdir{display:none}
.mk-carpet polygon.halo{fill:none;stroke:#fff;stroke-opacity:.7;stroke-width:3.5px;stroke-linejoin:round;vector-effect:non-scaling-stroke}
.mk-carpet polygon.core{fill:url(#hatchC);stroke:var(--ov-ink);stroke-opacity:.8;stroke-width:1.25px;stroke-linejoin:round;vector-effect:non-scaling-stroke}
.mk-furn rect.chk{fill:url(#furnChk);stroke:none}
.mk-furn rect{fill:rgb(255 255 255/.28);stroke:var(--ov-ink);stroke-opacity:.65;stroke-width:1.25px;vector-effect:non-scaling-stroke}
.mk-charger circle{fill:var(--ov-ink);stroke:#fff;stroke-width:2px;vector-effect:non-scaling-stroke}
.mk-charger path{fill:#fff;stroke:none}
.mk-obs>circle:first-of-type{fill:var(--warn);stroke:#fff;stroke-width:2px;vector-effect:non-scaling-stroke}
.mk-obs use{color:var(--bg);fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round;pointer-events:none}
.mk-obs .bd{fill:var(--ink);stroke:var(--bg);stroke-width:1.5px;vector-effect:non-scaling-stroke}
#overlay .mk-obs .cnt{font:700 9px var(--font);fill:var(--bg);stroke:none;text-anchor:middle;dominant-baseline:central;pointer-events:none}
.mk-pt .halo{fill:none;stroke:#fff;stroke-width:5px;stroke-opacity:.85;vector-effect:non-scaling-stroke}
.mk-pt circle.ring{fill:none;stroke:var(--z-clean);stroke-width:2.5px;vector-effect:non-scaling-stroke}
.mk-pt circle.dot{fill:var(--z-clean);stroke:#fff;stroke-width:1px;vector-effect:non-scaling-stroke}
.mk-hit{outline:none}
#overlay:not(.drawing) .mk-hit{pointer-events:all;cursor:pointer}
.mk-hit:focus-visible circle:first-of-type{stroke:var(--focus);stroke-width:3px}
.rtype{pointer-events:none;color:#fff}
.rtype use{filter:drop-shadow(0 0 1.5px rgb(0 0 0/.9)) drop-shadow(0 0 1px rgb(0 0 0/.9))}
.rdir path{fill:none;stroke-linecap:round;stroke-linejoin:round;vector-effect:non-scaling-stroke}
.rdir .halo{stroke:rgb(0 0 0/.8);stroke-width:4.5px}
.rdir .core{stroke:#fff;stroke-width:2px}
#gRobot{pointer-events:none}
#gRobot circle.pulse{fill:var(--ov-ink);fill-opacity:.18;stroke:none;display:none}
#gRobot.active circle.pulse{display:block;animation:rpulse 1.6s ease-out infinite}
@keyframes rpulse{from{transform:scale(1);opacity:1}to{transform:scale(2.2);opacity:0}}
@media (prefers-reduced-motion:reduce){#gRobot.active circle.pulse{animation:none}}
#gRobot circle:not(.pulse){fill:#fff;stroke:var(--ov-ink);stroke-width:2px;vector-effect:non-scaling-stroke}
#gRobot path.cone{fill:url(#gConeFill);stroke:none}
#gRobot path.cone{filter:drop-shadow(0 0 1.5px rgba(20,24,28,.55))}
#gRobot .cone-s{stop-color:#fff;stop-opacity:.9}
#gRobot .cone-s.e{stop-opacity:0}
#gDraft{pointer-events:none}
#overlay{user-select:none;-webkit-user-select:none;-webkit-touch-callout:none}
.zone.editing rect{stroke-width:3px}
.zone.editing .core{stroke:var(--accent)}
#gEdit circle.hit{fill:transparent;pointer-events:all;cursor:grab;touch-action:none}
#gEdit circle.hd{fill:#fff;stroke:var(--ov-ink);stroke-width:2.5px;vector-effect:non-scaling-stroke;pointer-events:none}
#gEdit.nohit circle.hit{pointer-events:none}
#gEdit circle.hit:hover+circle.hd,#gEdit circle.hit.on+circle.hd{fill:var(--accent)}
.dr{fill:rgb(255 255 255/.25);stroke:var(--ov-ink);stroke-width:2px;stroke-dasharray:5 4;vector-effect:non-scaling-stroke}
.dr-pt{fill:var(--ov-ink);stroke:#fff;stroke-width:2px;vector-effect:non-scaling-stroke}
.cross{stroke:var(--ov-ink);stroke-width:2px;vector-effect:non-scaling-stroke}

.panel{display:grid;grid-template-columns:minmax(0,1fr);gap:.75rem;align-content:start;padding-top:.25rem}
.tabpanel{display:grid;grid-template-columns:minmax(0,1fr);gap:.9rem;align-content:start}
.hint{color:var(--muted);font-size:.9375rem;text-wrap:pretty}
.listhead{display:flex;flex-wrap:nowrap;align-items:center;gap:.25rem}
.listhead h2{flex:1 1 auto;min-width:0;font-size:.9375rem;font-weight:650;white-space:nowrap}
.listhead .btn{flex:none;gap:.35rem;padding-inline:.55rem}
.roomlist{display:grid;gap:.2rem}
.roomlist li{display:grid;grid-template-columns:auto minmax(0,1fr);align-items:center;column-gap:.15rem}
.roomlist .rhead{grid-column:2;display:flex;flex-wrap:wrap;align-items:center;gap:.15rem;min-width:0}
.roomlist .rord{grid-column:1;grid-row:1/3;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:.1rem}
.roomlist li.noord .rhead,.roomlist li.noord .rattr{grid-column:1/-1}
.roomlist .btn.sm{flex:none;padding-inline:.55rem}
.sortbar{display:flex;align-items:center;gap:.6rem}
.sortbar label{flex:none;font-size:.8125rem;font-weight:600;color:var(--muted)}
.listtop{display:grid;gap:.75rem}
.sortbar select,.listtop input[type=search]{min-height:var(--field-sm);font-size:.875rem}
.sortbar select{flex:1 1 auto;min-width:0}
.sortbar .btn{flex:none}
.rbtn .rt{margin-left:.4rem;font-size:.8125rem;font-weight:600;font-variant-numeric:tabular-nums;color:var(--muted);white-space:nowrap}
.rbtn .rt.unsure{text-decoration:underline dashed;text-decoration-color:var(--line-strong);text-underline-offset:.2em}
.rbtn.is-hidden{opacity:.55;text-decoration:line-through}
.rbtn .ord{display:inline-block;min-width:1.4em;margin-right:.15rem;font-weight:700;font-variant-numeric:tabular-nums;color:var(--muted)}
.rbtn[aria-pressed=true] .ord{color:inherit}
.rattr{grid-column:2;display:flex;flex-wrap:wrap;align-items:center;gap:.3rem .4rem;padding:0 .35rem .5rem .35rem;min-width:0;font-size:.8125rem;line-height:1.3}
.rattr .chip2{display:inline-flex;align-items:baseline;gap:.35rem;padding:.12rem .6rem;border-radius:999px;background:var(--surface-2);color:var(--ink);font-weight:650;font-variant-numeric:tabular-nums}
.rattr .chip2 small{font-size:.6875rem;font-weight:500;color:var(--muted)}
.rattr .chip2.floor{box-shadow:inset 0 0 0 1px var(--line-strong)}
.rattr .parsel{display:inline-flex;align-items:center;gap:.3rem;padding-left:.5rem}
.rattr .parsel[hidden]{display:none}
.rattr .parsel .tic{display:inline-flex;align-items:center;gap:.1rem}
.rattr .parsel .ic{width:1rem;height:1rem}
.roomlist .rgrip,.roomlist .rmv{display:none}
.roomlist.can-order .rgrip{display:inline-flex;align-items:center;justify-content:center;width:1.9rem;height:2.4rem;color:var(--muted);cursor:grab;touch-action:none;user-select:none;-webkit-user-select:none;font-size:1.1rem}
.roomlist.can-order .rgrip:active{cursor:grabbing}
.roomlist.can-order .rmv{display:inline-flex;padding-inline:.35rem}
.roomlist li.dragging{opacity:.4;outline:2px solid var(--accent)}
.rghost{position:fixed;z-index:1000;pointer-events:none;opacity:.6;background:var(--surface-2);box-shadow:0 4px 14px rgb(0 0 0/.3);border-radius:var(--r-sm)}
.rattr .cs.off{opacity:.45}
.rattr .cs input.csnum{width:3.2rem;min-height:0;padding:.12rem .2rem;border:0;background:transparent;font:inherit;font-weight:650;text-align:center}
.switch[hidden]{display:none}
.actionbar .switch{white-space:nowrap;flex:none}
.params.cc-on .field.perglobal{opacity:.45}
.params input[type=range]{width:min(16rem,70vw);accent-color:var(--accent)}
.wetval{font-variant-numeric:tabular-nums;font-weight:650;margin-left:.4rem}
.rattr .typechip{display:inline-flex;align-items:center;gap:.3rem;padding-left:.5rem}
.rattr .typechip .tic{display:inline-grid;place-items:center}
.rattr .typechip .ic{width:1rem;height:1rem}
.rattr select.floorsel{width:auto;min-height:0;padding:.12rem .4rem;border:0;font:inherit;font-weight:650;cursor:pointer}
.rattr .chip2.unsure{background:transparent;color:var(--muted);box-shadow:inset 0 0 0 1px var(--line-strong);outline:0}
.rattr .rbr{flex:0 0 100%;height:0}
.rattr dl{display:flex;flex-wrap:wrap;gap:.2rem .85rem;min-width:0;flex-basis:100%;margin-top:.1rem}
.rattr dl>div{display:flex;align-items:baseline;gap:.3rem}
.rattr dt{color:var(--muted)}
.rattr dd{font-weight:650;font-variant-numeric:tabular-nums;color:var(--ink)}
.rattr .unsure dd{color:var(--muted);text-decoration:underline dashed;text-decoration-color:var(--line-strong);text-underline-offset:.2em}
.rbtn{display:grid;grid-template-columns:auto 1fr auto;align-items:center;gap:.6rem;flex:1 1 9rem;min-width:0;min-height:2.75rem;padding:.35rem .35rem;border:1px solid transparent;border-radius:var(--r-sm);background:transparent;color:inherit;font:inherit;text-align:left;cursor:pointer;transition:background-color .12s}
.rbtn:hover{background:var(--surface-2)}
.rbtn[aria-pressed=true]{background:var(--accent-soft);border-color:var(--accent);color:var(--accent-ink)}
.rbtn .rn{overflow-wrap:anywhere;font-weight:550}
.rbtn .rid{font-size:.8125rem;color:var(--muted)}
.rbtn .dot{width:.8rem;height:.8rem;background:var(--c)}
.tools{display:grid;grid-template-columns:1fr 1fr;gap:.4rem}
.tool{justify-content:flex-start}
.sw{display:inline-block;width:1.1rem;height:1.1rem;border-radius:4px;border:2px solid;flex:none}
.sw-nogo{border-color:var(--z-nogo);background:repeating-linear-gradient(45deg,color-mix(in srgb,var(--z-nogo) 33%,transparent) 0 3px,transparent 3px 6px)}
.sw-nomop{border:2px dashed var(--z-nomop);background:color-mix(in srgb,var(--z-nomop) 25%,transparent)}
.sw-wall{border:0;border-top:3px solid var(--ink);border-radius:0;height:0;width:1.2rem;align-self:center;transform:rotate(-30deg)}
.sw-clean{border-color:var(--z-clean);background:color-mix(in srgb,var(--z-clean) 25%,transparent)}
.zonelist li{display:flex;align-items:center;gap:.6rem;min-height:2.5rem;border-bottom:1px solid var(--line)}
.zonelist li:last-child{border-bottom:0}
.zonelist li span.zl{flex:1}
.stack{display:grid;gap:.5rem}
.opt{display:grid;gap:.25rem}
.opt p{font-size:.8125rem;color:var(--muted)}
.rotbtns{display:flex;flex-wrap:wrap;gap:.4rem}
.rotbtns .btn{gap:.35rem}
.rotbtns .ic{transition:transform .15s}
.btn.warn-text{color:var(--danger)}
.btn.warn-text:disabled{color:var(--muted)}

@media (min-width:60rem){
  body.rooms-page{height:100vh;height:100dvh;overflow:hidden}
  .editor{display:grid;grid-template-columns:minmax(0,1fr) 30rem;gap:1.25rem;height:calc(100vh - var(--hdr));height:calc(100dvh - var(--hdr));min-height:30rem;padding-bottom:1rem}
  .stage{position:static;padding:0;min-height:0}
  .stage-body{height:auto;flex:1;min-height:0}
  .panel{display:flex;flex-direction:column;overflow:hidden;min-height:0;padding:.25rem .25rem 1rem 0}
  .panel>.tabs,.panel>.alert{flex:none}
  .panel>.tabpanel{flex:1 1 auto;min-height:0;overflow:auto;padding-right:.25rem}
  /* Räume: Kopf (Titel, Sortierung, Suche) bleibt stehen, nur die Liste scrollt */
  .panel>#p-rooms:not([hidden]){display:flex;flex-direction:column;overflow:hidden;padding-right:0}
  #p-rooms>.listtop{flex:none}
  #p-rooms>.roomlist{flex:1 1 auto;min-height:0;overflow:auto;align-content:start;padding-right:.25rem}
  #p-rooms>.hint{flex:none}
}
"""

_ROOMS_BODY = r"""<main class="editor" id="main" tabindex="-1">
<h1 class="sr-only">Karte &amp; Räume</h1>
<section class="stage" aria-label="Karte">
  <div class="stage-bar">
    <div class="stage-row">
      <div class="mapname" id="mapName" role="group" aria-label="Aktive Karte" hidden>@@i:map@@<select id="mapSel" aria-label="Karte wechseln"></select></div>
      <div class="mklegend" id="mklegend" role="group" aria-label="Anzeige auf der Karte" hidden>
        <button type="button" class="btn sm quiet" data-mk="charger" aria-pressed="true">@@i:mk-bolt@@<span class="lb">Station</span></button>
        <button type="button" class="btn sm quiet" data-mk="carpet" aria-pressed="true">@@i:mk-carpet@@<span class="lb">Teppiche</span></button>
        <button type="button" class="btn sm quiet" data-mk="furn" aria-pressed="true">@@i:mk-furn@@<span class="lb">Möbel</span></button>
        <button type="button" class="btn sm quiet" data-mk="obs" aria-pressed="true">@@i:mk-obs@@<span class="lb">Hindernisse</span></button>
        <button type="button" class="btn sm quiet" data-mk="pt" aria-pressed="true">@@i:mk-target@@<span class="lb">Ziel</span></button>
        <button type="button" class="btn sm quiet" data-mk="dir" aria-pressed="true">@@i:mk-dir@@<span class="lb">Bodenrichtung</span></button>
      </div>
    </div>
    <div class="stage-row">
      <p class="maphint" id="maphint" aria-live="polite">Karte wird geladen …</p>
      <button type="button" class="btn sm" id="toolCancel" hidden>@@i:x@@Abbrechen</button>
      <span class="chip" id="sync" role="status" hidden>Karte wird aktualisiert …</span>
      <div class="zoom" role="group" aria-label="Zoom">
        <button type="button" class="btn sm quiet" id="zoomOut" aria-label="Verkleinern">@@i:minus@@</button>
        <button type="button" class="btn sm quiet" id="zoomReset" aria-label="Zoom zurücksetzen">1×</button>
        <button type="button" class="btn sm quiet" id="zoomIn" aria-label="Vergrößern">@@i:plus@@</button>
      </div>
    </div>
  </div>
  <div class="stage-body">
    <div class="viewport" id="viewport" hidden>
      <div class="zoomer" id="zoomer">
      <div class="rotbox" id="rotbox">
        <img id="mapimg" alt="Karte der Wohnung" decoding="async" draggable="false">
        <svg id="overlay" preserveAspectRatio="none" role="img" aria-label="Räume und Zonen auf der Karte" tabindex="-1">
          <defs><pattern id="furnChk" width="8" height="8" patternUnits="userSpaceOnUse"><rect width="4" height="4" style="fill:var(--ov-ink)" fill-opacity=".32"/><rect x="4" y="4" width="4" height="4" style="fill:var(--ov-ink)" fill-opacity=".32"/></pattern><pattern id="hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="8" style="stroke:var(--z-nogo)" stroke-width="2.4" stroke-opacity=".75"/></pattern><pattern id="hatchC" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)"><line x1="0" y1="0" x2="0" y2="7" style="stroke:var(--ov-ink)" stroke-width="1.2" stroke-opacity=".55"/></pattern></defs>
          <g id="gRooms"></g><g id="gZones"></g><polyline id="pathLine"/>
          <g id="gMarkers"></g>
          <g id="gRobot" style="display:none"><defs><radialGradient id="gConeFill" gradientUnits="userSpaceOnUse" cx="0" cy="0" r="46"><stop offset="0.15" class="cone-s"/><stop offset="1" class="cone-s e"/></radialGradient></defs><path class="cone" d="M0 0L40 -23A46 46 0 0 1 40 23Z"/><circle class="pulse" r="11"/><circle r="9"/></g>
          <g id="gDraft"></g>
          <g id="gEdit"></g>
        </svg>
      </div>
      </div>
    </div>
    <div class="stage-msg" id="stageMsg"><h2>Karte wird geladen …</h2></div>
  </div>
  <div class="actionbar" id="actionbar" role="toolbar" aria-label="Raumaktionen" aria-describedby="hint">
    <label class="switch" id="ccWrap" hidden title="Raumwerte statt der globalen Reinigungsparameter verwenden"><input type="checkbox" id="ccSw" role="switch"><span>Individuelle Reinigung</span></label>
    <button type="button" class="btn primary" id="clean" disabled>@@i:play@@Räume reinigen</button>
    <p class="hint abhint" id="hint"></p>
    <div class="grp">
      <button type="button" class="btn" id="split" aria-pressed="false" disabled>@@i:split@@Teilen</button>
      <button type="button" class="btn" id="merge" disabled>@@i:merge@@Zusammenführen</button>
    </div>
  </div>
</section>

<aside class="panel" aria-label="Werkzeuge">
  <div class="alert warn" id="offlineAlert" hidden>@@i:alert@@<div><strong>Roboter nicht verbunden.</strong><br>Befehle erreichen ihn derzeit vermutlich nicht.</div></div>
  <div class="tabs" role="tablist" aria-label="Bereiche">
    <button type="button" role="tab" id="t-rooms" aria-controls="p-rooms" aria-selected="true">@@i:rooms@@Räume</button>
    <button type="button" role="tab" id="t-zones" aria-controls="p-zones" aria-selected="false" tabindex="-1">@@i:zones@@Zonen</button>
    <button type="button" role="tab" id="t-map" aria-controls="p-map" aria-selected="false" tabindex="-1">@@i:map@@Karte</button>
  </div>

  <section class="tabpanel" role="tabpanel" id="p-rooms" aria-labelledby="t-rooms">
    <div class="listtop">
    <div class="listhead"><h2>Räume <span class="muted" id="roomCount"></span></h2>
      <button type="button" class="btn sm" id="showHidden" hidden></button><button type="button" class="btn sm" id="selAll">Alle</button><button type="button" class="btn sm" id="selNone">Keine</button></div>
    <div class="sortbar" id="sortbar" hidden><label for="roomSort">Sortieren nach</label>
      <select id="roomSort"><option value="order">Reinigungsreihenfolge</option><option value="name">Name</option><option value="times">Anzahl Reinigungen</option><option value="id">ID (#Nr)</option></select>
      <button type="button" class="btn sm quiet" id="sortDir"></button></div>
    <input type="search" id="roomFilter" placeholder="Raum suchen" aria-label="Räume filtern" autocomplete="off" hidden>
    </div>
    <ul class="roomlist" id="roomlist"></ul>
    <p class="hint" id="roomEmpty" hidden>Keine Räume erkannt.</p>
  </section>

  <section class="tabpanel" role="tabpanel" id="p-zones" aria-labelledby="t-zones" hidden>
    <div class="tools" role="group" aria-label="Zonenart">
      <button type="button" class="btn tool" data-zone="nogo" aria-pressed="false"><span class="sw sw-nogo"></span>Sperrzone</button>
      <button type="button" class="btn tool" data-zone="nomop" aria-pressed="false"><span class="sw sw-nomop"></span>Wisch-Verbot</button>
      <button type="button" class="btn tool" data-zone="wall" aria-pressed="false"><span class="sw sw-wall"></span>Virtuelle Wand</button>
      <button type="button" class="btn tool" data-zone="clean" aria-pressed="false"><span class="sw sw-clean"></span>Reinigungszone</button>
    </div>
    <p class="hint" id="zonehint" aria-live="polite"></p>
    <div><div class="listhead"><h2>Zonen auf der Karte</h2></div>
      <ul class="zonelist" id="zonelist"></ul><p class="hint" id="zoneEmpty">Keine Zonen.</p></div>
    <div class="stack">
      <button type="button" class="btn" id="zoneSave">Zonen speichern</button>
      <button type="button" class="btn" id="zoneClean" disabled>Bereich reinigen</button>
      <button type="button" class="btn quiet warn-text" id="zoneClear">@@i:trash@@Alle Zonen löschen</button>
    </div>
  </section>

  <section class="tabpanel" role="tabpanel" id="p-map" aria-labelledby="t-map" hidden>
    <div class="opt"><button type="button" class="btn" id="fastmap">Schnellkartierung</button>
      <p>Der Roboter fährt los und erstellt die Karte neu.</p></div>
    <div class="opt"><button type="button" class="btn" id="reload">@@i:refresh@@Aktualisieren</button>
      <p>Lädt Karte und Zonen neu. Ungesendete Zonenänderungen gehen dabei verloren.</p></div>
    <div class="opt"><button type="button" class="btn" id="request">@@i:map@@Karte anfordern</button>
      <p>Der Roboter wird gebeten, die aktuelle Karte hochzuladen.</p></div>
    <div class="opt"><button type="button" class="btn" id="mapSave">Aktuelle Karte speichern</button>
      <p>Legt die Karte im Roboter als gespeicherte Karte ab.</p></div>
    <div class="opt"><button type="button" class="btn" id="backup">Karte sichern</button>
      <p>Der Roboter lädt eine Sicherung hierher hoch (Seite „Sicherungen“, nur Ansicht).</p></div>
    <div class="opt" id="mapRotBox"><span id="mapRotLabel">Karte drehen auf (gegen den Uhrzeigersinn)</span>
      <div class="rotbtns" role="group" aria-labelledby="mapRotLabel">
        <button type="button" class="btn sm" data-rot="0"></button>
        <button type="button" class="btn sm" data-rot="90"></button>
        <button type="button" class="btn sm" data-rot="180"></button>
        <button type="button" class="btn sm" data-rot="270"></button>
      </div></div>
    <div class="opt" id="mapMgmt">
      <button type="button" class="btn" id="mapRename">Karte umbenennen</button></div>
  </section>
</aside>
</main>"""

_ROOMS_JS = r"""
const palette=['#4c78a8','#f58518','#54a24b','#b279a2','#72b7b2','#e45756','#9d755d','#bab0ac'];
let viewPref=(()=>{try{return localStorage.getItem('mapView')||'auto'}catch(e){return 'auto'}})();
const setViewPref=v=>{viewPref=v;try{localStorage.setItem('mapView',v)}catch(e){}};
let mapVer='',data=null,selected=new Set(),splitMode=false,splitPts=[],splitRoom=null;
let zones={line:[],rect:[],mop:[]},cleanZones=[],zoneMode=null,editRef=null,zoneExtra={},zonesDirty=false;
let roomsSig='',zsig='',pathSig='',zkey='',dimKey='',inflight=false,pending=null,holdZones=0,zoomF=1,rotA=0,U=1,UL=1,cursor=null,kbdMode=false,mouse=null,robotState={},loadFailed=false,imgFailed=false;
const ZOOMS=[1,1.5,2,3,4,6,8],ZMAX=8;
const ZONE_NAMES={nogo:'Sperrzone',nomop:'Wisch-Verbot',wall:'Virtuelle Wand',clean:'Reinigungszone'};
const rotbox=$('rotbox'),img=$('mapimg'),overlay=$('overlay'),viewport=$('viewport'),zoomer=$('zoomer'),listEl=$('roomlist'),hint=$('hint');
const gRooms=$('gRooms'),gZones=$('gZones'),gRobot=$('gRobot'),gMarkers=$('gMarkers'),gDraft=$('gDraft'),gEdit=$('gEdit'),pathLine=$('pathLine'),hatch=$('hatch'),furnChk=$('furnChk');
const roomEls=new Map();
const NS='http://www.w3.org/2000/svg';
const svg=(tag,a)=>{const n=document.createElementNS(NS,tag);for(const k in a)n.setAttribute(k,a[k]);return n};
const plural=(n,one,many)=>n+' '+(n===1?one:many);

function colorFor(id){return palette[(Number(id)-1+palette.length)%palette.length]}
function toPx(x,y){return [(x-data.origin[0])/data.grid,data.height-1-(y-data.origin[1])/data.grid]}
function toMap(px,py){return [Math.round(data.origin[0]+px*data.grid),Math.round(data.origin[1]+(data.height-1-py)*data.grid)]}
let showHidden=(()=>{try{return localStorage.getItem('showHiddenRooms')==='1'}catch(e){return false}})();
// Ausgeblendete Raeume (delsr) werden nicht gezeichnet und nicht gelistet, ausser der Umschalter ist an.
function visibleRooms(){return ((data&&data.rooms)||[]).filter(r=>showHidden||!r.hidden)}
// Nachbarschaft laut seg_inf.nei_id: true/false, null = keine Daten (dann keine Warnung)
function adjacent(a,b){
  const ra=((data&&data.rooms)||[]).find(r=>r.id===a),rb=((data&&data.rooms)||[]).find(r=>r.id===b);
  const na=ra&&ra.nei,nb=rb&&rb.nei;
  if(!na&&!nb)return null;
  return (na||[]).includes(b)||(nb||[]).includes(a);
}
function roomName(id){const r=((data&&data.rooms)||[]).find(x=>x.id===id);return (r&&r.name)||('Raum '+id)}
function svgPt(ev){const p=overlay.createSVGPoint();p.x=ev.clientX;p.y=ev.clientY;const q=p.matrixTransform(overlay.getScreenCTM().inverse());return [Math.max(0,Math.min(data.width,q.x)),Math.max(0,Math.min(data.height,q.y))]}

// ---- Laden
function setStage(kind,msg){
  const box=$('stageMsg');
  put(viewport,'hidden',!!kind);put(box,'hidden',!kind);
  if(!kind)return;
  box.replaceChildren();
  const h=document.createElement('h2'),p=document.createElement('p'),row=document.createElement('div');row.className='actions';
  const btn=(label,fn,cls)=>{const b=document.createElement('button');b.type='button';b.className='btn '+(cls||'');b.textContent=label;b.onclick=fn;row.append(b)};
  if(kind==='nomap'){
    h.textContent='Noch keine Karte';p.textContent='Der Roboter hat noch keine Karte hochgeladen. Mit „Karte anfordern“ bittet das Add-on ihn darum.';
    btn('Karte anfordern',requestMap,'primary');btn('Erneut prüfen',()=>load(true));
    $('maphint').textContent='Keine Karte vorhanden';
  }else{
    h.textContent='Karte konnte nicht geladen werden';p.textContent=msg||'Unbekannter Fehler.';
    btn('Erneut versuchen',()=>{mapVer='';load(true)},'primary');
    $('maphint').textContent='Karte nicht verfügbar';
  }
  box.append(h,p,row);
}
function syncZones(){
  const z=data.zones||{};
  zones={line:(z.line||[]).map(a=>a.slice(0,4)),rect:(z.rect||[]).map(a=>a.slice(0,4)),mop:(z.mop||[]).map(a=>a.slice(0,4))};
  zoneExtra={nocpt:z.nocpt||[],addcpt:z.addcpt||[]};
  zd.reset();if(editRef&&editRef.k!=='clean')editRef=null;
  zsig=JSON.stringify(z);zkey='';
}
async function load(force){
  try{
    const d=await j('api/rooms?t='+Date.now()+'&view='+viewPref);
    loadFailed=false;
    if(!d.ok){data=null;roomsSig='';setStage('nomap',d.error);renderLists();return}
    data=d;
    const nz=JSON.stringify(d.zones||{});
    if(force){syncZones();cleanZones=[];editRef=null;zonesDirty=false;holdZones=0}
    else if(!zonesDirty&&Date.now()>holdZones&&nz!==zsig)syncZones();
    if(!imgFailed)setStage(null);
    fillMaps(d.maps);
    const hid=(d.rooms||[]).filter(r=>r.hidden).map(r=>r.id).join('.');
    const ver=d.view+'-'+d.map_id+'-'+d.mtime+'-'+d.width+'x'+d.height+'-h'+hid+(showHidden?'a':'');
    if(ver!==mapVer){mapVer=ver;imgFailed=false;img.src='api/map.png?v='+encodeURIComponent(ver)+'&view='+d.view+(showHidden?'&hidden=1':'')}
    const mn=$('mapName'),nm=d.view==='live'?'Live Karte (#'+d.map_id+', '+d.width+' x '+d.height+'), nur Ansicht':mapTitle(d.map_id,d.map_name,d.width,d.height);mn.title=nm;mn.hidden=false;
    const dk=d.width+'x'+d.height;
    rotA=[90,180,270].includes(d.map_angle)?d.map_angle:0;
    const dk2=dk+'@'+rotA;
    if(dk2!==dimKey){dimKey=dk2;overlay.setAttribute('viewBox','0 0 '+d.width+' '+d.height);layoutMap()}
    render();
    checkPending();
  }catch(e){
    if(!data){setStage('error',e.message)}
    else if(!loadFailed){toast('Aktualisierung fehlgeschlagen.',e.message+' – neuer Versuch läuft.','warn')}
    loadFailed=true;
  }
}
img.addEventListener('load',()=>img.classList.add('ready'));
img.addEventListener('error',()=>{imgFailed=true;setStage('error','Das Kartenbild konnte nicht geladen werden.')});

// ---- Darstellung
// Auswahl auf existierende Raeume beschraenken (z. B. nach Zusammenfuehren/Teilen).
function pruneSelection(sel,rooms){const ids=new Set((rooms||[]).map(r=>r.id));for(const id of [...sel]) if(!ids.has(id)) sel.delete(id)}
function render(){
  if(!data) return;
  const vis=visibleRooms();
  pruneSelection(selected,vis);
  const hn=(data.rooms||[]).filter(r=>r.hidden).length,sh=$('showHidden');
  put(sh,'hidden',!hn);
  // Symbol zeigt den Folgezustand: Raeume verborgen -> offenes Auge (anzeigen), sonst geschlossenes (verbergen)
  const shKey=showHidden+':'+hn;
  if(sh.dataset.k!==shKey){
    sh.dataset.k=shKey;
    sh.innerHTML=ICON(showHidden?'eye-off':'eye')+'<span>'+hn+'</span>';
    const lab=showHidden?'Ausgeblendete Räume verbergen ('+hn+')':'Ausgeblendete Räume anzeigen ('+hn+')';
    sh.title=lab;sh.setAttribute('aria-label',lab);
  }
  const rs=showHidden+'#'+vis.map(r=>r.id+':'+(r.name||'')+':'+(r.color||'')+':'+r.bbox.join(',')+':'+JSON.stringify(r.attrs||{})).join('|');
  if(rs!==roomsSig){roomsSig=rs;buildRooms()}
  drawPath();drawRobot();
  if(drawZones())renderZoneList();
  applySelection();applyZoneUI();drawDraft();
}
// Reihenfolge-Sortierwert: Frame-cleanset (belegt) vor cleanareaorder der Kartenliste.
// Der Wert ist ein Sortierschluessel (z. B. 10, 11, 12), keine Rangzahl; die Nummer vor dem
// Raumnamen ist sein Rang unter allen Raeumen mit Wert.
// Die Position aus cleanareaorder (das schreibt die Oberflaeche beim Umreihen, wie HA) hat Vorrang; bis die Karte neu
// kommt, gilt die lokal gesetzte Position (orderOv).
const orderOv=new Map();
function orderKey(r){
  if(orderOv.has(r.id))return orderOv.get(r.id);
  const a=r.attrs||{},o=(a.settings||[]).find(x=>x.key==='order');
  const v=typeof a.order_map==='number'?a.order_map:(o&&o.value!=null?o.value:null);
  return typeof v==='number'?v:null;
}
const canOrder=r=>typeof (r.attrs||{}).order_map==='number';
const orderSig=()=>JSON.stringify(((data&&data.rooms)||[]).map(r=>[r.id,(r.attrs||{}).order_map]));
function timesOf(r){const t=((r.attrs||{}).settings||[]).find(x=>x.key==='times');return t&&typeof t.value==='number'?t.value:null}
function orderRanks(rooms){
  const k=rooms.map(r=>[orderKey(r),r.id]).filter(x=>x[0]!=null).sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
  return new Map(k.map((x,i)=>[x[1],i+1]));
}
const SORT_DEF={order:'asc',name:'asc',times:'desc',id:'asc'};
let sortDirs=(()=>{try{return JSON.parse(localStorage.getItem('roomSortDirs')||'{}')||{}}catch(e){return {}}})();
function sortDir(){const d=sortDirs[sortKey];return d==='asc'||d==='desc'?d:(SORT_DEF[sortKey]||'asc')}
let sortKey=(()=>{try{const v=localStorage.getItem('roomSort');return v&&v!=='manual'?v:'order'}catch(e){return 'order'}})();
function applySort(){
  const rooms=visibleRooms();
  put($('sortbar'),'hidden',rooms.length<2);
  const sel=$('roomSort');if(sel.value!==sortKey)sel.value=sortKey;
  const cmpNum=(a,b,desc)=>a==null?(b==null?0:1):b==null?-1:(desc?b-a:a-b);
  const nm=r=>(r.name||'Raum '+r.id);
  const desc=sortDir()==='desc',sg=desc?-1:1;
  const cmp={
    order:(a,b)=>cmpNum(orderKey(a),orderKey(b),desc),
    name:(a,b)=>sg*nm(a).localeCompare(nm(b),'de',{numeric:true,sensitivity:'base'}),
    times:(a,b)=>cmpNum(timesOf(a),timesOf(b),desc),
    id:(a,b)=>sg*(a.id-b.id),
  }[sortKey]||(()=>0);
  const bt=$('sortDir');
  bt.innerHTML=ICON(desc?'sort-desc':'sort-asc');
  const lab=(desc?'Absteigend':'Aufsteigend')+' sortiert, Richtung umkehren';
  bt.setAttribute('aria-label',lab);bt.title=lab;
  const sorted=[...rooms].sort((a,b)=>cmp(a,b)||cmpNum(orderKey(a),orderKey(b))||a.id-b.id);
  listEl.append(...sorted.map(r=>roomEls.get(r.id)&&roomEls.get(r.id).li).filter(Boolean));
  listEl.classList.toggle('can-order',sortKey==='order'&&!desc);
}
$('showHidden').onclick=()=>{showHidden=!showHidden;try{localStorage.setItem('showHiddenRooms',showHidden?'1':'0')}catch(e){}if(data)load(false)};
$('sortDir').onclick=()=>{sortDirs[sortKey]=sortDir()==='asc'?'desc':'asc';try{localStorage.setItem('roomSortDirs',JSON.stringify(sortDirs))}catch(e){}applySort()};
$('roomSort').onchange=()=>{sortKey=$('roomSort').value;try{localStorage.setItem('roomSort',sortKey)}catch(e){}applySort()};
// Bodenart direkt am Raum: Auswahl im Chip; nach einer Aenderung kommt der Bestaetigungsdialog.
// Werte (material,direction) wie mapactions.build_map_payload('set_floor'): Holz horizontal/vertikal, Fliese.
const FLOORS=[['0,0','Kein Material'],['1,0','Holz · horizontal'],['1,1','Holz · vertikal'],['2,0','Fliese'],['5,0','Mittel- bis Hochflorteppich'],['6,0','Kurzflorteppich'],['7,0','Teppich']];
const FLOOR_UNVERIFIED=new Set([0,5,6,7]); // Nutzlast nach Tasshack, am MOVA noch nicht geprüft
function floorValue(a){
  if(a.floor_code===2)return '2,0';
  if([0,5,6,7].includes(a.floor_code))return a.floor_code+',0';
  if(a.floor_code===1)return /^vert/.test(a.direction||'')?'1,1':'1,0';
  return '';
}
// Individuelle Reinigung: Wiederholungen, Modus, Saugkraft und Feuchtigkeit je Raum. Die Werte liegen am Roboter
// (Frame-cleanset, Tasshack set_custom_cleaning); eine Aenderung geht per set_cleanset als {"customeClean":[...]} an ihn.
// Ohne Individuelle Reinigung sind die Felder ausgegraut und die globalen Parameter der Uebersicht gelten.
const CS_MODES={0:'Saugen',1:'Wischen',2:'Wischen und Saugen'};
const CS_SUCTION={0:'Leise',1:'Standard',2:'Max',3:'Turbo'};
const wetBand=v=>v<=5?'Fast trocken':v>=27?'Nass':'Feucht';
const csPick=new Map(),csSig=new Map();
const cgOn=()=>!!robotState.cleangenius&&robotState.cleangenius!=='off';
const ccOn=()=>robotState.customized_cleaning===true&&!cgOn();
const CS_ROUTES={1:'Standard',2:'Intensiv',3:'Tief'};
function csVal(r,k){
  const p=csPick.get(r.id);if(p&&p[k]!=null)return p[k];
  const a=r.attrs||{},c=a.cleanset;
  if(k==='wetness')return a.wetness!=null?a.wetness:null;
  if(k==='route')return a.route!=null?a.route:null;
  if(!Array.isArray(c))return null;
  const i={suction:0,times:2,mode:4}[k];
  return typeof c[i]==='number'?c[i]:null;
}
async function csSend(r,k,v,label){
  const ok=await post({action:'set_cleanset',rooms:{[r.id]:{[k]:v}}},label);
  if(ok){const p=csPick.get(r.id)||{};p[k]=v;csPick.set(r.id,p)}
  return ok;
}
const CS_META={
  times:['Wiederholungen','Wiederholungen der Reinigung'],
  mode:['Modus','Modus (Saugen, Wischen oder beides)'],
  suction:['Saugkraft','Saugkraft 0 bis 3 (0 Leise, 1 Standard, 2 Max, 3 Turbo)'],
  wetness:['Feuchtigkeit','Feuchtigkeit 1 bis 32 (1–5 fast trocken, 6–26 feucht, 27–32 nass)'],
  route:['Route','Route (Standard, Intensiv, Tief); nur im Modus Wischen']
};
function csControl(r,k,name){
  const wrap=document.createElement('span');wrap.className='chip2 floor parsel cs';
  const ic=document.createElement('span');ic.className='tic';
  ic.innerHTML=k==='mode'?ICON('vac')+ICON('mop'):k==='wetness'||k==='route'?ICON('mop'):k==='suction'?ICON('vac'):'';
  let el;
  if(k==='wetness'){
    el=document.createElement('input');el.type='number';el.min=1;el.max=32;el.step=1;el.className='floorsel csnum';
  }else{
    el=document.createElement('select');el.className='floorsel';
    const opts=k==='times'?[1,2,3].map(n=>[n,n+'x']):k==='suction'?[0,1,2,3].map(n=>[n,String(n)]):k==='route'?Object.entries(CS_ROUTES):Object.entries(CS_MODES);
    for(const [v,l] of opts)el.append(new Option(l,v));
  }
  el.dataset.cs=k;el.dataset.id=r.id;
  el.setAttribute('aria-label',CS_META[k][0]+' von „'+name+'“');
  wrap.title=CS_META[k][1]+(ccOn()?'':' (nur mit Individueller Reinigung)');
  wrap.append(ic,el);fillCs(el,r);
  el.onchange=async()=>{
    const raw=el.value;if(raw==='')return;
    let v=Number(raw);
    if(k==='wetness')v=Math.max(1,Math.min(32,Math.round(v)));
    el.title=k==='wetness'?wetBand(v):'';
    const ok=await csSend(r,k,v,CS_META[k][0]+' von „'+name+'“');
    if(!ok)fillCs(el,r);
    else if(k==='mode')syncParams();
  };
  return wrap;
}
function fillCs(el,r){
  const k=el.dataset.cs,v=csVal(r,k);
  if(v==null){if(el.tagName==='SELECT')el.selectedIndex=-1;else el.value='';}
  else el.value=v;
  if(k==='wetness')el.title=v!=null?wetBand(v):'';
  const off=!ccOn()||(k==='route'&&csVal(r,'mode')!==1);
  el.disabled=off;
  el.closest('.cs').classList.toggle('off',off);
}
function syncParams(){
  listEl.querySelectorAll('[data-cs]').forEach(el=>{
    const r=roomEls.get(Number(el.dataset.id));
    if(r&&document.activeElement!==el)fillCs(el,r.r);
  });
  const sw=$('ccSw');if(sw){if(document.activeElement!==sw)sw.checked=ccOn();sw.disabled=cgOn();$('ccWrap').title=cgOn()?'Bei eingeschaltetem CleanGenius nicht verfügbar':'Raumwerte statt der globalen Reinigungsparameter verwenden'}
  put($('ccWrap'),'hidden',robotState.customized_cleaning==null);
}
function floorSelect(r,name){
  const a=r.attrs||{},cur=floorValue(a);
  const sel=document.createElement('select');sel.className='chip2 floor floorsel';
  sel.setAttribute('aria-label','Bodenart von „'+name+'“');sel.title='Bodenart ändern';
  if(!cur){const o=document.createElement('option');o.value='';o.textContent='Bodenart –';o.disabled=true;sel.append(o)}
  for(const [v,l] of FLOORS){const o=document.createElement('option');o.value=v;o.textContent=l;sel.append(o)}
  sel.value=cur;
  sel.onchange=async()=>{
    const v=sel.value,label=sel.options[sel.selectedIndex].textContent;
    const [material,direction]=v.split(',').map(Number);
    const body=['Neue Bodenart: '+label+'.'];
    if(FLOOR_UNVERIFIED.has(material))body.push('Diese Bodenart ist am Roboter noch nicht geprüft (Format nach der Tasshack-Integration). Prüfe danach die Raumnamen.');
    const ok=await ask({title:'Bodenart von „'+name+'“ setzen?',body,confirm:'Setzen'});
    if(ok)await post({action:'set_floor',id:r.id,material,direction},'Bodenart');
    sel.value=cur;
  };
  return sel;
}
// Raumtyp direkt am Raum: Auswahl im Chip, danach Bestaetigungsdialog. Sendet nsr (Repo-Form) mit
// bisherigem Namen und Index; Wirkung am Roboter noch nicht belegt, Typen nach Tasshack.
function typeSelect(r,name){
  const a=r.attrs||{},types=(data&&data.room_types)||{},cur=a.type!=null?String(a.type):'';
  const wrap=document.createElement('span');wrap.className='chip2 unsure typechip';
  const ic=document.createElement('span');ic.className='tic';ic.innerHTML=ICON('rt-'+(cur in types?cur:'0'));
  const sel=document.createElement('select');sel.className='floorsel';
  sel.setAttribute('aria-label','Raumtyp von „'+name+'“');wrap.title='Raumtyp ändern (noch nicht am Roboter belegt)';
  if(!(cur in types)){const o=document.createElement('option');o.value='';o.textContent=cur!==''?'Code '+cur:'–';o.disabled=true;sel.append(o)}
  for(const [v,l] of Object.entries(types)){const o=document.createElement('option');o.value=v;o.textContent=l;sel.append(o)}
  sel.value=cur in types?cur:'';
  sel.onchange=async()=>{
    const v=Number(sel.value),label=types[sel.value];
    const ok=await ask({title:'Raumtyp von „'+name+'“ auf „'+label+'“ setzen?',body:['Name und Index des Raums werden unverändert mitgesendet.'],confirm:'Setzen'});
    if(ok)await post({action:'set_room_type',id:r.id,type:v},'Raumtyp');
    sel.value=cur in types?cur:'';
  };
  wrap.append(ic,sel);wrap.select=sel;
  return wrap;
}
let lastOrderSig='';
function buildRooms(){
  gRooms.replaceChildren();listEl.replaceChildren();roomEls.clear();
  const gf=document.createDocumentFragment(),lf=document.createDocumentFragment();
  const osig=orderSig();if(osig!==lastOrderSig){lastOrderSig=osig;orderOv.clear()}
  const ranks=orderRanks(data.rooms||[]);
  for(const r of visibleRooms()){
    const color=r.color||colorFor(r.id),b=r.bbox,name=r.name||('Raum '+r.id);
    const g=svg('g',{class:'room','data-id':r.id});
    const rect=svg('rect',{x:b[0],y:b[1],width:Math.max(1,b[2]-b[0]),height:Math.max(1,b[3]-b[1])});
    rect.style.setProperty('--c',color);
    const t=svg('text',{x:(b[0]+b[2])/2,y:(b[1]+b[3])/2});
    const title=svg('title',{});title.textContent=name+' (#'+r.id+')';
    g.append(title,rect,t);
    let dirG=null,floorSel=null,typeSel=null,typG=null;
    if(r.attrs&&r.attrs.type>0&&r.attrs.type<16){typG=svg('g',{class:'rtype'});const u=svg('use',{href:'#i-rt-'+r.attrs.type});typG.append(u);g.append(typG)}
    if(r.attrs&&r.attrs.floor==='Holz'&&(r.attrs.direction==='horizontal'||r.attrs.direction==='vertical')){
      dirG=svg('g',{class:'rdir'});
      const d='M-10 0h20M-10 0l3.5-3.5M-10 0l3.5 3.5M10 0l-3.5-3.5M10 0l-3.5 3.5';
      dirG.append(svg('path',{class:'halo',d}),svg('path',{class:'core',d}));
      const dt=svg('title',{});dt.textContent='Holzboden, Richtung '+r.attrs.direction;dirG.append(dt);
      dirG.dataset.v=r.attrs.direction==='vertical'?'1':'';
      g.append(dirG);
    }
    gf.append(g);
    const li=document.createElement('li');
    const btn=document.createElement('button');btn.type='button';btn.className='rbtn';btn.setAttribute('aria-pressed','false');btn.dataset.id=r.id;
    btn.style.setProperty('--c',color);
    btn.innerHTML='<span class="dot"></span><span class="rn"></span><span class="rid"></span>';
    const rn=btn.querySelector('.rn');
    if(ranks.has(r.id)){const o=document.createElement('span');o.className='ord';o.textContent=ranks.get(r.id)+'.';o.title='Position in der Reinigungsreihenfolge (aus dem Sortierwert der Karte abgeleitet)';rn.append(o)}
    rn.append(name);
    const sig=JSON.stringify((r.attrs||{}).cleanset);if(csSig.get(r.id)!==sig){csSig.set(r.id,sig);csPick.delete(r.id)}
    btn.querySelector('.rid').textContent='#'+r.id;
    btn.onclick=()=>toggle(r.id);
    const act=(kind,icon,label)=>{
      const b=document.createElement('button');b.type='button';b.className='btn sm quiet';b.dataset.act=kind;b.dataset.id=r.id;
      b.setAttribute('aria-label','„'+name+'“ '+label);b.title=label;b.innerHTML=ICON(icon);return b;
    };
    const ren=act('rename','edit','umbenennen');
    ren.onclick=()=>renameRoom(r.id);
    const hid=act('hide',r.hidden?'eye':'eye-off',r.hidden?'einblenden':'ausblenden');
    hid.onclick=()=>hideRoom(r.id,!r.hidden);
    if(r.hidden){btn.classList.add('is-hidden');btn.title='Raum ist ausgeblendet'}
    if(canOrder(r)){
      const gr=document.createElement('span');gr.className='rgrip';gr.textContent='⠿';gr.title='Ziehen, um die Reinigungsreihenfolge zu ändern';gr.setAttribute('role','img');gr.setAttribute('aria-label','Zum Umreihen ziehen');
      gr.onpointerdown=e=>startOrderDrag(e,li,r.id);
      const mk=(txt,lab,dir)=>{const b=document.createElement('button');b.type='button';b.className='btn sm quiet rmv';b.textContent=txt;b.setAttribute('aria-label','„'+name+'“ '+lab);b.title=lab;b.onclick=()=>moveRoom(r.id,dir);return b};
      const oc=document.createElement('div');oc.className='rord';
      oc.append(gr,mk('↑','in der Reihenfolge nach oben',-1),mk('↓','in der Reihenfolge nach unten',1));
      li.append(oc);
    }else li.classList.add('noord');
    {const hd=document.createElement('div');hd.className='rhead';hd.append(btn,hid,ren);li.append(hd)}
    const at=r.attrs||{},sets=(at.settings||[]).filter(x=>x.key!=='order'&&x.key!=='times'&&x.key!=='f');
    const chipKeys=['mode','suction','water'],chips=[],rest=sets.filter(x=>!chipKeys.includes(x.key));
    {
      const d=document.createElement('div');d.className='rattr';
      const chip=(label,value,sure)=>{
        const c=document.createElement('span');c.className='chip2'+(sure?'':' unsure');if(label===null){c.classList.add('floor');c.title='Bodenbelag'}
        if(label){const k=document.createElement('small');k.textContent=label;c.append(k)}
        c.append(String(value));
        if(!sure){c.title='Zuordnung noch nicht belegt'}
        d.append(c);
      };
      {const ts=typeSelect(r,name);d.append(ts);typeSel=ts.select}
      const fs=floorSelect(r,name);d.append(fs);floorSel=fs;
      if(Array.isArray(at.cleanset))for(const k of ['times','mode','suction','wetness','route']){d.append(csControl(r,k,name));if(k==='mode'){const br=document.createElement('span');br.className='rbr';br.setAttribute('aria-hidden','true');d.append(br)}}
      if(rest.length){
        const dl=document.createElement('dl');
        for(const x of rest){
          const w=document.createElement('div'),k=document.createElement('dt'),v=document.createElement('dd');
          k.textContent=x.label;v.textContent=x.value;
          if(x.parts)v.title='Bitfeld '+x.raw+': Wischroute '+x.parts.route+', Wasserstufe '+x.parts.water+', Effekt-Zustand '+x.parts.effect+' (Bedeutung der Zahlen nicht belegt)';
          if(!x.sure){w.className='unsure';if(!w.title)w.title='Zuordnung noch nicht belegt'}
          w.append(k,v);dl.append(w);
        }
        d.append(dl);
      }
      li.append(d);
    }
    lf.append(li);
    roomEls.set(r.id,{r,g,t,btn,ren,li,dirG,flr:floorSel,typ:typeSel,typG,txt:null,on:false});
  }
  gRooms.append(gf);listEl.append(lf);mkSig='';
  renderLists();applySort();fitLabels();applyFilter();
}
function renderLists(){
  const n=data?visibleRooms().length:0;
  $('roomCount').textContent=n?'('+n+')':'';
  put($('roomEmpty'),'hidden',n>0);
  put($('roomFilter'),'hidden',n<=12);
  if(n<=12)$('roomFilter').value='';
  if(!data){
    gRooms.replaceChildren();listEl.replaceChildren();roomEls.clear();selected.clear();
    if(zoneMode||splitMode)setTool(null);
    applySelection();applyZoneUI();
  }
}
function fitLabels(){
  for(const e of roomEls.values()){
    const r=e.r,odd=rotA===90||rotA===270,w=(odd?(r.bbox[3]-r.bbox[1]):(r.bbox[2]-r.bbox[0]))/UL,h=(odd?(r.bbox[2]-r.bbox[0]):(r.bbox[3]-r.bbox[1]))/UL,name=r.name||('Raum '+r.id);
    let txt='';
    if(h>=16){
      const fit=Math.floor((w-8)/7.4);
      if(fit>=name.length)txt=name;
      else if(fit>=8)txt=name.slice(0,fit-1)+'…';
      else if(w>=String(r.id).length*8+10)txt=String(r.id);
    }
    if(txt!==e.txt){e.txt=txt;e.t.textContent=txt}
    {const tf=upr((r.bbox[0]+r.bbox[2])/2,(r.bbox[1]+r.bbox[3])/2);if(tf)e.t.setAttribute('transform',tf);else e.t.removeAttribute('transform')}
    if(e.typG){
      const show=w>=38&&h>=(txt?68:40),u=e.typG.firstChild;
      e.typG.style.display=show?'':'none';
      if(show){
        // Symbol liegt auf dem Bildschirm ueber dem Namen: Versatz in Kartenachsen zurueckrechnen, aufrecht gegendrehen
        const ra=rotA*Math.PI/180,off=txt?25*UL:0,cx=(r.bbox[0]+r.bbox[2])/2+off*Math.sin(ra),cy=(r.bbox[1]+r.bbox[3])/2-off*Math.cos(ra),sz=27*UL;
        u.setAttribute('x',cx-sz/2);u.setAttribute('y',cy-sz/2);u.setAttribute('width',sz);u.setAttribute('height',sz);
        const tf=upr(cx,cy);if(tf)u.setAttribute('transform',tf);else u.removeAttribute('transform');
      }
    }
    if(e.dirG){
      const show=w>=34&&h>=(txt?38:24);
      e.dirG.style.display=show?'':'none';
      if(show){
        const cx=(r.bbox[0]+r.bbox[2])/2,cy=(r.bbox[1]+r.bbox[3])/2+(txt?16:0)*UL;
        e.dirG.setAttribute('transform','translate('+cx+' '+cy+') scale('+UL+')'+(e.dirG.dataset.v?' rotate(90)':''));
      }
    }
  }
}
// Beschriftungen und Symbole bleiben aufrecht: um ihren Ankerpunkt gegendrehen
const upr=(x,y)=>rotA?'rotate('+rotA+' '+x+' '+y+')':null;
function layoutMap(){
  if(!data)return;
  const vw=viewport.clientWidth,vh=viewport.clientHeight;
  if(!vw||!vh)return;
  // Anzeige um rotA Grad gegen den Uhrzeigersinn gedreht (mapstr.angle); Bild und Overlay drehen
  // gemeinsam in #rotbox, die an den Roboter gesendeten Kartenkoordinaten bleiben unveraendert.
  const odd=rotA===90||rotA===270,dw=odd?data.height:data.width,dh=odd?data.width:data.height;
  const fit=Math.max(120,Math.min(vw-2,(vh-2)*dw/dh));
  const w=fit*zoomF,sc=w/dw;
  zoomer.style.width=w+'px';zoomer.style.aspectRatio=dw+' / '+dh;
  rotbox.style.width=(data.width*sc)+'px';rotbox.style.height=(data.height*sc)+'px';
  rotbox.style.transform='translate(-50%,-50%)'+(rotA?' rotate('+(-rotA)+'deg)':'');
  U=1/sc;
  // Schrift und Symbole: nicht kleiner als bei 1x, mit dem Zoom leicht wachsend (1x 1,0 / 3x 1,18 / 8x 1,37)
  UL=U*Math.pow(zoomF,.15);
  overlay.style.setProperty('--u',U);overlay.style.setProperty('--ul',UL);
  hatch.setAttribute('patternTransform','rotate(45) scale('+U+')');
  furnChk.setAttribute('patternTransform','scale('+U+')');
  zkey='';
  fitLabels();drawRobot();mkSig='';drawMarkers();
  if(data.rooms)render2();
}
function render2(){drawMarkers();if(drawZones())renderZoneList();drawDraft()}
function drawPath(){
  const p=data.path||[];
  const sig=p.length+':'+(p.length?p[p.length-1].join(','):'');
  if(sig===pathSig)return;pathSig=sig;
  pathLine.setAttribute('points',p.map(a=>a[0].toFixed(1)+','+a[1].toFixed(1)).join(' '));
}
const OBS_NAMES={base:'Basis',scale:'Waage',power_strip:'Steckerleiste',wire:'Kabel',toy:'Spielzeug',shoes:'Schuhe',sock:'Socke',permanent_stain:'Permanenter Fleck',trash_can:'Mülleimer',fabric:'Textilien',thread:'Kabel, Schnur, ...',stain:'Flüssige Flecken',fluid_stain:'Fleck',dried_stain:'Eingetrocknete Flecken',large_particle:'Große Partikel',pet:'Haustier',pet_supplies:'Haustierartikel',cleaning_tool:'Reinigungswerkzeuge',pen:'Stifte',obstacle:'Hindernis',fixed_furniture:'Festhaltende Möbel',unknown:'Hindernis'};
const OBS_ICONS=new Set(Object.keys(OBS_NAMES).filter(k=>k!=='unknown'));
const obsKind=o=>o.type!=='unknown'&&OBS_NAMES[o.type]?OBS_NAMES[o.type]:OBS_NAMES.unknown+' (Typ '+o.code+')';
const obsTitle=o=>o.type!=='unknown'&&OBS_NAMES[o.type]?OBS_NAMES[o.type]:OBS_NAMES.unknown;
const obsName=o=>obsKind(o)+(o.possibility?' ('+o.possibility+' %)':'');
// Nahe beieinander liegende Hindernisse (Abstand < 18 Bildschirm-Pixel) zu einem Marker zusammenfassen;
// beim Hineinzoomen trennen sie sich wieder.
function clusterObstacles(list,R){
  const n=list.length,par=list.map((_,i)=>i),find=i=>{while(par[i]!==i){par[i]=par[par[i]];i=par[i]}return i};
  for(let i=0;i<n;i++)for(let k=i+1;k<n;k++){
    if(Math.hypot(list[i].px-list[k].px,list[i].py-list[k].py)<R)par[find(i)]=find(k);
  }
  const groups=new Map();
  list.forEach((o,i)=>{const r=find(i);(groups.get(r)||groups.set(r,[]).get(r)).push(o)});
  return [...groups.values()].map(g=>{
    g.sort((a,b)=>(b.possibility||0)-(a.possibility||0));
    return {top:g[0],items:g,px:g.reduce((a,o)=>a+o.px,0)/g.length,py:g.reduce((a,o)=>a+o.py,0)/g.length};
  });
}
let mkSig='';
function drawMarkers(){
  const m=data&&data.markers;
  const sig=JSON.stringify([m,UL.toFixed(3)]);
  if(sig===mkSig)return;mkSig=sig;
  const kids=[];
  if(m){
    (m.carpets||[]).forEach(c=>{
      const g=svg('g',{class:'mk-carpet'}),pts=c.pts.map(p=>p[0].toFixed(1)+','+p[1].toFixed(1)).join(' ');
      g.append(svg('polygon',{class:'halo',points:pts}),svg('polygon',{class:'core',points:pts}));
      const t=svg('title',{});t.textContent='Teppich';g.append(t);kids.push(g);
    });
    (m.furniture||[]).forEach(f=>{
      // Belegt an einer echten Karte (funiture_info [.., breite, tiefe, .., x, y, .., winkel]):
      // Die Tiefe (f.h) liegt in Richtung des Winkels (Weltkoordinaten, y nach oben), die Breite
      // quer dazu. Winkel 90 = Tiefe entlang y (Hochformat, keine Drehung), Winkel 0 = Tiefe
      // entlang x (Querformat). Gedreht wird gegen den Uhrzeigersinn um 90 - Winkel, in SVG rotate(Winkel - 90);
      // die Position wird in mapview._furniture_center fuer diese Drehung um die obere linke Ecke angepasst.
      // Drehrichtung bei Winkeln ausser 0/90/180/270 ist Annahme.
      const g=svg('g',{class:'mk-furn',transform:'translate('+f.px+' '+f.py+') rotate('+(f.a-90)+')'});
      const w=Math.max(f.w,4*U),h=Math.max(f.h,4*U),rx=Math.min(3*U,w/4,h/4);
      g.append(svg('rect',{x:-w/2,y:-h/2,width:w,height:h,rx}),svg('rect',{class:'chk',x:-w/2,y:-h/2,width:w,height:h,rx}));
      const t=svg('title',{});t.textContent='Möbel (Typ '+f.type+', '+f.rw+' x '+f.rh+' mm, '+f.a+'°)';g.append(t);kids.push(g);
    });
    if(m.charger){
      const g=hit('mk-charger','charger','Ladestation',m.charger.px,m.charger.py);
      g.append(svg('circle',{r:11}),svg('path',{d:'M1.5 -7.5-4.5 1h4l-1 6.5 6-8.5h-4z'}));
      kids.push(g);
    }
    (m.points||[]).forEach((p,i)=>{
      const g=hit('mk-pt','pt'+i,'Zielpunkt',p.px,p.py);
      g.append(svg('circle',{class:'halo',r:8}),svg('circle',{class:'ring',r:8}),svg('circle',{class:'dot',r:2.5}));
      kids.push(g);
    });
    clusterObstacles(m.obstacles||[],18*U).forEach(c=>{
      const n=c.items.length,top=c.top;
      const name=n>1?obsName(top)+' und '+(n-1)+' weitere: '+c.items.slice(1).map(obsKind).join(', '):obsName(top);
      const g=hit('mk-obs','obs'+Math.round(c.px)+'_'+Math.round(c.py),name,c.px,c.py);
      g.dataset.name=obsName(top)+(n>1?' + '+(n-1)+' weitere':'');
      g.dataset.l1=obsTitle(top)+(n>1?' + '+(n-1)+' weitere':'');
      g.dataset.l2='Typ: '+top.code+(top.possibility?' ('+top.possibility+' %)':'');
      const icon=OBS_ICONS.has(top.type)?top.type:'unknown';
      g.append(svg('circle',{r:11}));
      const u=svg('use',{href:'#i-ob-'+icon,x:-8,y:-8,width:16,height:16});g.append(u);
      if(n>1){g.append(svg('circle',{class:'bd',cx:9,cy:-9,r:6}));const t=svg('text',{class:'cnt',x:9,y:-9});t.textContent=String(n);g.append(t)}
      kids.push(g);
    });
  }
  if(mkSel&&mkLabel){
    const L=mkLabel.lines,ra=rotA*Math.PI/180,off=(18+(L.length-1)*11)*UL,lx=mkLabel.px+off*Math.sin(ra),ly=mkLabel.py-off*Math.cos(ra);
    const tx=svg('text',{class:'mk-label',x:lx,y:ly});{const tf=upr(lx,ly);if(tf)tx.setAttribute('transform',tf)}
    L.forEach((line,i)=>{const ts=svg('tspan',{x:lx,dy:i?'1.25em':(-0.6*(L.length-1))+'em'});ts.textContent=line;tx.append(ts)});
    kids.push(tx);
  }
  gMarkers.replaceChildren(...kids);
  const has={charger:!!(m&&m.charger),carpet:!!(m&&(m.carpets||[]).length),furn:!!(m&&(m.furniture||[]).length),pt:!!(m&&(m.points||[]).length),obs:!!(m&&(m.obstacles||[]).length),dir:!!document.querySelector('#gRooms .rdir')};
  let any=false;
  document.querySelectorAll('#mklegend [data-mk]').forEach(b=>{const h=!has[b.dataset.mk];b.hidden=h;if(!h)any=true});
  $('mklegend').hidden=!any;
}
// Marker mit Beschriftung bei Tippen/Fokus
let mkSel=null,mkLabel=null;
function hit(cls,key,name,px,py){
  const g=svg('g',{class:cls+' mk-hit',transform:'translate('+px+' '+py+') scale('+UL+')'+(rotA?' rotate('+rotA+')':''),tabindex:'0',role:'button','aria-label':name,'data-k':key});
  g.dataset.name=name;g.dataset.px=px;g.dataset.py=py;
  return g;
}
function mkToggle(g){
  const k=g.dataset.k;
  if(mkSel===k){mkSel=mkLabel=null}else{mkSel=k;mkLabel={lines:g.dataset.l1?[g.dataset.l1,g.dataset.l2]:[g.dataset.name],px:+g.dataset.px,py:+g.dataset.py}}
  mkSig='';drawMarkers();
}
function mkClear(){if(mkSel){mkSel=mkLabel=null;mkSig='';drawMarkers()}}
gMarkers.addEventListener('click',ev=>{const g=ev.target.closest&&ev.target.closest('.mk-hit');if(g){ev.stopPropagation();mkToggle(g)}});
gMarkers.addEventListener('keydown',ev=>{
  const g=ev.target.closest&&ev.target.closest('.mk-hit');
  if(g&&(ev.key==='Enter'||ev.key===' ')){ev.preventDefault();mkToggle(g);const k=mkSel||g.dataset.k;const n=gMarkers.querySelector('[data-k="'+k+'"]');if(n)n.focus()}
  else if(ev.key==='Escape'&&mkSel){mkClear()}
});
overlay.addEventListener('pointerdown',ev=>{if(!(ev.target.closest&&ev.target.closest('.mk-hit')))mkClear()});
let mkOff=new Set();try{mkOff=new Set(JSON.parse(localStorage.getItem('dl-mk-off')||'[]'))}catch(e){}
function mkApply(){
  document.querySelectorAll('#mklegend [data-mk]').forEach(b=>{
    const k=b.dataset.mk,on=!mkOff.has(k);
    b.setAttribute('aria-pressed',on);overlay.classList.toggle('hide-'+k,!on);
  });
}
document.querySelectorAll('#mklegend [data-mk]').forEach(b=>b.onclick=()=>{
  const k=b.dataset.mk;mkOff.has(k)?mkOff.delete(k):mkOff.add(k);
  try{localStorage.setItem('dl-mk-off',JSON.stringify([...mkOff]))}catch(e){}
  mkApply();
});
mkApply();
function drawRobot(){
  const r=data&&data.robot;
  if(!r){gRobot.style.display='none';return}
  gRobot.style.display='';
  const tf='translate('+r.px+' '+r.py+') rotate('+(-r.a)+') scale('+UL+')';
  if(gRobot.getAttribute('transform')!==tf)gRobot.setAttribute('transform',tf);
  gRobot.classList.toggle('active',robotActive());
}
// Waehrend der Reinigung die Position schneller (1,5 s) nachfuehren als die ganze Karte (5 s).
const robotActive=()=>!!robotState&&(robotState.ha_state==='cleaning'||robotState.ha_state==='returning');
poll(async()=>{
  if(!data||!robotActive())return;
  const r=await j('api/robot?t='+Date.now()+'&view='+data.view);
  if(!r.ok||r.map_id!==data.map_id)return;
  data.robot=r.robot;data.path=r.path;drawPath();drawRobot();
},()=>robotActive()?1500:5000,true);
function drawZones(){
  const key=JSON.stringify([zones,cleanZones,editRef,UL.toFixed(3)]);
  if(key===zkey)return false;zkey=key;
  const kids=[];
  const rectZone=(a,kind,i)=>{
    const p=toPx(a[0],a[1]),q=toPx(a[2],a[3]),g=svg('g',{class:'zone z-'+kind+(isEdit(kind,i)?' editing':'')});
    const x=Math.min(p[0],q[0]),y=Math.min(p[1],q[1]),w=Math.max(.5,Math.abs(q[0]-p[0])),h=Math.max(.5,Math.abs(q[1]-p[1]));
    g.append(svg('rect',{x,y,width:w,height:h}));
    const label=ZONE_NAMES[kind]+' '+(i+1);
    const odd=rotA===90||rotA===270,sw=odd?h:w,sh=odd?w:h;
    if(sw/UL>=label.length*6.6+8&&sh/UL>=18){
      // Beschriftung am oberen Rand der Zone, wie sie auf dem Bildschirm erscheint (aufrecht)
      const ra=rotA*Math.PI/180,d=sh/2-11*UL,lx=x+w/2+d*Math.sin(ra),ly=y+h/2-d*Math.cos(ra);
      const t=svg('text',{x:lx,y:ly});{const tf=upr(lx,ly);if(tf)t.setAttribute('transform',tf)}
      t.textContent=label;g.append(t);
    }
    kids.push(g);
  };
  zones.rect.forEach((a,i)=>rectZone(a,'nogo',i));
  zones.mop.forEach((a,i)=>rectZone(a,'nomop',i));
  cleanZones.forEach((a,i)=>rectZone(a,'clean',i));
  zones.line.forEach((l,i)=>{
    const p=toPx(l[0],l[1]),q=toPx(l[2],l[3]),g=svg('g',{class:'zone z-wall'+(isEdit('wall',i)?' editing':'')});
    const at={x1:p[0],y1:p[1],x2:q[0],y2:q[1]};
    g.append(svg('line',Object.assign({class:'halo'},at)),svg('line',Object.assign({class:'core'},at)));
    kids.push(g);
  });
  gZones.replaceChildren(...kids);
  drawHandles();
  return true;
}
function drawDraft(){
  const drawing=!!(zoneMode||splitMode),pts=splitMode?splitPts:[];
  const kbd=drawing&&kbdMode&&cursor&&document.activeElement===overlay;
  const tip=kbd?cursor:mouse,kids=[];
  if(drawing&&pts.length){
    const a=pts[0],b=pts.length>1?pts[1]:tip;
    kids.push(svg('circle',{class:'dr-pt',cx:a[0],cy:a[1],r:4*U}));
    if(b){
      kids.push(svg('line',{class:'dr',x1:a[0],y1:a[1],x2:b[0],y2:b[1]}));
    }
  }
  if(kbd){const L=9*U;kids.push(svg('line',{class:'cross',x1:cursor[0]-L,y1:cursor[1],x2:cursor[0]+L,y2:cursor[1]}),svg('line',{class:'cross',x1:cursor[0],y1:cursor[1]-L,x2:cursor[0],y2:cursor[1]+L}))}
  gDraft.replaceChildren(...kids);
}
let raf=0;
function draftSoon(){if(!raf)raf=requestAnimationFrame(()=>{raf=0;drawDraft()})}

// ---- Auswahl und Zustand der Bedienelemente
function toggle(id){
  if(splitMode)setTool(null);
  if(selected.has(id))selected.delete(id);else selected.add(id);
  applySelection();
}
function applySelection(){
  const n=selected.size,off=inflight;
  for(const [id,e] of roomEls){
    const on=selected.has(id);
    if(on!==e.on){e.on=on;e.g.classList.toggle('sel',on);e.btn.setAttribute('aria-pressed',on)}
  }
  put($('merge'),'disabled',off||!data||n!==2);
  put($('clean'),'disabled',off||!data||n===0);
  for(const e of roomEls.values()){put(e.ren,'disabled',off);if(e.flr)put(e.flr,'disabled',off);if(e.typ)put(e.typ,'disabled',off)}
  put($('split'),'disabled',off||!data||(n!==1&&!splitMode));
  attr($('split'),'aria-pressed',splitMode);
  let tool='';
  if(splitMode)tool='Raum teilen: Linie ziehen oder '+(splitPts.length?'zweiten':'ersten')+' Punkt der Linie anklicken ('+(splitPts.length+1)+'/2).';
  const zoneTool=!!zoneMode;
  if(data||tool)setText($('maphint'),tool||(n?plural(n,'Raum','Räume')+' ausgewählt':'Räume antippen, um sie auszuwählen'));
  put($('toolCancel'),'hidden',!tool&&!zoneTool);
  setText(hint,splitMode?'Teilen aktiv: eine Linie quer durch „'+roomName(splitRoom)+'“ ziehen.'
    :n===0?'Räume auf der Karte oder in der Liste auswählen.'
    :n===1?'Ein Raum ausgewählt: reinigen oder teilen. Zusammenführen geht nur mit genau zwei Räumen.'
    :n===2?'Zwei Räume ausgewählt: reinigen oder zusammenführen.'
    :plural(n,'Raum','Räume')+' ausgewählt: reinigen. Teilen geht nur mit einem, Zusammenführen mit genau zwei Räumen.');
}
function applyZoneUI(){
  document.querySelectorAll('button[data-zone]').forEach(b=>attr(b,'aria-pressed',b.dataset.zone===zoneMode));
  const nz=zones.rect.length+zones.mop.length+zones.line.length;
  put($('zoneClean'),'disabled',inflight||cleanZones.length===0);
  setText($('zoneClean'),'Bereich reinigen'+(cleanZones.length?' ('+cleanZones.length+')':''));
  put($('zoneSave'),'disabled',inflight||!data);
  $('zoneSave').classList.toggle('primary',zonesDirty);
  put($('zoneClear'),'disabled',inflight||(nz===0&&cleanZones.length===0));
  const zh=$('zonehint');
  if(zoneMode){
    const key=zoneMode+'|'+zoneToolHint();
    if(zh.dataset.k!==key){zh.dataset.k=key;const b=document.createElement('strong'),t=zoneToolHint();b.textContent=ZONE_NAMES[zoneMode];zh.replaceChildren(b,document.createElement('br'),document.createTextNode(t))}
  }else{delete zh.dataset.k;setText(zh,editRef?'Bearbeiten: Griffpunkte ziehen, mit dem Häkchen in der Liste beenden.'
    :zonesDirty?'Es gibt Änderungen, die noch nicht an den Roboter gesendet wurden.':'Die Zonen entsprechen dem Stand des Roboters.')}
  put($('zoneEmpty'),'hidden',nz+cleanZones.length>0);
}
function renderZoneList(){
  const items=[];
  const mk=(kind,list,i)=>{
    const li=document.createElement('li');
    const sw=document.createElement('span');sw.className='sw sw-'+kind;
    const t=document.createElement('span');t.className='zl';
    const label=ZONE_NAMES[kind]+' '+(i+1);
    const ed=isEdit(kind,i);
    t.textContent=label+(kind==='clean'?' (nur für diese Reinigung)':'');
    const e=document.createElement('button');e.type='button';e.className='btn sm quiet'+(ed?' primary':'');
    e.setAttribute('aria-label',label+(ed?' fertig, Bearbeiten beenden':' bearbeiten'));e.setAttribute('aria-pressed',ed);
    e.innerHTML=ICON(ed?'check':'edit');
    e.onclick=()=>{zd.cancel();editRef=ed?null:{k:kind,i};zoneRedraw();renderZoneList()};
    const b=document.createElement('button');b.type='button';b.className='btn sm quiet';
    b.setAttribute('aria-label',label+' entfernen');b.innerHTML=ICON('trash');
    b.onclick=()=>{
      zd.cancel();
      if(editRef&&editRef.k===kind){if(editRef.i===i)editRef=null;else if(editRef.i>i)editRef={k:kind,i:editRef.i-1}}
      list.splice(i,1);if(kind!=='clean')zonesDirty=true;zkey='';render2();renderZoneList();applyZoneUI()};
    li.append(sw,t,e,b);items.push(li);
  };
  zones.rect.forEach((_,i)=>mk('nogo',zones.rect,i));
  zones.mop.forEach((_,i)=>mk('nomop',zones.mop,i));
  zones.line.forEach((_,i)=>mk('wall',zones.line,i));
  cleanZones.forEach((_,i)=>mk('clean',cleanZones,i));
  $('zonelist').replaceChildren(...items);
}
function applyFilter(){
  const q=$('roomFilter').value.trim().toLowerCase();
  for(const e of roomEls.values()){const name=(e.r.name||'Raum '+e.r.id).toLowerCase();e.li.hidden=!!q&&!name.includes(q)&&!('#'+e.r.id).includes(q)}
}
$('roomFilter').oninput=applyFilter;
$('selAll').onclick=()=>{for(const [id,e] of roomEls)if(!e.li.hidden&&!e.r.hidden)selected.add(id);applySelection()};
$('selNone').onclick=()=>{selected.clear();if(splitMode)setTool(null);applySelection()};

/*ZD-BEGIN*/
// Zeichen-Steuerung fuer Zonen und Waende (reine Logik, ohne DOM). Koordinaten in SVG-Pixeln (px),
// Bildschirmpunkte (scr) nur fuer Schwellen und Doppelklick. env liefert die Anbindung an die Listen.
const ZD_DRAG_PX=6,ZD_DBL_MS=400,ZD_DBL_PX=14;
function zdCreate(env){
  const s={kind:null,phase:'idle',ref:null,a:null,downScr:null,last:null};
  const dist=(p,q)=>Math.hypot(p[0]-q[0],p[1]-q[1]);
  function startPending(a){s.a=a;s.ref=env.create(s.kind,a,env.defaultEnd(s.kind,a));s.phase='armed';env.edit(s.ref)}
  function dropPending(){if(s.ref!=null)env.drop(s.ref);s.ref=null}
  function commit(pt,t,scr){
    if(dist(s.a,pt)<env.minLen){pt=env.defaultEnd(s.kind,s.a)}
    env.move(s.ref,s.a,pt);env.edit(s.ref);
    s.last={t,scr,ref:s.ref};
    if(s.kind==='wall'){startPending(pt)}else{s.ref=null;s.phase='idle'}
    env.changed();
  }
  return {
    state:s,
    reset(){s.phase='idle';s.ref=null;s.last=null},
    setTool(kind){this.cancel();s.kind=kind;s.last=null},
    // Zeichnen beenden: ein unfertiges Wandsegment wird verworfen, ein Rechteck mit Standardgroesse bleibt
    cancel(){
      const wall=s.kind==='wall',pend=s.phase==='drag'||wall&&(s.phase==='armed'||s.phase==='armedDown');
      if(pend){dropPending();if(wall&&s.last)env.edit(s.last.ref)}
      s.phase='idle';s.ref=null;s.last=null;env.changed();
    },
    // Rechtsklick/Escape beim Wandzeichnen: nur das laufende, unfertige Segment verwerfen, fertige bleiben.
    // Liefert true, wenn etwas verworfen wurde (Flaechen behalten ihre Standardgroesse).
    cancelPending(){
      if(s.kind!=='wall'||!(s.phase==='drag'||s.phase==='armed'||s.phase==='armedDown'))return false;
      dropPending();
      if(s.last)env.edit(s.last.ref);
      s.phase='idle';s.ref=null;s.last=null;env.changed();
      return true;
    },
    // Geste abbrechen (z. B. zweiter Finger): bereits gesetzte Elemente bleiben
    abort(){
      if(s.phase==='down')s.phase='idle';
      else if(s.phase==='drag'){dropPending();s.phase='idle'}
      else if(s.phase==='armedDown')s.phase='armed';
      env.changed();
    },
    down(pt,scr,t){
      if(!s.kind)return;
      if(s.phase==='armed'){
        const l=s.last;
        if(s.kind==='wall'&&l&&t-l.t<ZD_DBL_MS&&dist(scr,l.scr)<ZD_DBL_PX){
          dropPending();env.edit(l.ref);s.phase='idle';s.last=null;env.changed();return;
        }
        s.phase='armedDown';s.downScr=scr;return;
      }
      s.phase='down';s.a=pt;s.downScr=scr;
    },
    move(pt,scr){
      if(s.phase==='down'&&dist(scr,s.downScr)>ZD_DRAG_PX){
        s.ref=env.create(s.kind,s.a,pt);s.phase='drag';env.edit(s.ref);env.changed();
      }else if(s.phase==='drag'||s.phase==='armed'||s.phase==='armedDown'){env.move(s.ref,s.a,pt);env.changed()}
    },
    up(pt,scr,t){
      if(s.phase==='down'){startPending(s.a);env.changed()}
      else if(s.phase==='drag'||s.phase==='armedDown')commit(pt,t,scr);
    }
  };
}
// Griffe eines Elements [x1,y1,x2,y2] in Kartenkoordinaten; Rechteck: vier Ecken, Wand: zwei Enden
function zdHandles(arr,isRect){
  const h=[{id:'p1',x:arr[0],y:arr[1]},{id:'p2',x:arr[2],y:arr[3]}];
  if(isRect)h.push({id:'c3',x:arr[0],y:arr[3]},{id:'c4',x:arr[2],y:arr[1]});
  return h;
}
function zdMoveHandle(arr,id,x,y){
  const r=arr.slice(0,4);
  if(id==='p1'){r[0]=x;r[1]=y}else if(id==='p2'){r[2]=x;r[3]=y}
  else if(id==='c3'){r[0]=x;r[3]=y}else if(id==='c4'){r[2]=x;r[1]=y}
  return r;
}
// Standardende bei einfachem Klick: size Pixel nach rechts (Wand) bzw. rechts unten (Flaeche), am Rand gespiegelt
function zdDefaultEnd(kind,a,size,w,h){
  const dx=a[0]+size<=w?size:-size;
  if(kind==='wall')return [a[0]+dx,a[1]];
  const dy=a[1]+size<=h?size:-size;
  return [a[0]+dx,a[1]+dy];
}
/*ZD-END*/

// ---- Zonen zeichnen und bearbeiten (Anbindung der Zeichen-Steuerung an die Listen)
const ZLIST={nogo:()=>zones.rect,nomop:()=>zones.mop,wall:()=>zones.line,clean:()=>cleanZones};
const isEdit=(k,i)=>!!editRef&&editRef.k===k&&editRef.i===i;
const zdEnv={
  minLen:3,
  create(k,a,b){const l=ZLIST[k]();l.push(toMap(a[0],a[1]).concat(toMap(b[0],b[1])));if(k!=='clean')zonesDirty=true;return {k,i:l.length-1}},
  move(r,a,b){ZLIST[r.k]()[r.i]=toMap(a[0],a[1]).concat(toMap(b[0],b[1]));if(r.k!=='clean')zonesDirty=true},
  drop(r){ZLIST[r.k]().splice(r.i,1);if(isEdit(r.k,r.i))editRef=null;if(r.k!=='clean')zonesDirty=true},
  edit(r){editRef=r},
  defaultEnd(k,a){return zdDefaultEnd(k,a,1000/data.grid,data.width,data.height)},
  changed(){zoneRedraw()}
};
const zd=zdCreate(zdEnv);
let zraf=0,lsig='';
function zoneRedraw(){
  if(zraf)return;
  zraf=requestAnimationFrame(()=>{
    zraf=0;zkey='';drawZones();drawDraft();
    const sg=JSON.stringify([zones.rect.length,zones.mop.length,zones.line.length,cleanZones.length,editRef]);
    if(sg!==lsig){lsig=sg;renderZoneList()}
    applyZoneUI();
  });
}
function zoneToolHint(){
  const w=zoneMode==='wall',ph=zd.state.phase;
  if(ph==='armed')return w?'Klicken setzt das Ende der Wand und beginnt die nächste, Doppelklick beendet, Rechtsklick oder Escape verwirft das offene Segment.':'Klicken setzt die gegenüberliegende Ecke.';
  return w?'Ziehen oder zweimal klicken, um eine Wand zu zeichnen. Weiterklicken setzt einen Linienzug fort.':'Ziehen oder zweimal klicken, um die Fläche aufzuspannen.';
}
// Zeichnen ist beendet: Bearbeiten (Griffpunkte) endet, unfertiges Wandsegment wird verworfen
function finishEdit(){zd.cancel();editRef=null;zkey='';render2();renderZoneList();applyZoneUI()}
let hd=null;
function drawHandles(){
  if(!editRef||!data){gEdit.replaceChildren();return}
  const arr=ZLIST[editRef.k]()[editRef.i];
  if(!arr){editRef=null;gEdit.replaceChildren();return}
  gEdit.classList.toggle('nohit',zd.state.phase!=='idle');
  const kids=[];
  for(const h of zdHandles(arr,editRef.k!=='wall')){
    const q=toPx(h.x,h.y);
    const hit=svg('circle',{class:'hit'+(hd&&hd.id===h.id?' on':''),cx:q[0],cy:q[1],r:16*U}),vis=svg('circle',{class:'hd',cx:q[0],cy:q[1],r:6*U});
    hit.addEventListener('pointerdown',ev=>startHandle(ev,h.id));
    kids.push(hit,vis);
  }
  gEdit.replaceChildren(...kids);
}
function startHandle(ev,id){
  if(ev.button!==0||hd||zd.state.phase!=='idle')return;
  ev.preventDefault();ev.stopPropagation();
  hd={id,pid:ev.pointerId};
  window.addEventListener('pointermove',moveHandle);
  window.addEventListener('pointerup',endHandle);window.addEventListener('pointercancel',endHandle);
  zkey='';drawZones();
}
function moveHandle(ev){
  if(!hd||ev.pointerId!==hd.pid||!editRef)return;
  ev.preventDefault();
  const l=ZLIST[editRef.k](),m=toMap(...svgPt(ev));
  l[editRef.i]=zdMoveHandle(l[editRef.i],hd.id,m[0],m[1]);
  if(editRef.k!=='clean')zonesDirty=true;
  zoneRedraw();
}
function endHandle(ev){
  if(!hd||ev.pointerId!==hd.pid)return;
  hd=null;
  window.removeEventListener('pointermove',moveHandle);
  window.removeEventListener('pointerup',endHandle);window.removeEventListener('pointercancel',endHandle);
  zkey='';drawZones();applyZoneUI();
}

// ---- Zeichenwerkzeuge (Teilen, Zonen)
function setTool(kind,viaKeyboard,id){
  splitPts=[];
  splitMode=kind==='split';splitRoom=splitMode?id:null;zoneMode=kind&&kind!=='split'?kind:null;
  zd.setTool(zoneMode);
  const drawing=!!kind;
  overlay.classList.toggle('drawing',drawing);
  overlay.tabIndex=drawing?0:-1;
  overlay.setAttribute('role',drawing?'application':'img');
  overlay.setAttribute('aria-label',drawing?'Zeichenfläche. Pfeiltasten bewegen den Punkt, Umschalt plus Pfeiltasten springen weiter, Eingabetaste setzt ihn, Escape oder Rechtsklick verwirft das offene Segment.':'Räume und Zonen auf der Karte');
  if(drawing&&data){
    if(!cursor)cursor=[data.width/2,data.height/2];
    if(viaKeyboard){kbdMode=true;overlay.focus({preventScroll:true})}else kbdMode=false;
  }
  applySelection();applyZoneUI();drawDraft();
}
$('toolCancel').onclick=()=>setTool(null);
// Escape: erst ein unfertiges Segment verwerfen (fertige bleiben), erst ohne offenes Segment das Werkzeug beenden
document.addEventListener('keydown',e=>{
  if(e.key!=='Escape'||!(zoneMode||splitMode)||$('dlg').open)return;
  if(zoneMode&&zd.cancelPending()){e.preventDefault();return}
  setTool(null);
});
// Rechtsklick beim Zeichnen: wie Escape, ohne Kontextmenue
overlay.addEventListener('contextmenu',ev=>{
  if(!zoneMode)return;
  ev.preventDefault();
  zd.cancelPending();
});
function placePoint(px,py){
  if(splitMode&&splitRoom!=null){
    splitPts.push([px,py]);
    if(splitPts.length===2){confirmSplit();return}
  }
  applySelection();applyZoneUI();drawDraft();
}
async function confirmSplit(){
  const id=splitRoom,A=toMap(splitPts[0][0],splitPts[0][1]),B=toMap(splitPts[1][0],splitPts[1][1]);
  drawDraft();
  if(Math.hypot(B[0]-A[0],B[1]-A[1])<2*data.grid){splitPts=[];toast('Punkte zu dicht beieinander.','Bitte erneut setzen.','warn');applySelection();drawDraft();return}
  const ok=await ask({title:'Raum teilen?',body:['„'+roomName(id)+'“ (#'+id+') wird entlang der gezeichneten Linie in zwei Räume geteilt.','Die Karte wird auf dem Roboter geändert und lässt sich nicht einfach zurücknehmen.'],confirm:'Raum teilen',danger:true});
  splitPts=[];
  if(ok){splitMode=false;setTool(null);post({action:'split',id,line:[A[0],A[1],B[0],B[1]]},'Teilen')}
  else{toast('Teilen abgebrochen.','Die Linie wurde verworfen.','info');applySelection();drawDraft()}
}
let sd=null,sdSkip=false;
overlay.addEventListener('click',ev=>{
  if(!data||zoneMode)return;
  if(sdSkip){sdSkip=false;return}
  if(!splitMode){
    if(ev.target.closest&&ev.target.closest('.mk-hit'))return;
    const g=ev.target.closest&&ev.target.closest('g.room');
    if(g)toggle(Number(g.dataset.id));
    return;
  }
  const p=svgPt(ev);placePoint(p[0],p[1]);
});
const scr=ev=>[ev.clientX,ev.clientY];
overlay.addEventListener('pointerdown',ev=>{
  kbdMode=false;sdSkip=false;
  if(data&&splitMode&&splitRoom!=null&&ev.isPrimary&&ev.button===0&&!(ev.pointerType==='touch'&&tp.size>0)){
    sd={a:svgPt(ev),s:scr(ev),drag:false};
    try{overlay.setPointerCapture(ev.pointerId)}catch(e){}
  }
  if(!data||!zoneMode||hd)return;
  if(ev.pointerType==='touch'&&tp.size>0){zd.abort();return}
  if(ev.button!==0||!ev.isPrimary)return;
  try{overlay.setPointerCapture(ev.pointerId)}catch(e){}
  zd.down(svgPt(ev),scr(ev),ev.timeStamp);
});
overlay.addEventListener('pointermove',ev=>{
  if(!data||!(zoneMode||splitMode))return;
  if(sd&&ev.isPrimary){
    if(!sd.drag&&Math.hypot(ev.clientX-sd.s[0],ev.clientY-sd.s[1])>6){sd.drag=true;splitPts=[sd.a]}
    if(sd.drag){mouse=svgPt(ev);cursor=mouse.slice();kbdMode=false;if(ev.pointerType==='touch')ev.preventDefault();applySelection();draftSoon();return}
  }
  if(zoneMode&&!hd&&(ev.pointerType!=='touch'||zd.state.phase!=='idle')){zd.move(svgPt(ev),scr(ev));if(ev.pointerType==='touch')ev.preventDefault()}
  if(ev.pointerType==='touch')return;
  kbdMode=false;mouse=svgPt(ev);cursor=mouse.slice();draftSoon();
});
overlay.addEventListener('pointerup',ev=>{
  if(sd&&ev.isPrimary){
    const d=sd;sd=null;
    if(d.drag){sdSkip=true;splitPts=[d.a,svgPt(ev)];mouse=null;confirmSplit();return}
  }
  if(!data||!zoneMode||hd||!ev.isPrimary)return;
  zd.up(svgPt(ev),scr(ev),ev.timeStamp);
});
overlay.addEventListener('pointercancel',()=>{sd=null;zd.abort()});
overlay.addEventListener('pointerleave',()=>{mouse=null;draftSoon()});
overlay.addEventListener('keydown',ev=>{
  if(!data||!(zoneMode||splitMode)||!cursor)return;
  if(ev.key.startsWith('Arrow')||ev.key==='Enter'||ev.key===' ')kbdMode=true;
  const step=data.width/(ev.shiftKey?20:100);
  if(ev.key==='ArrowLeft')cursor[0]-=step;else if(ev.key==='ArrowRight')cursor[0]+=step;
  else if(ev.key==='ArrowUp')cursor[1]-=step;else if(ev.key==='ArrowDown')cursor[1]+=step;
  else if(ev.key==='Enter'||ev.key===' '){
    ev.preventDefault();
    if(zoneMode){const t=performance.now();zd.down(cursor.slice(),cursor.slice(),t);zd.up(cursor.slice(),cursor.slice(),t)}
    else placePoint(cursor[0],cursor[1]);
    return;
  }
  else return;
  ev.preventDefault();
  cursor[0]=Math.max(0,Math.min(data.width,cursor[0]));cursor[1]=Math.max(0,Math.min(data.height,cursor[1]));
  if(zoneMode&&zd.state.phase==='armed')zd.move(cursor.slice(),cursor.slice());
  drawDraft();
});
overlay.addEventListener('focus',drawDraft);overlay.addEventListener('blur',drawDraft);

// ---- Zoom: stufenlos 1x..8x, Fokuspunkt bleibt unter Finger bzw. Zeiger
function zoomUi(){
  $('zoomReset').textContent=(Math.round(zoomF*10)/10)+'×';
  $('zoomOut').disabled=zoomF<=1.001;$('zoomIn').disabled=zoomF>=ZMAX-.001;
}
// Kartenanteil (mx,my) unter dem Bildschirmpunkt (cx,cy) halten, nachdem sich der Faktor aendert
function zoomAnchor(f,mx,my,cx,cy){
  f=Math.max(1,Math.min(ZMAX,f));
  if(Math.abs(f-zoomF)>1e-4){zoomF=f;layoutMap();zoomUi()}
  const r=zoomer.getBoundingClientRect();
  viewport.scrollLeft+=r.left+mx*r.width-cx;viewport.scrollTop+=r.top+my*r.height-cy;
}
function fracAt(cx,cy){const r=zoomer.getBoundingClientRect();return [(cx-r.left)/r.width,(cy-r.top)/r.height]}
function zoomAbout(f,cx,cy){const m=fracAt(cx,cy);zoomAnchor(f,m[0],m[1],cx,cy)}
function zoomCentre(f){const r=viewport.getBoundingClientRect();zoomAbout(f,r.left+r.width/2,r.top+r.height/2)}
$('zoomIn').onclick=()=>zoomCentre(ZOOMS.find(z=>z>zoomF*1.01)||ZMAX);
$('zoomOut').onclick=()=>zoomCentre([...ZOOMS].reverse().find(z=>z<zoomF/1.01)||1);
$('zoomReset').onclick=()=>zoomCentre(1);
$('zoomOut').disabled=true;
// Strg/Cmd + Mausrad und Trackpad-Pinch (kommt als Strg+Rad); normales Rad scrollt weiter
viewport.addEventListener('wheel',ev=>{
  if(!data||!(ev.ctrlKey||ev.metaKey))return;
  ev.preventDefault();
  const dy=Math.max(-50,Math.min(50,ev.deltaMode===1?ev.deltaY*16:ev.deltaY));
  zoomAbout(zoomF*Math.exp(-dy*.008),ev.clientX,ev.clientY);
},{passive:false});
// Touch: ein Finger scrollt die Seite (Tippen bleibt Tippen), zwei Finger zoomen und verschieben,
// Doppeltippen setzt auf 1x zurueck (nicht beim Zeichnen: dort sind es zwei Punkte)
let vel=0,flingRaf=0,lastTap=null,lastMove=0;
const reduced=matchMedia('(prefers-reduced-motion: reduce)');
function pageScroll(dy,t){
  cancelAnimationFrame(flingRaf);
  document.scrollingElement.scrollTop-=dy;
  const dt=Math.max(1,t-lastMove);vel=lastMove&&dt<80?.6*vel+.4*(dy/dt):0;lastMove=t;
}
function pageFling(){
  lastMove=0;if(reduced.matches||Math.abs(vel)<.15){vel=0;return}
  let last=performance.now();
  const step=now=>{const dt=Math.min(40,now-last);last=now;document.scrollingElement.scrollTop-=vel*dt;vel*=Math.pow(.95,dt/16);
    if(Math.abs(vel)>.03)flingRaf=requestAnimationFrame(step);else vel=0};
  flingRaf=requestAnimationFrame(step);
}
function doubleTap(x,y){
  const n=performance.now();
  if(lastTap&&n-lastTap.t<320&&Math.hypot(x-lastTap.x,y-lastTap.y)<30){
    lastTap=null;
    if(!(zoneMode||splitMode)&&zoomF>1.001){noClick=true;zoomCentre(1)}
    return;
  }
  lastTap={t:n,x,y};
}
const tp=new Map();let tg=null,noClick=false;
const tmid=()=>{const a=[...tp.values()];return a.length<2?null:{x:(a[0].x+a[1].x)/2,y:(a[0].y+a[1].y)/2,d:Math.hypot(a[0].x-a[1].x,a[0].y-a[1].y)||1}};
function tgStart(){
  const m=tmid();
  if(m){const f=fracAt(m.x,m.y);tg={k:2,d:m.d,f0:zoomF,mx:f[0],my:f[1]};noClick=true}
  else if(tp.size===1){const q=[...tp.values()][0];tg={k:1,x:q.x,y:q.y,sx:q.x,sy:q.y,t0:performance.now(),moved:false}}
  else tg=null;
}
viewport.addEventListener('pointerdown',ev=>{
  if(ev.pointerType!=='touch'||!data)return;
  if(!tp.size){noClick=false;cancelAnimationFrame(flingRaf);vel=0}
  tp.set(ev.pointerId,{x:ev.clientX,y:ev.clientY});tgStart();
  if(tp.size>1){zd.abort();if(sd){sd=null;if(splitPts.length<2)splitPts=[];draftSoon()}}
});
viewport.addEventListener('pointermove',ev=>{
  const q=tp.get(ev.pointerId);if(!q||!tg)return;
  q.x=ev.clientX;q.y=ev.clientY;
  if(tg.k===2){const m=tmid();if(m)zoomAnchor(tg.f0*m.d/tg.d,tg.mx,tg.my,m.x,m.y)}
  else{
    if(zoneMode||splitMode||hd)return;
    const dx=q.x-tg.x,dy=q.y-tg.y;
    if(!tg.moved&&Math.hypot(dx,dy)<8)return;
    tg.moved=noClick=true;pageScroll(dy,ev.timeStamp);tg.x=q.x;tg.y=q.y;
  }
});
const tpEnd=ev=>{
  if(!tp.has(ev.pointerId))return;
  const one=tp.size===1&&tg&&tg.k===1&&!tg.moved&&ev.type==='pointerup'&&performance.now()-tg.t0<350;
  const fling=tp.size===1&&tg&&tg.k===1&&tg.moved&&ev.type==='pointerup';
  tp.delete(ev.pointerId);tgStart();if(tg&&tg.k===1)tg.moved=true;
  if(!tp.size)setTimeout(()=>{noClick=false},350);
  if(fling)pageFling();
  if(one)doubleTap(ev.clientX,ev.clientY);
};
viewport.addEventListener('pointerup',tpEnd);viewport.addEventListener('pointercancel',tpEnd);
window.addEventListener('blur',()=>{tp.clear();tg=null});
viewport.addEventListener('click',ev=>{if(noClick){ev.stopPropagation();ev.preventDefault();noClick=false}},true);
let rz=0;new ResizeObserver(()=>{cancelAnimationFrame(rz);rz=requestAnimationFrame(layoutMap)}).observe(viewport);

// ---- Befehle
function stateSig(){return mapVer+'|'+roomsSig+'|'+JSON.stringify((data&&data.zones)||{})}
// Drehknoepfe sind gesperrt, solange ein Befehl laeuft oder die Karte noch auf die Antwort des Roboters wartet.
function syncRotLock(){const off=inflight||!!pending;for(const b of document.querySelectorAll('[data-rot]'))b.disabled=off}
function startPending(){pending={sig:stateSig(),until:Date.now()+25000};$('sync').hidden=false;syncRotLock();poller.now()}
function checkPending(){
  if(!pending)return;
  if(stateSig()!==pending.sig){
    pending=null;$('sync').hidden=true;holdZones=0;syncRotLock();
    if(!zonesDirty){syncZones();render()}
    toast('Karte aktualisiert.');
  }else if(Date.now()>pending.until){
    pending=null;$('sync').hidden=true;holdZones=0;syncRotLock();
    toast('Noch keine neue Karte vom Roboter.','„Karte anfordern“ fragt sie erneut ab.','warn');
  }
}
const LIVE_BLOCKED=['clean','merge','split','rename','hide_room','set_room_type','set_floor','zones','rotate_map','rename_map'];
async function post(body,label){
  if(data&&data.view==='live'&&LIVE_BLOCKED.includes(body.action)){
    toast(label+': nicht in der Live Karte.','Die Live Karte ist nur eine Ansicht. Wähle zum Bearbeiten die gespeicherte Karte.','warn');return false;
  }
  inflight=true;applySelection();applyZoneUI();syncRotLock();
  try{
    const r=await j('api/rooms/action',POST(body));
    if(!r.ok)throw new Error(r.error||'unbekannt');
    if(body.action==='merge'||body.action==='split'){selected.clear();splitMode=false;splitPts=[]}
    if(['merge','split','rename','hide_room','select_map','save_map','rename_map','rotate_map','set_floor','set_room_type','zones','request_map'].includes(body.action)){toast(label+': an den Roboter gesendet.','Die Karte aktualisiert sich, sobald er antwortet.');startPending()}
    else toast(label+': an den Roboter gesendet.');
    return true;
  }catch(e){
    pending=null;$('sync').hidden=true;
    toast(label+' fehlgeschlagen.',e.message,'err');return false;
  }finally{inflight=false;syncRotLock();render()}
}
function requestMap(){
  const frame=JSON.stringify({req_type:1,frame_type:'I',force_type:1,time:Date.now()});
  return post({action:'request_map',frame},'Karte anfordern');
}
$('clean').onclick=async()=>{
  if(selected.size===0)return;
  const ids=[...selected];
  const cc=ccOn();
  const body=[ids.map(roomName).join(', '),cc?'Es gelten die Raumwerte der Individuellen Reinigung.':'Es gelten die Reinigungsparameter der Übersicht: Saugstärke '+lbl('suction',robotState.suction)+', Wischfeuchtigkeit '+lbl('water',robotState.water)+'.'];
  const ok=await ask({title:plural(ids.length,'Raum','Räume')+' reinigen?',body,confirm:'Reinigung starten'});
  if(!ok)return;
  const times={},params={};
  if(cc)for(const id of ids){
    const r=roomEls.get(id);if(!r)continue;
    const t=csVal(r.r,'times');if(t)times[id]=t;
    params[id]={suction:csVal(r.r,'suction'),wetness:csVal(r.r,'wetness')};
  }
  post({action:'clean',ids,times,params},'Raumreinigung');
};
$('ccSw').onchange=async()=>{
  const sw=$('ccSw'),want=sw.checked;
  sw.disabled=true;
  try{const r=await j('api/command',POST({set:'CUSTOMIZED_CLEANING',value:want}));if(r.ok===false)throw new Error(r.error||'Befehl abgelehnt');robotState.customized_cleaning=want;toast('Individuelle Reinigung '+(want?'ein':'aus')+'.','An den Roboter gesendet.')}
  catch(e){sw.checked=!want;toast('Individuelle Reinigung fehlgeschlagen.',e.message,'err')}
  finally{sw.disabled=false;syncParams()}
};
// Reinigungsreihenfolge: neue Reihenfolge als {"cleanareaorder":[{"<id>":1},...]} (am HA-Trace belegt, alle Raeume der Liste).
// Raeume ohne Position in cleanareaorder lassen sich nicht ziehen.
function fullOrder(){
  return ((data&&data.rooms)||[]).filter(canOrder).sort((a,b)=>orderKey(a)-orderKey(b)||a.id-b.id).map(r=>r.id);
}
async function applyOrder(ids,label){
  const ok=await post({action:'set_order',ids},label||'Reinigungsreihenfolge');
  if(ok){ids.forEach((id,i)=>orderOv.set(id,i+1));applySort();buildRooms()}
  else applySort();
  return ok;
}
function moveRoom(id,dir){
  const ids=fullOrder(),vis=ids.filter(x=>roomEls.has(x)),i=vis.indexOf(id),j=i+dir;
  if(i<0||j<0||j>=vis.length)return;
  const rest=ids.filter(x=>x!==id),at=rest.indexOf(vis[j]);
  rest.splice(dir>0?at+1:at,0,id);
  applyOrder(rest);
}
function startOrderDrag(ev,li,id){
  if(!listEl.classList.contains('can-order')||(ev.button!=null&&ev.button>0))return;
  ev.preventDefault();
  const rect=li.getBoundingClientRect(),grab=ev.clientY-rect.top;
  const gh=li.cloneNode(true);gh.className='rghost';gh.style.cssText='left:'+rect.left+'px;top:'+rect.top+'px;width:'+rect.width+'px';
  document.body.append(gh);li.classList.add('dragging');
  const prev=document.body.style.userSelect;document.body.style.userSelect='none';
  const movable=()=>[...listEl.children].filter(o=>o!==li&&o.querySelector('.rgrip')&&!o.hidden&&o.offsetParent!==null);
  const move=e=>{
    gh.style.top=(e.clientY-grab)+'px';
    let ref=null;
    for(const o of movable()){const b=o.getBoundingClientRect();if(e.clientY<b.top+b.height/2){ref=o;break}}
    if(ref!==li.nextElementSibling&&!(ref===null&&li===listEl.lastElementChild))listEl.insertBefore(li,ref);
  };
  const end=async()=>{
    window.removeEventListener('pointermove',move);window.removeEventListener('pointerup',end);window.removeEventListener('pointercancel',end);
    gh.remove();document.body.style.userSelect=prev;li.classList.remove('dragging');
    const dom=[...listEl.children].filter(o=>o.querySelector('.rgrip')).map(o=>Number(o.querySelector('.rbtn').dataset.id));
    const vis=dom.filter(x=>roomEls.has(x)),idx=vis.indexOf(id);
    const before=fullOrder();
    const rest=before.filter(x=>x!==id),next=vis[idx+1],prv=vis[idx-1];
    const at=next!=null?rest.indexOf(next):(prv!=null?rest.indexOf(prv)+1:rest.length);
    rest.splice(at,0,id);
    if(rest.join()===before.join()){applySort();return}
    await applyOrder(rest);
  };
  window.addEventListener('pointermove',move);window.addEventListener('pointerup',end);window.addEventListener('pointercancel',end);
}
async function renameRoom(id){
  const name=await ask({title:'Raum umbenennen',input:{label:'Neuer Raumname',value:roomName(id)},confirm:'Umbenennen'});
  if(name)post({action:'rename',id,name},'Umbenennen');
}
async function hideRoom(id,hidden){
  const ok=await ask({title:'„'+roomName(id)+'“ '+(hidden?'ausblenden?':'einblenden?'),body:[hidden?'Der Raum wird in der Karte des Roboters ausgeblendet (Plugin-Befehl „delsr“). Die bisherige Liste ausgeblendeter Räume wird dabei ersetzt.':'Der Raum wird aus der Liste ausgeblendeter Räume entfernt.'],confirm:hidden?'Ausblenden':'Einblenden'});
  if(ok)post({action:'hide_room',id,hidden},hidden?'Ausblenden':'Einblenden');
}
function startSplit(id,viaKeyboard){
  if(splitMode&&splitRoom===id){setTool(null);return}
  selected.clear();selected.add(id);
  setTool('split',viaKeyboard,id);
}
$('split').onclick=ev=>{if(splitMode||selected.size===1)startSplit(splitMode?splitRoom:[...selected][0],ev.detail===0)};
$('merge').onclick=async()=>{
  if(selected.size!==2)return;
  const ids=[...selected];
  const body=['„'+roomName(ids[0])+'“ (#'+ids[0]+') und „'+roomName(ids[1])+'“ (#'+ids[1]+') werden zu einem Raum.','Die Karte wird auf dem Roboter geändert und lässt sich nicht einfach zurücknehmen.'];
  if(adjacent(ids[0],ids[1])===false)body.unshift('Warnung: Die Räume sind laut Karte nicht benachbart (nei_id). Der Roboter lehnt das vermutlich ab (Code 1). Dass Nachbarschaft nötig ist, ist eine Vermutung.');
  const ok=await ask({title:'Räume zusammenführen?',body,confirm:'Zusammenführen',danger:true});
  if(ok)post({action:'merge',ids},'Zusammenführen');
};
document.querySelectorAll('button[data-zone]').forEach(b=>b.onclick=ev=>setTool(zoneMode===b.dataset.zone?null:b.dataset.zone,ev.detail===0));
$('zoneSave').onclick=async()=>{
  finishEdit();
  const ok=await ask({title:'Zonen an den Roboter senden?',body:[[plural(zones.rect.length,'Sperrzone','Sperrzonen'),plural(zones.mop.length,'Wisch-Verbot','Wisch-Verbote'),plural(zones.line.length,'virtuelle Wand','virtuelle Wände')].join(', ')+'.','Die Zonen auf dem Roboter werden durch diese Liste ersetzt.'],confirm:'Zonen senden'});
  if(!ok)return;
  if(await post({action:'zones',walls:zones.line,zones:zones.rect,no_mops:zones.mop,extras:zoneExtra},'Zonen speichern')){zonesDirty=false;holdZones=Date.now()+25000;render()}
};
$('zoneClean').onclick=async()=>{
  if(cleanZones.length===0)return;
  const ok=await ask({title:plural(cleanZones.length,'Reinigungszone','Reinigungszonen')+' reinigen?',body:['Es gelten die aktuellen Einstellungen des Roboters: '+settings()+'.'],confirm:'Reinigung starten'});
  if(ok)post({action:'zone_clean',areas:cleanZones},'Zonenreinigung');
};
$('zoneClear').onclick=async()=>{
  finishEdit();
  const ok=await ask({title:'Alle Zonen löschen?',body:['Sperrzonen, Wisch-Verbote und virtuelle Wände werden entfernt. Dazu wird sofort eine leere Zonenliste an den Roboter gesendet.'],confirm:'Alle Zonen löschen',danger:true});
  if(!ok)return;
  if(await post({action:'zones',walls:[],zones:[],no_mops:[],extras:zoneExtra},'Zonen löschen')){
    zones={line:[],rect:[],mop:[]};cleanZones=[];zonesDirty=false;holdZones=Date.now()+25000;zkey='';setTool(null);render();renderZoneList();
  }
};
$('request').onclick=requestMap;
$('backup').onclick=()=>post({action:'backup_map'},'Karte sichern');
let mapItems=[],mapShown=null;
function markRot(){
  const it=mapItems.find(x=>x.id===selMap());
  for(const b of document.querySelectorAll('[data-rot]'))b.setAttribute('aria-pressed',it&&it.angle===Number(b.dataset.rot)?'true':'false');
}
// Kartentitel: "#<ID>: <Name> (<Breite> x <Hoehe>)"; Abmessungen nur, wo bekannt (geladene Karte).
function mapTitle(id,name,w,h){return '#'+id+': '+(name||'ohne Namen')+(w&&h?' ('+w+' x '+h+')':'')}
function fillMaps(m){
  const sel=$('mapSel'),prev=sel.value;sel.replaceChildren();
  mapItems=(m&&m.items)||[];
  for(const id of (m&&m.ids)||[]){
    const it=mapItems.find(x=>x.id===id)||{};
    const o=document.createElement('option');o.value=id;
    const cur=data&&data.map_id===id;
    o.textContent=mapTitle(id,it.name,cur?data.width:0,cur?data.height:0)+(id===m.current?' - aktiv':'');
    sel.append(o);
  }
  const lv=data&&data.live;
  if(lv&&lv.available){
    const o=document.createElement('option');o.value='live';
    o.textContent='Live Karte'+(lv.curid!=null?' (#'+lv.curid+')':'')+(lv.complete===0?' - Kartierung läuft/unvollständig':'');
    sel.append(o);
  }
  if(!sel.options.length){const o=document.createElement('option');o.value='';o.textContent='keine Kartenliste';sel.append(o)}
  else if(data&&data.view==='live')sel.value='live';
  else{const want=(!sel.disabled&&m&&m.current)||prev;if(want&&want!=='live'&&[...sel.options].some(o=>o.value==want))sel.value=want}
  mapShown=selMapNow();markRot();
}
const selMapNow=()=>Number($('mapSel').value)||null;
const selMap=()=>Number($('mapSel').value)||null;
$('mapSave').onclick=async()=>{
  if(await ask({title:'Aktuelle Karte speichern?',body:['Der Roboter legt die aktuelle Karte als gespeicherte Karte an (je nach Firmware höchstens 1 bis 4).'],confirm:'Speichern'}))post({action:'save_map'},'Karte speichern');
};
$('mapRename').onclick=async()=>{
  const id=selMap();if(!id)return;
  const name=await ask({title:'Karte '+id+' umbenennen',input:{label:'Neuer Kartenname',value:''},confirm:'Umbenennen'});
  if(name)post({action:'rename_map',map_id:id,name},'Karte umbenennen');
};
// Drehung: ein Knopf je Winkel (Gegenuhrzeigersinn). Bis zur Antwort des Roboters gesperrt.
const rotBtns=[...document.querySelectorAll('[data-rot]')];
// Auswahl einer anderen gespeicherten Karte wechselt sofort (sm); bei Fehler zurueck zur bisherigen.
$('mapSel').onchange=async()=>{
  markRot();
  const id=selMap(),sel=$('mapSel');
  if(sel.value==='live'){setViewPref('live');mapVer='';load(true);return}
  if(data&&data.view==='live'){
    // zurueck zur gespeicherten Karte: nur die Ansicht wechseln; ein Roboterbefehl ist nur noetig, wenn sie nicht aktiv ist
    setViewPref('saved');
    if(!id||id===(data.maps&&data.maps.current)){mapVer='';load(true);return}
    mapVer='';await load(true);
  }
  if(!id||id===mapShown)return;
  const before=mapShown;sel.disabled=true;
  const ok=await post({action:'select_map',map_id:id},'Karte wechseln');
  sel.disabled=false;
  if(ok)mapShown=id;else{mapShown=before;sel.value=before||'';markRot()}
};
for(const b of rotBtns){
  const angle=Number(b.dataset.rot);
  b.innerHTML=ICON('rot').replace('class="ic"','class="ic" style="transform:rotate('+(-angle)+'deg)"')+'<span>'+angle+'°</span>';
  b.title='Karte auf '+angle+'° drehen (gegen den Uhrzeigersinn)';
  b.setAttribute('aria-label',b.title);
  b.onclick=async()=>{
    const id=selMap();if(!id)return;
    if(!await ask({title:'Karte '+id+' auf '+angle+'° drehen?',body:['Dreht die Karte auf '+angle+'° (gegen den Uhrzeigersinn).'],confirm:'Drehen'}))return;
    await post({action:'rotate_map',map_id:id,angle},'Karte drehen');
  };
}
$('fastmap').onclick=async()=>{
  const ok=await ask({title:'Schnellkartierung starten?',body:['Der Roboter startet eine Schnellkartierung und fährt dafür los.'],confirm:'Schnellkartierung starten'});
  if(ok)post({action:'fast_map'},'Schnellkartierung');
};
$('reload').onclick=async()=>{
  if(zonesDirty){
    const ok=await ask({title:'Ungesendete Zonen verwerfen?',body:['Beim Aktualisieren werden die Zonen vom Roboter neu geladen. Deine Änderungen gehen verloren.'],confirm:'Verwerfen und aktualisieren',danger:true});
    if(!ok)return;
  }
  setTool(null);load(true);
};

// ---- Tabs (Pfeiltasten, Pos1/Ende)
initTabs();

// ---- Start
applySelection();applyZoneUI();
load(true);
const poller=poll(()=>load(false),()=>pending?2000:5000,true);
poll(async()=>{
  try{const s=await j('api/state?t='+Date.now());robotState=s;syncParams();setText($('ver'),s.version?'v'+s.version:'');put($('offlineAlert'),'hidden',!!s.online)}
  catch(e){}
},5000);
"""

ROOMS_PAGE = _build_page("Karte &amp; Räume – Dreame Local NG", "rooms-page", "rooms", _ROOMS_CSS, _ROOMS_BODY, _ROOMS_JS)

# ------------------------------------------------------------------ Diagnose
_DIAG_CSS = r"""
.wrap{max-width:62rem;margin:0 auto;padding:.5rem max(1rem,env(safe-area-inset-right)) 4rem max(1rem,env(safe-area-inset-left))}
.dhead{display:grid;gap:.8rem;margin-bottom:1rem}
.dhead h1{font-size:1.125rem;font-weight:650;line-height:1.3}
.dhead h1 small{display:block;font-size:.875rem;font-weight:400;color:var(--muted)}
@media (min-width:34rem){.dhead h1 small{display:inline;margin-left:.4rem}}
.dtools{display:flex;flex-wrap:wrap;align-items:center;gap:.5rem 1.5rem}
.dtools .grp{display:flex;flex-wrap:wrap;gap:.4rem}
.dhead h2,.tabpanel h2{font-size:.8125rem;font-weight:650;color:var(--muted);margin-bottom:.4rem}
#mapcheckout{max-height:16rem;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;padding:.7rem .8rem;border:1px solid var(--line);border-radius:var(--r-sm);background:var(--surface);font:.8125rem/1.4 var(--mono)}
.kv li{display:flex;flex-wrap:wrap;gap:.25rem 1rem;padding:.3rem 0;border-bottom:1px solid var(--line);font-size:.875rem;overflow-wrap:anywhere}
.kv li:last-child{border-bottom:0}
.tabs{margin-bottom:.9rem}
.tabpanel{display:grid;grid-template-columns:minmax(0,1fr);gap:.8rem;align-content:start}
.pbar{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:.5rem 1rem}
.pbar .field{display:flex;flex-wrap:wrap;align-items:center;gap:.3rem .6rem}
.pbar select{width:auto;min-width:5.5rem;max-width:100%}
.pbar .field select{min-height:2.125rem;padding-block:.25rem;font-size:.875rem}
@media (pointer:coarse){.pbar .field select{min-height:2.75rem}}
.tbl-wrap{border:1px solid var(--line);border-radius:var(--r-sm);background:var(--surface);overflow:hidden}
.tbl{width:100%;border-collapse:collapse;font-size:.875rem}
.tbl th,.tbl td{padding:.45rem .7rem;text-align:left;vertical-align:top;border-bottom:1px solid var(--line);overflow-wrap:anywhere}
.tbl tr:last-child>*{border-bottom:0}
.tbl thead th{font-size:.8125rem;font-weight:650;color:var(--muted);background:var(--surface-2)}
.tbl th[scope=row]{font-weight:500;color:var(--muted);width:45%}
.tbl .num{text-align:right;white-space:nowrap}
.tbl td.mono{font-family:var(--mono);font-size:.8125rem}
#log{margin:0;padding:.7rem .8rem;border:1px solid var(--line);border-radius:var(--r-sm);background:var(--surface);font:.8125rem/1.4 var(--mono);white-space:pre-wrap;overflow-wrap:anywhere}
.events{border:1px solid var(--line);border-radius:var(--r-sm);background:var(--surface)}
.events li{display:grid;grid-template-columns:6rem minmax(0,1fr) auto;gap:.1rem .75rem;padding:.4rem .7rem;border-bottom:1px solid var(--line);font-size:.8125rem}
.events li:last-child{border-bottom:0}
.events time{color:var(--muted)}
.events b{font-family:var(--mono);font-weight:600;overflow-wrap:anywhere}
.events span{grid-column:2;min-width:0;color:var(--muted);font-family:var(--mono);white-space:pre-wrap;overflow-wrap:anywhere}
.events .cp{grid-column:3;grid-row:1;align-self:start}
.events .res{grid-column:2/-1;display:grid;grid-template-columns:auto 4.9rem minmax(0,1fr);gap:.1rem .5rem;margin:.1rem 0 0 .6rem;padding-left:.6rem;border-left:2px solid var(--line)}
.events .res .ic{color:var(--muted);margin-top:.15rem}
.events .res time{font-variant-numeric:tabular-nums}
.events .res span{grid-column:3}
.empty{padding:.8rem .2rem;color:var(--muted)}
"""

_DIAG_BODY = r"""<main class="wrap" id="main" tabindex="-1">
<div class="dhead">
  <h1>Diagnose &amp; Ereignisse <small id="diagSum"></small></h1>
  <div class="dtools" role="toolbar" aria-label="Steuerung und Diagnose">
    <div class="grp" role="group" aria-label="Steuerung">
      <button type="button" class="btn sm primary" data-cmd="start">@@i:play@@Start</button>
      <button type="button" class="btn sm" data-cmd="pause">@@i:pause@@Pause</button>
      <button type="button" class="btn sm" data-cmd="return_to_base">@@i:dock@@Zur Basis</button>
      <button type="button" class="btn sm" data-cmd="stop">@@i:stop@@Stop</button>
      <button type="button" class="btn sm" data-cmd="locate">@@i:locate@@Finden</button>
    </div>
    <div class="grp" role="group" aria-label="Diagnose">
      <button type="button" class="btn sm" id="refresh">@@i:refresh@@Aktualisieren</button>
      <button type="button" class="btn sm" id="mapreq">@@i:map@@Karte anfordern</button>
      <button type="button" class="btn sm" id="mapcheck">Karte prüfen</button>
    </div>
  </div>
  <div class="alert err" id="diagErr" hidden>@@i:alert@@<div>Diagnose nicht verfügbar.</div></div>
  <pre id="mapcheckout" hidden></pre>
  <section aria-labelledby="h-cl"><h2 id="h-cl">Verbundene Clients</h2><ul class="kv" id="dClients"></ul></section>
</div>

<div class="tabs" role="tablist" aria-label="Diagnosebereiche">
  <button type="button" role="tab" id="t-props" aria-controls="p-props" aria-selected="true">Eigenschaften</button>
  <button type="button" role="tab" id="t-events" aria-controls="p-events" aria-selected="false" tabindex="-1">Ereignisse</button>
  <button type="button" role="tab" id="t-uploads" aria-controls="p-uploads" aria-selected="false" tabindex="-1">Letzte Uploads</button>
</div>

<section class="tabpanel" role="tabpanel" id="p-props" aria-labelledby="t-props">
  <div class="pbar"><h2>Eigenschaften (Properties)</h2>
    <label class="switch"><input type="checkbox" role="switch" id="rawToggle">Unformatiert anzeigen</label></div>
  <div class="tbl-wrap" id="propWrap"><table class="tbl"><caption class="sr-only">Eigenschaften des Roboters</caption>
    <thead><tr><th scope="col">Eigenschaft</th><th scope="col">Wert</th></tr></thead><tbody id="propBody"></tbody></table></div>
  <pre id="log" hidden></pre>
</section>

<section class="tabpanel" role="tabpanel" id="p-events" aria-labelledby="t-events" hidden>
  <div class="pbar"><h2>Ereignisse</h2>
    <div class="field"><label class="switch"><input type="checkbox" role="switch" id="evAuto" checked>Automatisch aktualisieren</label>
      <label for="evCount">Anzeigen</label>
      <select id="evCount"><option>25</option><option>50</option><option>100</option><option>250</option></select>
      <button type="button" class="btn sm quiet" id="evCopyAll" title="Liste kopieren" aria-label="Gesamte Liste kopieren">@@i:copy@@</button></div></div>
  <ul class="events" id="dEvents" aria-live="off"></ul>
</section>

<section class="tabpanel" role="tabpanel" id="p-uploads" aria-labelledby="t-uploads" hidden>
  <h2>Letzte Uploads</h2>
  <div class="tbl-wrap" id="upWrap"><table class="tbl"><caption class="sr-only">Letzte Uploads</caption>
    <thead><tr><th scope="col">Pfad</th><th scope="col" class="num">Größe</th><th scope="col">Datum &amp; Uhrzeit</th></tr></thead><tbody id="dUploads"></tbody></table></div>
  <p class="empty" id="upEmpty" hidden>Keine Uploads vorhanden.</p>
</section>
</main>"""

_DIAG_JS = r"""
let last={},fails=0,diagData=null,diagSig='',propSig='';
const PROP_DE={STATE:'Status',ERROR:'Fehlercode',BATTERY_LEVEL:'Akkustand',CHARGING_STATUS:'Ladestatus',STATUS:'Betriebsstatus',CLEANING_TIME:'Reinigungszeit',
  CLEANED_AREA:'Gereinigte Fläche',SUCTION_LEVEL:'Saugstärke',WATER_VOLUME:'Wischfeuchtigkeit',WETNESS_LEVEL:'Feuchtigkeitsstufe',CLEANING_MODE:'Reinigungsmodus',
  TASK_STATUS:'Auftragsstatus',CHILD_LOCK:'Kindersicherung',CARPET_BOOST:'Teppichverstärkung',CARPET_SENSITIVITY:'Teppich-Empfindlichkeit',
  CARPET_RECOGNITION:'Teppicherkennung',VOLUME:'Lautstärke',DND:'Nicht stören',DND_START:'Nicht stören ab',DND_END:'Nicht stören bis',TIMEZONE:'Zeitzone',
  SERIAL_NUMBER:'Seriennummer',VERSION:'Version',MAP_NAME:'Kartenname',SELF_WASH_BASE_STATUS:'Status der Waschstation',DRAINAGE_STATUS:'Abpump-Status',
  MAIN_BRUSH_LEFT:'Hauptbürste (Rest %)',MAIN_BRUSH_TIME_LEFT:'Hauptbürste (Restzeit h)',SIDE_BRUSH_LEFT:'Seitenbürste (Rest %)',SIDE_BRUSH_TIME_LEFT:'Seitenbürste (Restzeit h)',
  FILTER_LEFT:'Filter (Rest %)',FILTER_TIME_LEFT:'Filter (Restzeit h)',SENSOR_DIRTY_LEFT:'Sensoren (Rest %)',SENSOR_DIRTY_TIME_LEFT:'Sensoren (Restzeit h)',
  MOP_PAD_LEFT:'Wischpad (Rest %)',MOP_PAD_TIME_LEFT:'Wischpad (Restzeit h)',TOTAL_CLEANING_TIME:'Gesamte Reinigungszeit',TOTAL_CLEANED_AREA:'Gesamte gereinigte Fläche',
  CLEANING_COUNT:'Anzahl Reinigungen',FIRST_CLEANING_DATE:'Erste Reinigung',AUTO_EMPTY_STATUS:'Absaugstation-Status',DUST_BAG_STATUS:'Staubbeutel-Status',
  CLEAN_WATER_TANK_STATUS:'Frischwassertank-Status',DIRTY_WATER_TANK_STATUS:'Schmutzwassertank-Status',DETERGENT_STATUS:'Reinigungsmittel-Status',
  AUTO_EMPTY_FREQUENCY:'Absaug-Häufigkeit',MOP_IN_STATION:'Wischpad in Station',MOP_PAD_INSTALLED:'Wischpad angebracht',WIFI_INFO:'WLAN-Info',ROBOT_TIME:'Roboterzeit'};
const nice=k=>{if(PROP_DE[k])return PROP_DE[k];const t=String(k).toLowerCase().replace(/_/g,' ');return t.charAt(0).toUpperCase()+t.slice(1)};
const VAL_DE={SUCTION_LEVEL:['suction',['quiet','standard','strong','turbo']],WATER_VOLUME:['water',[null,'low','medium','high']]};
function propVal(k,v,s){
  const t=valText(v);if(v==null||v==='')return t;
  if(k==='STATE'&&s.state&&s.state!=='UNKNOWN')return t+' ('+lbl('state',s.state)+')';
  const m=VAL_DE[k];if(m&&m[1][v])return t+' ('+lbl(m[0],m[1][v])+')';
  return t}
const cell=(tag,text,cls,scope)=>{const e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;if(scope)e.scope=scope;return e};
function valText(v){return v==null||v===''?'–':typeof v==='object'?JSON.stringify(v):String(v)}
function applyState(s,failed){
  if(!s)return;
  $('ver').textContent=s.version?'v'+s.version:'';
  const props=s.props||{},sig=JSON.stringify(props);
  if(sig===propSig)return;propSig=sig;
  $('propBody').replaceChildren(...Object.entries(props).map(([k,v])=>{
    const tr=document.createElement('tr');tr.append(cell('th',nice(k),'','row'),cell('td',propVal(k,v,s)));return tr}));
  $('log').textContent=JSON.stringify(props,null,1);
}
async function tick(){
  try{const s=await j('api/state?t='+Date.now());if(s.state===undefined)throw new Error('ungültige Antwort');last=s;fails=0;applyState(s,false)}
  catch(e){fails++;applyState(last.state!==undefined?last:null,true)}
}
function fillList(ul,items){ul.replaceChildren(...items)}
function li(text,cls){const e=document.createElement('li');e.textContent=text;if(cls)e.className=cls;return e}
function sizeText(n){return n>=1048576?(n/1048576).toFixed(1)+' MB':(n/1024).toFixed(1)+' KB'}
const WHEN=new Intl.DateTimeFormat('de-DE',{dateStyle:'short',timeStyle:'medium'});
// Zeichenketten, die gueltiges JSON (Objekt/Array) enthalten, rekursiv als Objekt darstellen (nur Anzeige).
function deepParse(v,d){
  d=d||0;
  if(d>8)return v;
  if(typeof v==='string'){
    const t=v.trim(),c=t.charAt(0);
    if((c==='{'||c==='[')&&/[}\]]$/.test(t)){try{return deepParse(JSON.parse(t),d+1)}catch(e){}}
    return v;
  }
  if(Array.isArray(v))return v.map(x=>deepParse(x,d+1));
  if(v&&typeof v==='object'){const o={};for(const k in v)o[k]=deepParse(v[k],d+1);return o}
  return v;
}
function evBody(rest){return JSON.stringify(deepParse(rest))}
function evLine(e){const {ts,kind,...rest}=e;return ts+' '+kind+' '+evBody(rest)}
// command_result unter das zugehoerige command (gleiche id) gruppieren; ohne passendes command in der Anzeige bleibt es eigenstaendig.
function groupEvents(ev){
  const cmds=new Map();
  for(const e of ev)if(e.kind==='command'&&e.id!=null&&!cmds.has(e.id))cmds.set(e.id,{e,res:[]});
  const out=[];
  for(const e of ev){
    if(e.kind==='command_result'&&cmds.has(e.id)){cmds.get(e.id).res.push(e);continue}
    out.push(e.kind==='command'&&cmds.has(e.id)&&cmds.get(e.id).e===e?cmds.get(e.id):{e,res:[]});
  }
  for(const g of out)g.res.reverse();
  return out;
}
const groupLines=g=>[evLine(g.e),...g.res.map(r=>'  └> '+evLine(r))].join('\n');
async function copyText(text,label){
  let ok=false;
  try{if(navigator.clipboard&&window.isSecureContext){await navigator.clipboard.writeText(text);ok=true}}catch(e){}
  if(!ok){
    const ta=document.createElement('textarea');ta.value=text;ta.setAttribute('readonly','');
    ta.style.cssText='position:fixed;left:-9999px;top:0';document.body.appendChild(ta);ta.select();
    try{ok=document.execCommand('copy')}catch(e){}
    ta.remove();
  }
  toast(ok?label+' kopiert':'Kopieren nicht möglich',null,ok?'ok':'err');
}
function shownEvents(){const n=Number($('evCount').value)||25;return((diagData&&diagData.events)||[]).slice(0,n)}
function renderEvents(){
  if(!diagData)return;
  const ev=shownEvents();
  fillList($('dEvents'),ev.length?groupEvents(ev).map(g=>{
    const e=g.e;
    const {ts,kind,...rest}=e;const row=document.createElement('li');
    const t=document.createElement('time');t.textContent=ts;
    const k=document.createElement('b');k.textContent=kind;
    const full=evBody(rest);
    const r=document.createElement('span');r.textContent=full.length>4200?full.slice(0,4200)+' …':full;
    const b=document.createElement('button');b.type='button';b.className='btn sm quiet cp';b.title='Eintrag kopieren';b.innerHTML=ICON('copy');
    b.setAttribute('aria-label','Ereignis '+kind+' '+ts+' kopieren');
    b.onclick=()=>copyText(groupLines(g),'Ereignis');
    row.append(t,k,b,r);
    for(const x of g.res){
      const {ts:xt,kind:xk,...xr}=x,d=document.createElement('div');d.className='res';
      const rt=document.createElement('time');rt.textContent=xt;
      const rs=document.createElement('span');const xb=evBody(xr);rs.textContent=xb.length>4200?xb.slice(0,4200)+' …':xb;
      d.innerHTML=ICON('reply');d.append(rt,rs);row.append(d);
    }
    return row}):[li('keine Ereignisse')]);
}
async function diag(force){
  if(force!==true&&!$('evAuto').checked)return;
  try{
    const d=await j('api/diagnostics');
    $('diagErr').hidden=true;
    const sig=JSON.stringify(d);
    if(sig===diagSig)return;diagSig=sig;diagData=d;
    const ev=d.events||[];
    $('diagSum').textContent=ev.length?'· '+ev.length+' Ereignisse, zuletzt '+ev[0].ts:'· keine Ereignisse';
    fillList($('dClients'),(d.clients||[]).length?d.clients.map(c=>li(c.client_id+'  '+(c.peer||'')+'  '+(c.topics||[]).join(', '))):[li('keine MQTT-Clients')]);
    const ups=(d.uploads||[]).slice(0,25);
    $('upEmpty').hidden=!!ups.length;$('upWrap').hidden=!ups.length;
    $('dUploads').replaceChildren(...ups.map(u=>{
      const tr=document.createElement('tr');
      tr.append(cell('td',u.name,'mono'),cell('td',sizeText(u.size),'num'),cell('td',WHEN.format(new Date(u.mtime*1000))));return tr}));
    renderEvents();
  }catch(e){$('diagErr').hidden=false}
}
initTabs();
$('rawToggle').onchange=()=>{const raw=$('rawToggle').checked;$('log').hidden=!raw;$('propWrap').hidden=raw};
try{const v=localStorage.getItem('dl-evcount');if(v&&[...$('evCount').options].some(o=>o.value===v))$('evCount').value=v}catch(e){}
try{if(localStorage.getItem('dl-evauto')==='0')$('evAuto').checked=false}catch(e){}
$('evAuto').onchange=()=>{try{localStorage.setItem('dl-evauto',$('evAuto').checked?'1':'0')}catch(e){}if($('evAuto').checked)diag(true)};
$('evCopyAll').onclick=()=>{const ev=shownEvents();if(!ev.length){toast('Keine Ereignisse zum Kopieren',null,'err');return}copyText(groupEvents(ev).map(groupLines).join('\n'),'Liste')};
$('evCount').onchange=()=>{try{localStorage.setItem('dl-evcount',$('evCount').value)}catch(e){}renderEvents()};
const send=(body,label,btn)=>sendCmd(body,label,btn,()=>{tick();diag()});
document.querySelectorAll('button[data-cmd]').forEach(b=>b.onclick=()=>send({action:b.dataset.cmd},b.textContent.trim(),b));
$('mapreq').onclick=async()=>{
  const btn=$('mapreq');btn.disabled=true;
  try{
    const s=last.did!==undefined?last:await j('api/state');
    const frame=JSON.stringify({req_type:1,frame_type:'I',force_type:1,time:Date.now()});
    await send({method:'action',params:{did:String(s.did),siid:6,aiid:1,in:[{piid:2,value:frame}]}},'Karte anfordern');
  }catch(e){toast('Karte anfordern fehlgeschlagen.',e.message,'err')}
  btn.disabled=false;setTimeout(diag,1000);
};
$('mapcheck').onclick=async()=>{
  const out=$('mapcheckout');out.hidden=false;out.textContent='Prüfe …';
  try{const r=await j('api/mapcheck');out.textContent=(r.ok?'Kartenblob gültig.\n':'Kartenblob nicht gültig: '+(r.error||'unbekannt')+'\n')+JSON.stringify(r,null,2)}
  catch(e){out.textContent='Kartenprüfung fehlgeschlagen: '+e.message}
};
$('refresh').onclick=()=>{tick();diag(true)};
poll(tick,3000);poll(diag,5000);
"""

# ------------------------------------------------------------------ Sicherungen
_BACKUPS_CSS = r"""
.wrap{max-width:62rem;margin:0 auto;padding:.5rem max(1rem,env(safe-area-inset-right)) 4rem max(1rem,env(safe-area-inset-left))}
.wrap h1{font-size:1.125rem;font-weight:650;margin-bottom:.4rem}
.wrap p.hint{color:var(--muted);font-size:.875rem;margin-bottom:1rem}
.bk{display:grid;gap:.6rem;margin-bottom:1rem}
.bk-row{display:flex;flex-wrap:wrap;gap:.5rem 1rem;align-items:center}
.bk-row b{font-weight:650}
.bk img{max-width:100%;height:auto;border:1px solid var(--line);border-radius:var(--r-sm);background:var(--map-bg,var(--surface-2))}
"""
_BACKUPS_BODY = r"""
<main id="main" class="wrap">
  <h1>Kartensicherungen</h1>
  <p class="hint">Vom Roboter hochgeladene Sicherungen der Karte (Archiv-Slots 100 und höher). Nur Ansicht, nichts wird zurückgespielt.</p>
  <div id="list" aria-live="polite">Lade …</div>
</main>
"""
_BACKUPS_JS = r"""
(async function(){
  const list=document.getElementById('list');
  let items=[];
  try{items=await (await fetch('api/backups')).json()}catch(e){list.textContent='Sicherungen nicht verfügbar.';return}
  if(!items.length){list.textContent='Keine Sicherungen im Archiv gefunden.';return}
  list.textContent='';
  items.forEach(function(b){
    const box=document.createElement('section');box.className='box bk';
    const row=document.createElement('div');row.className='bk-row';
    const t=document.createElement('b');t.textContent=b.time.replace('T',' ').replace('Z',' UTC');row.appendChild(t);
    const meta=document.createElement('span');meta.textContent='Slot '+b.slot+' · Karte '+(b.map_ids.join(', ')||'?')+' · '+Math.round(b.size/1024)+' KB';row.appendChild(meta);
    const sel=document.createElement('select');sel.setAttribute('aria-label','Bild wählen');
    b.images.forEach(function(n){const o=document.createElement('option');o.value=n;o.textContent=n;sel.appendChild(o)});
    row.appendChild(sel);box.appendChild(row);
    const img=document.createElement('img');img.alt='Sicherungskarte '+b.time;img.loading='lazy';box.appendChild(img);
    function show(){if(!sel.value){img.hidden=true;return}img.hidden=false;img.src='api/backup_image?'+new URLSearchParams({slot:b.slot,file:b.file,member:sel.value})}
    sel.onchange=show;show();list.appendChild(box);
  });
})();
"""
_SC_CSS = r"""
.wrap{max-width:62rem;margin:0 auto;padding:.5rem max(1rem,env(safe-area-inset-right)) 4rem max(1rem,env(safe-area-inset-left))}
.wrap h1{font-size:1.125rem;font-weight:650;margin-bottom:.4rem}
.wrap p.hint{color:var(--muted);font-size:.875rem;margin-bottom:1rem}
.sc{display:grid;gap:.5rem;margin-bottom:.8rem}
.sc-head{display:flex;flex-wrap:wrap;gap:.5rem 1rem;align-items:center}
.sc-head b{font-weight:650;font-size:1rem}
.sc-head .id{color:var(--muted);font-size:.8rem}
.sc-rooms{color:var(--muted);font-size:.875rem}
.sc-actions{display:flex;flex-wrap:wrap;gap:.5rem}
.sc-edit{display:grid;gap:.6rem}
.sc-edit label{display:grid;gap:.2rem;font-size:.85rem}
.sc-table{width:100%;border-collapse:collapse;font-size:.875rem}
.sc-table th,.sc-table td{padding:.3rem .4rem;text-align:left;border-bottom:1px solid var(--line);vertical-align:middle}
.sc-table select{max-width:9rem}
.sc-table .mv{white-space:nowrap}
.sc-table .mvbox{display:inline-flex;align-items:center;gap:.4rem;vertical-align:middle}
.sc-table .mvbtns{display:inline-flex;flex-direction:column;gap:.15rem}
.sc-table .mvbtns button{box-sizing:border-box;width:1.9rem;height:1.9rem;padding:0;display:inline-flex;align-items:center;justify-content:center;line-height:1}
.sc-table .mvcol{display:inline-flex;flex-direction:column;align-items:center;gap:.3rem}
.sc-table .grip{box-sizing:border-box;width:1.9rem;height:1.9rem;display:inline-flex;align-items:center;justify-content:center;border:1px solid var(--line);border-radius:var(--r-sm);background:var(--surface-2);color:var(--muted);cursor:grab;touch-action:none;user-select:none;-webkit-user-select:none;font-size:1.1rem;line-height:1}
.sc-table .grip:active{cursor:grabbing}
.sc-chip{display:inline-flex;align-items:center;gap:.5rem;padding:.3rem .6rem;border:1px solid var(--line);border-radius:var(--r-sm);background:var(--surface-2);cursor:ns-resize;touch-action:none;user-select:none;-webkit-user-select:none}
.sc-chip .dot{width:.75rem;height:.75rem;border-radius:50%;flex:none}
.sc-chip .cnt{color:var(--muted);font-size:.8rem}
.sc-table tr.dragging{background:var(--surface-2);outline:2px solid var(--accent,currentColor);opacity:.45}
.sc-ghost{border-collapse:collapse;font-size:.875rem}
.sc-ghost td{padding:.3rem .4rem;vertical-align:middle}
.sc-table tr.dragging .sc-chip{cursor:grabbing}
.sc-table tr.off .sc-chip{opacity:.55}
.sc-note{font-size:.85rem;color:var(--muted)}
"""
_SC_BODY = r"""
<main id="main" class="wrap">
  <h1>Raumlisten (Kurzbefehle des Roboters)</h1>
  <p class="hint">Benannte Raumlisten mit Saugstufe, Wischfeuchtigkeit, Wiederholungen und Modus je Raum. Sie liegen auf dem Roboter und erscheinen in Home Assistant über die Tasshack-Integration als Buttons und im Attribut <code>shortcuts</code>. Start in HA: Service <code>dreame_vacuum.vacuum_start_shortcut</code> mit der ID.</p>
  <div id="scStatus" class="sc-note" aria-live="polite"></div>
  <div id="scList"></div>
  <p><button type="button" class="btn primary" id="scNew">Neue Raumliste</button> <button type="button" class="btn" id="scReload">Vom Roboter neu laden</button></p>
  <section class="box sc-edit" id="scEdit" hidden aria-labelledby="scEditTitle">
    <h2 id="scEditTitle">Raumliste bearbeiten</h2>
    <label>Name (höchstens 20 Zeichen)<input id="scName" maxlength="20" autocomplete="off"></label>
    <table class="sc-table"><thead><tr><th>Auswahl</th><th>Raum (zum Umreihen ziehen)</th><th>Saugstufe</th><th>Wischfeuchtigkeit</th><th>Wdh.</th><th>Modus</th></tr></thead><tbody id="scRows"></tbody></table>
    <p class="sc-note" id="scEditNote"></p>
    <div class="sc-actions"><button type="button" class="btn primary" id="scSave">Speichern</button><button type="button" class="btn" id="scCancel">Abbrechen</button></div>
  </section>
</main>
"""
_SC_JS = r"""
(function(){
  let data=null,editing=null,rows=[];
  const SUCTION=LBL.suction,WATER=LBL.water,MODE=LBL.mode;
  const roomName=id=>{const r=(data.rooms||[]).find(x=>x.id===id);return r?r.name:'Raum '+id};
  const el=(t,c,x)=>{const e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e};
  function sel(opts,labels,val){const s=document.createElement('select');for(const o of opts){const op=document.createElement('option');op.value=o;op.textContent=labels[o]||o;s.append(op)}if(val&&opts.includes(val))s.value=val;return s}
  async function load(){
    $('scStatus').textContent='Lade vom Roboter …';
    try{data=await j('api/shortcuts')}catch(e){$('scStatus').textContent='Nicht erreichbar: '+e.message;return}
    $('scStatus').textContent=data.ok?'':('Roboter nicht erreichbar: '+(data.error||'')+(data.cached?' (letzter gespeicherter Stand wird gezeigt)':''));
    render();
  }
  function render(){
    const list=$('scList');list.replaceChildren();
    const items=(data&&data.items)||[];
    if(!items.length)list.append(el('p','sc-note',data&&data.ok?'Noch keine Raumliste auf dem Roboter.':'Keine Raumlisten bekannt.'));
    for(const it of items){
      const box=el('section','box sc');
      const head=el('div','sc-head');head.append(el('b',null,it.name||'(ohne Namen)'),el('span','id','#'+it.id));box.append(head);
      let txt;
      if(it.detail_error)txt='Details nicht lesbar: '+it.detail_error;
      else txt=it.rooms.map(r=>roomName(r.id)).join(' → ')||'keine Räume (andere Art von Kurzbefehl)';
      box.append(el('div','sc-rooms',txt+(it.stages>1?' · '+it.stages+' Durchgänge':'')));
      const act=el('div','sc-actions');
      const go=el('button','btn','Starten');go.type='button';go.onclick=()=>run(it);
      const ed=el('button','btn','Bearbeiten');ed.type='button';ed.disabled=!it.editable;ed.title=it.editable?'':'Dieser Kurzbefehl enthält Zonen, ganze Wohnung oder mehrere Durchgänge und wird hier nicht überschrieben.';ed.onclick=()=>edit(it);
      const dup=el('button','btn','Duplizieren');dup.type='button';dup.disabled=!it.editable||!it.rooms.length;dup.title=it.editable?'':'Dieser Kurzbefehl enthält Zonen oder mehrere Durchgänge und kann hier nicht kopiert werden.';dup.onclick=()=>duplicate(it);
      const rn=el('button','btn','Umbenennen');rn.type='button';rn.onclick=()=>rename(it);
      const del=el('button','btn danger','Löschen');del.type='button';del.onclick=()=>remove(it);
      act.append(go,ed,dup,rn,del);box.append(act);list.append(box);
    }
  }
  async function act(body,label){
    try{const r=await j('api/shortcuts/action',POST(body));if(r.ok===false)throw new Error(r.error||'abgelehnt');toast(label+': ok');return r}
    catch(e){toast(label+' fehlgeschlagen.',e.message,'err');return null}
  }
  async function run(it){
    const ok=await ask({title:'„'+it.name+'“ starten?',body:[it.rooms.map(r=>roomName(r.id)).join(', ')],confirm:'Reinigung starten'});
    if(ok)act({action:'start',id:it.id},'Start');
  }
  async function rename(it){
    const name=await ask({title:'Raumliste umbenennen',input:{label:'Neuer Name',value:it.name},confirm:'Umbenennen'});
    if(name&&await act({action:'rename',id:it.id,name},'Umbenennen'))load();
  }
  async function duplicate(it){
    const sfx=' (DUP)';
    const name=((it.name||'')+sfx).length>20?(it.name||'').slice(0,20-sfx.length)+sfx:(it.name||'')+sfx;
    const rooms=it.rooms.map(r=>({id:r.id,suction:r.suction,water:r.water,times:r.times,mode:r.mode,extra:r.extra}));
    if(await act({action:'save',id:null,name,rooms},'Duplizieren'))load();
  }
  async function remove(it){
    const ok=await ask({title:'„'+it.name+'“ löschen?',body:['Die Raumliste wird auf dem Roboter gelöscht. Automationen in HA, die sie starten, laufen dann ins Leere.'],confirm:'Löschen',danger:true});
    if(ok&&await act({action:'delete',id:it.id},'Löschen'))load();
  }
  function edit(it){
    editing=it;
    const pick=new Map((it?it.rooms:[]).map(r=>[r.id,r]));
    const order=[...pick.keys()];
    // Ausgeblendete Raeume erscheinen nur, wenn sie schon in der Liste stehen.
    for(const r of data.rooms||[])if(!pick.has(r.id)&&!r.hidden)order.push(r.id);
    rows=order.map(id=>{const r=pick.get(id);return {id,on:!!r,suction:r&&r.suction||'standard',water:r&&r.water||'medium',times:r?r.times:1,mode:r&&r.mode||data.options.modes[0]}});
    $('scName').value=it?it.name:'';
    $('scEditTitle').textContent=it?'Raumliste bearbeiten':'Neue Raumliste';
    $('scEditNote').textContent=(it&&it.extra)?'Zusatzwerte der vorhandenen Einträge bleiben erhalten.':'';
    drawRows();$('scEdit').hidden=false;$('scName').focus();
  }
  const roomColor=id=>{const r=(data.rooms||[]).find(x=>x.id===id);return r&&r.color||'#888'};
  function startDrag(ev,tr){
    if(ev.button!=null&&ev.button>0)return;
    ev.preventDefault();
    const tb=$('scRows'),rect=tr.getBoundingClientRect(),grab=ev.clientY-rect.top;
    // Halbtransparente Kopie der Zeile folgt dem Zeiger senkrecht. Die Zeile selbst
    // wandert als Platzhalter durch die Liste; Listener haengen am window, weil das
    // Umhaengen der Zeile im DOM sonst den Pointer-Capture beendet.
    const gt=document.createElement('table');gt.className='sc-table sc-ghost';
    const gb=document.createElement('tbody');gb.append(tr.cloneNode(true));gt.append(gb);
    const src=[...tr.children],dst=[...gb.firstChild.children];
    src.forEach((c,i)=>{dst[i].style.width=c.getBoundingClientRect().width+'px'});
    gt.style.cssText='position:fixed;left:'+rect.left+'px;top:'+rect.top+'px;width:'+rect.width+'px;opacity:.5;pointer-events:none;z-index:1000;margin:0;background:var(--surface-2);box-shadow:0 4px 14px rgba(0,0,0,.3)';
    document.body.append(gt);tr.classList.add('dragging');
    const prevSel=document.body.style.userSelect;document.body.style.userSelect='none';
    const move=e=>{
      gt.style.top=(e.clientY-grab)+'px';
      let ref=null;
      for(const o of tb.children){
        if(o===tr)continue;
        const b=o.getBoundingClientRect();
        if(e.clientY<b.top+b.height/2){ref=o;break}
      }
      if(ref!==tr.nextElementSibling)tb.insertBefore(tr,ref);
    };
    const end=()=>{
      window.removeEventListener('pointermove',move);window.removeEventListener('pointerup',end);window.removeEventListener('pointercancel',end);
      gt.remove();document.body.style.userSelect=prevSel;tr.classList.remove('dragging');
      rows=[...tb.children].map(x=>x._row);drawRows();
    };
    window.addEventListener('pointermove',move);window.addEventListener('pointerup',end);window.addEventListener('pointercancel',end);
  }
  function drawRows(){
    const tb=$('scRows');tb.replaceChildren();
    rows.forEach((r,i)=>{
      const tr=document.createElement('tr');tr._row=r;tr.classList.toggle('off',!r.on);
      const c0=el('td','mv');
      const cb=document.createElement('input');cb.type='checkbox';cb.checked=r.on;cb.setAttribute('aria-label',roomName(r.id)+' aufnehmen');
      cb.onchange=()=>{r.on=cb.checked;tr.classList.toggle('off',!r.on)};
      const up=el('button','btn','↑');up.type='button';up.setAttribute('aria-label','nach oben');up.onclick=()=>{if(i>0){[rows[i-1],rows[i]]=[rows[i],rows[i-1]];drawRows()}};
      const dn=el('button','btn','↓');dn.type='button';dn.setAttribute('aria-label','nach unten');dn.onclick=()=>{if(i<rows.length-1){[rows[i+1],rows[i]]=[rows[i],rows[i+1]];drawRows()}};
      const btns=el('span','mvbtns');btns.append(up,dn);
      const grip=el('span','grip','⠿');grip.title='Ziehen, um die Reihenfolge zu ändern';grip.setAttribute('role','img');grip.setAttribute('aria-label','Zum Umreihen ziehen');
      grip.onpointerdown=e=>startDrag(e,tr);
      const col=el('span','mvcol');col.append(cb,grip);
      const mvb=el('span','mvbox');mvb.append(col,btns);c0.append(mvb);
      const chip=el('div','sc-chip');chip.title='Ziehen, um die Reihenfolge zu ändern';
      const dot=el('span','dot');dot.style.background=roomColor(r.id);
      const cnt=el('span','cnt',r.times+'×');
      chip.append(dot,el('span',null,roomName(r.id)),cnt);
      chip.onpointerdown=e=>startDrag(e,tr);
      const c1=el('td');c1.append(chip);tr.append(c0,c1);
      const s=sel(data.options.suction,SUCTION,r.suction);s.onchange=()=>{r.suction=s.value};
      const w=sel(data.options.water,WATER,r.water);w.onchange=()=>{r.water=w.value};
      const t=sel(['1','2','3'],{},String(r.times));t.onchange=()=>{r.times=Number(t.value);cnt.textContent=r.times+'×'};
      const m=sel(data.options.modes,MODE,r.mode);m.onchange=()=>{r.mode=m.value};
      for(const x of [s,w,t,m]){const td=document.createElement('td');td.append(x);tr.append(td)}
      tb.append(tr);
    });
  }
  $('scNew').onclick=()=>edit(null);
  $('scReload').onclick=load;
  $('scCancel').onclick=()=>{$('scEdit').hidden=true;editing=null};
  $('scSave').onclick=async()=>{
    const name=$('scName').value.trim();
    const chosen=rows.filter(r=>r.on).map(r=>({id:r.id,suction:r.suction,water:r.water,times:r.times,mode:r.mode,
      extra:(editing&&editing.rooms.find(x=>x.id===r.id)||{}).extra}));
    if(!name){toast('Name fehlt',null,'warn');return}
    if(!chosen.length){toast('Keine Räume ausgewählt',null,'warn');return}
    const r=await act({action:'save',id:editing?editing.id:null,name,rooms:chosen},'Speichern');
    if(r){$('scEdit').hidden=true;editing=null;load()}
  };
  load();
})();
"""
SHORTCUTS_PAGE = _build_page("Raumlisten – Dreame Local NG", "shortcuts-page", "shortcuts", _SC_CSS, _SC_BODY, _SC_JS)

BACKUPS_PAGE = _build_page("Sicherungen – Dreame Local NG", "backups-page", "backups", _BACKUPS_CSS, _BACKUPS_BODY, _BACKUPS_JS)

DIAG_PAGE = _build_page("Diagnose &amp; Ereignisse – Dreame Local NG", "diag-page", "diag", _DIAG_CSS, _DIAG_BODY, _DIAG_JS)


@web.middleware
async def ingress_middleware(request: web.Request, handler):
    """HA-Ingress stellt /api/hassio_ingress/<token>/... voran."""
    path = request.path
    if path.startswith("/api/hassio_ingress/"):
        parts = path.split("/", 4)
        rest = "/" + (parts[4] if len(parts) > 4 else "")
        request = request.clone(rel_url=request.rel_url.with_path(rest))
    return await handler(request)


@web.middleware
async def no_cache(request: web.Request, handler):
    response = await handler(request)
    response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


class Web:
    def __init__(
        self,
        device: Device,
        port: int = 8099,
        data_dir: Path | None = None,
        clients_fn=None,
        version: str = "",
    ) -> None:
        self.dev = device
        self.clients_fn = clients_fn
        self.version = version
        self.port = port
        self.data_dir = data_dir or Path("/data")
        # Decodierte Karte nur neu berechnen, wenn sich die Dateien aendern.
        self._map_sig: tuple | None = None
        self._map_item: dict | None = None
        self._live_text: str = ""
        self._live_decoded = None
        self._live_view_sig: tuple | None = None
        self._live_view_item: dict | None = None
        self.app = web.Application(
            client_max_size=512 * 1024 * 1024,
            middlewares=[ingress_middleware, no_cache],
        )
        self.app.add_routes(
            [
                web.get("/", self.index),
                web.get("/api/state", self.state),
                web.get("/api/uploads", self.uploads),
                web.get("/api/diagnostics", self.diagnostics),
                web.get("/api/mapcheck", self.mapcheck),
                web.get("/rooms", self.rooms_page),
                web.get("/diagnostics", self.diag_page),
                web.get("/shortcuts", self.shortcuts_page),
                web.get("/api/shortcuts", self.shortcuts_data),
                web.post("/api/shortcuts/action", self.shortcuts_action),
                web.get("/backups", self.backups_page),
                web.get("/api/backups", self.backups_data),
                web.get("/api/backup_image", self.backup_image),
                web.get("/api/rooms", self.rooms_data),
                web.get("/api/robot", self.robot_data),
                web.get("/api/pathfit", self.pathfit),
                web.get("/api/map.png", self.map_png),
                web.get("/api/error_image/{code:\\d+}", self.error_image),
                web.post("/api/rooms/action", self.room_action),
                web.post("/api/command", self.command),
                web.put("/upload/{name:.*}", self.upload),
            ]
        )

    async def start(self) -> None:
        runner = web.AppRunner(self.app)
        await runner.setup()
        site = web.TCPSite(runner, "0.0.0.0", self.port)
        await site.start()
        log.info("Web-UI auf :%d", self.port)

    async def index(self, request: web.Request) -> web.Response:
        return web.Response(text=PAGE, content_type="text/html")

    async def state(self, request: web.Request) -> web.Response:
        snap = self.dev.snapshot()
        snap["version"] = self.version
        if self.clients_fn:
            # Online-Status direkt aus den aktiven MQTT-Sessions ableiten,
            # damit eine verspaetete alte Session ihn nicht dauerhaft kippt.
            clients = self.clients_fn()
            snap["online"] = any(
                str(c.get("client_id", "")).startswith("device_") for c in clients
            )
            snap["clients"] = clients
        return web.json_response(snap)

    async def uploads(self, request: web.Request) -> web.Response:
        root = self.data_dir / "uploads"
        files = []
        if root.exists():
            for p in root.rglob("*"):
                if p.is_file():
                    st = p.stat()
                    files.append({"name": str(p.relative_to(root)), "size": st.st_size,
                                  "mtime": int(st.st_mtime)})
        files.sort(key=lambda x: x["mtime"], reverse=True)
        return web.json_response({"uploads": files, "log": str(self.data_dir / "api.log")})

    async def diagnostics(self, request: web.Request) -> web.Response:
        root = self.data_dir / "uploads"
        uploads = []
        if root.exists():
            for p in root.rglob("*"):
                if p.is_file():
                    st = p.stat()
                    uploads.append({"name": str(p.relative_to(root)), "size": st.st_size,
                                    "mtime": int(st.st_mtime)})
        uploads.sort(key=lambda x: x["mtime"], reverse=True)
        clients = self.clients_fn() if self.clients_fn else []
        return web.json_response({"clients": clients, "events": events.all(), "uploads": uploads})

    async def mapcheck(self, request: web.Request) -> web.Response:
        """Prueft den zuletzt hochgeladenen Kartenblob (Format/Header)."""
        root = self.data_dir / "uploads"
        name = request.query.get("name") or str((self.dev.upload_root() / "9").relative_to(root))
        target = root / name
        if not target.is_file():
            candidates = (
                [p for p in root.rglob("*") if p.is_file() and not p.name.startswith("__")]
                if root.exists()
                else []
            )
            if not candidates:
                return web.json_response({"ok": False, "error": "keine Uploads vorhanden"})
            target = max(candidates, key=lambda p: p.stat().st_mtime)
            name = str(target.relative_to(root))

        result: dict[str, Any] = {
            "ok": False,
            "name": name,
            "size": target.stat().st_size,
        }
        try:
            data = target.read_bytes()
            text = data.decode("utf-8", "replace").strip()
            result["text_len"] = len(text)
            result["head"] = text[:60]
            key = None
            if "," in text:
                text, key = text.split(",", 1)
                result["embedded_key"] = True
            raw_b64 = text.replace("_", "/").replace("-", "+")
            while len(raw_b64) % 4:
                raw_b64 += "="
            raw = base64.b64decode(raw_b64, validate=False)
            result["decoded_len"] = len(raw)
            # Grenzen der gesammelten Fahrspur in mm (gleiche Koordinaten wie der Kartenkopf)
            pts = [(int(m.group(2)), int(m.group(3)), m.group(1)) for m in re.finditer(
                r"([MWSLl])(-?\d+),(-?\d+)", getattr(self.dev, "map_path", "") or "")]
            cur = (0, 0)
            xs, ys = [], []
            for kind, x, y in ((m[2], m[0], m[1]) for m in pts):
                cur = (cur[0] + x, cur[1] + y) if kind == "L" else (x, y)
                xs.append(cur[0]); ys.append(cur[1])
            if xs:
                result["path_mm"] = {"n": len(xs), "x": [min(xs), max(xs)], "y": [min(ys), max(ys)],
                                     "first": [xs[0], ys[0]], "last": [xs[-1], ys[-1]]}
            result["magic"] = raw[:4].hex()
            try:
                plain = zlib.decompress(raw)
                result["zlib"] = True
            except Exception:
                plain = raw
                result["zlib"] = False
            result["plain_len"] = len(plain)
            if result["zlib"] and len(plain) >= 27:
                result["map_id"] = int.from_bytes(plain[0:2], "little")
                result["frame_id"] = int.from_bytes(plain[2:4], "little")
                result["frame_type"] = plain[4]
                width = int.from_bytes(plain[19:21], "little")
                height = int.from_bytes(plain[21:23], "little")
                result["width"] = width
                result["height"] = height
                # Kopf-Geometrie zur Fehlersuche (Position, Ladestation, Raster, Ursprung; mm/Grad)
                result["header"] = {
                    k: int.from_bytes(plain[o:o + 2], "little", signed=True)
                    for k, o in (("robot_x", 5), ("robot_y", 7), ("robot_a", 9),
                                 ("charger_x", 11), ("charger_y", 13), ("charger_a", 15),
                                 ("grid", 17), ("left", 23), ("top", 25))
                }
                image_size = 27 + width * height
                result["image_size"] = image_size
                if len(plain) >= image_size:
                    try:
                        meta = json.loads(plain[image_size:].decode("utf-8"))
                        result["json_keys"] = sorted(meta.keys())
                        result["json_timestamp_ms"] = meta.get("timestamp_ms")
                        # Werte, an denen sich Multi-Map-Zustand erkennen laesst (keine Geometrie).
                        for key in ("curid", "completeFlag", "ris", "fsm", "multi_map_cnt"):
                            if key in meta:
                                result[f"json_{key}"] = meta[key]
                        # Kleine Skalare des JSON-Teils (Drehung, Winkel, Flags); Listen und Objekte bleiben aussen vor.
                        result["json_scalars"] = {
                            k: v for k, v in meta.items()
                            if isinstance(v, (int, float, bool)) or (isinstance(v, str) and len(v) <= 40 and k != "tr")
                        }
                    except Exception as exc:
                        result["json_error"] = str(exc)
                result["ok"] = True
            elif not result["zlib"]:
                result["error"] = (
                    "kein zlib-Header – Blob ist vermutlich verschlüsselt "
                    "oder keine Karte (Magic %s)" % result["magic"]
                )
        except Exception as exc:
            result["error"] = str(exc)
        return web.json_response(result)

    # ---------------------------------------------------------- Raum-Editor
    _decode_map_text = staticmethod(mapblob.decode_map_text)

    def _load_live_view(self, root):
        """Neuester Karten-Frame des Roboters aus Slot 0/1 (Live-Karte), auch wenn er nicht in Slot 9 steht.

        Nach einer Kartierung auf einer neuen Etage ist die Karte nur hier zu finden, bis der Roboter
        sie speichert. Nur I-Frames mit Pixelbereich; Slots 2 bis 6 (P-Frames) zaehlen nicht.
        """
        sig: list = [str(root)]
        for name in ("0", "1"):
            try:
                st = (root / name).stat()
                sig.append((name, st.st_mtime_ns, st.st_size))
            except OSError:
                sig.append((name, None))
        sig_t = tuple(sig)
        if sig_t == self._live_view_sig:
            return self._live_view_item
        best = None
        for name in ("0", "1"):
            path = root / name
            try:
                if not path.is_file():
                    continue
                decoded = self._decode_map_text(path.read_text(errors="replace"))
                if not decoded:
                    continue
                raw, width, height, info = decoded
                if width <= 0 or height <= 0 or raw[4] != ord("I"):
                    continue
                if info.get("fsm") == 1:
                    # Live-Frames nutzen die frame_map-Kodierung (Raum = id << 2); auf das Format der
                    # gespeicherten Karte zurueckrechnen, damit Bild und Raumboxen stimmen.
                    end = 27 + width * height
                    raw = bytes(raw[:27]) + from_frame_map(bytes(raw[27:end])) + bytes(raw[end:])
                item = {
                    "raw": raw, "width": width, "height": height, "info": info,
                    "map_id": int.from_bytes(raw[0:2], "little"),
                    "grid": int.from_bytes(raw[17:19], "little") or 50,
                    "origin": info.get("origin") or [
                        int.from_bytes(raw[23:25], "little", signed=True),
                        int.from_bytes(raw[25:27], "little", signed=True),
                    ],
                    "name": "live:" + name, "mtime": path.stat().st_mtime, "live": True,
                }
                if best is None or item["mtime"] > best["mtime"]:
                    best = item
            except Exception:
                continue
        self._live_view_sig, self._live_view_item = sig_t, best
        return best

    def _live_summary(self) -> dict:
        """Kurzinfo zur Live-Karte fuer die Kartenauswahl (ohne Kartendaten)."""
        m = self._load_map("live")
        if not m:
            return {"available": False}
        info = m.get("info") or {}
        try:
            curid = int(info.get("curid")) if info.get("curid") not in (None, "") else None
        except (TypeError, ValueError):
            curid = None
        return {"available": True, "curid": curid, "map_id": m["map_id"],
                "complete": info.get("completeFlag"), "width": m["width"], "height": m["height"]}

    def _resolve_view(self, requested: str | None) -> str:
        """``live`` oder ``saved``. ``auto``: Live-Karte nur, wenn die aktuelle Karte nicht in Slot 9 steht."""
        if requested == "saved" or not self._load_map("live"):
            return "saved"
        if requested == "live":
            return "live"
        try:
            text = (self.dev.upload_root() / "9").read_text(errors="replace")
        except OSError:
            return "saved"
        return "saved" if mapactions.current_is_saved(text) else "live"

    def _load_map(self, view: str = "saved"):
        root = upload_root(self.data_dir, self.dev.uid, self.dev.did)
        if view == "live":
            return self._load_live_view(root)
        sig: list = [str(root)]
        for name in ("9", "9.frame"):
            try:
                st = (root / name).stat()
                sig.append((name, st.st_mtime_ns, st.st_size))
            except OSError:
                sig.append((name, None))
        live = self.dev.props.get("6.1")
        if not any(e[1] for e in sig[1:]):
            sig.append(("live", live if isinstance(live, str) else ""))
        sig_t = tuple(sig)
        if sig_t == self._map_sig and self._map_item is not None:
            return self._map_item
        item = self._load_map_uncached(root)
        self._map_sig, self._map_item = sig_t, item
        return item

    def _decode_live(self, text: str):
        """Live-Frame decodieren; der letzte Frame wird zwischengespeichert."""
        if text != self._live_text:
            self._live_decoded = self._decode_map_text(text)
            self._live_text = text
        return self._live_decoded

    def _load_map_uncached(self, root):
        best = None
        for name in ("9", "9.frame"):
            path = root / name
            try:
                if not path.is_file():
                    continue
                decoded = self._decode_map_text(path.read_text(errors="replace"))
                if not decoded:
                    continue
                raw, width, height, info = decoded
                item = {
                    "raw": raw, "width": width, "height": height, "info": info,
                    "map_id": int.from_bytes(raw[0:2], "little"),
                    "grid": int.from_bytes(raw[17:19], "little") or 50,
                    "origin": info.get("origin") or [
                        int.from_bytes(raw[23:25], "little", signed=True),
                        int.from_bytes(raw[25:27], "little", signed=True),
                    ],
                    "name": name, "mtime": path.stat().st_mtime,
                }
                if best is None or item["mtime"] > best["mtime"]:
                    best = item
            except Exception:
                continue
        if best is None:
            live = self.dev.props.get("6.1")
            if isinstance(live, str) and live:
                decoded = self._decode_map_text(live)
                if decoded:
                    raw, width, height, info = decoded
                    best = {
                        "raw": raw, "width": width, "height": height, "info": info,
                        "map_id": int.from_bytes(raw[0:2], "little"),
                        "grid": int.from_bytes(raw[17:19], "little") or 50,
                        "origin": info.get("origin") or [0, 0],
                        "name": "live", "mtime": zlib.crc32(live.encode()),
                    }
        return best

    def _room_names(self) -> dict[str, str]:
        try:
            data = json.loads((self.data_dir / "room_names.json").read_text())
            return {str(k): str(v) for k, v in data.items()}
        except Exception:
            return {}

    def _save_room_name(self, room_id: int, name: str) -> None:
        names = self._room_names()
        names[str(room_id)] = name
        try:
            (self.data_dir / "room_names.json").write_text(json.dumps(names, ensure_ascii=False))
        except OSError:
            pass

    def _marker_info(self, info, map_id=None):
        """Kartenlisten-JSON; fehlt dort ``ai_obstacle``, wird es aus einem Frame ergaenzt.

        Annahme: Tasshack liest ``ai_obstacle`` aus dem Frame-JSON (Live-Karte). Reihenfolge:
        Frame Slot 0/1, Live-Frame (Property 6.1), dann archivierte Frames (Slot 0/1, die
        neuesten ``ARCHIVE_SCAN``). Es zaehlt der erste Frame mit nicht leerer Liste; ist die
        Karten-ID bekannt, muss sie mit der des Frames uebereinstimmen.
        """
        self._obstacle_source = "map" if info.get("ai_obstacle") else None
        if self._obstacle_source:
            return info
        found, source = None, None
        for slot, frame in self._frames(self.ALL_SLOTS):
            if frame.get("ai_obstacle"):
                found, source = frame["ai_obstacle"], f"frame_{slot}"
                break
        if not found:
            live = self.dev.props.get("6.1")
            dec = self._decode_live(live) if isinstance(live, str) and live else None
            if dec and dec[3].get("ai_obstacle") and (
                    map_id is None or int.from_bytes(dec[0][0:2], "little") == map_id):
                found, source = dec[3]["ai_obstacle"], "live"
        if not found:
            found, source = self._archived_obstacles(map_id)
        if found:
            try:
                obstacles.save(self.data_dir, map_id, found)
            except Exception:
                pass
        else:
            saved = obstacles.load(self.data_dir, map_id)
            if saved:
                found, source = saved["ai_obstacle"], f"saved@{saved.get('saved_at')}"
        self._obstacle_source = source
        return {**info, "ai_obstacle": found} if found else info

    ARCHIVE_SCAN = 20

    def _archived_obstacles(self, map_id):
        """Neueste archivierte Frame-Liste mit Hindernissen: (Liste, Quelle) oder (None, None)."""
        did = self.dev.did
        sig = []
        for slot in self.ALL_SLOTS:
            files = list_archive(self.data_dir, did, slot)[-self.ARCHIVE_SCAN:]
            sig.append((slot, tuple(f.name for f in files)))
        sig = (map_id, tuple(sig))
        if getattr(self, "_arch_sig", None) == sig:
            return self._arch_val
        best = (None, None, "")
        scanned = 0
        for slot, names in sig[1]:
            folder = self.data_dir / "map_archive" / str(did) / slot
            for name in reversed(names):
                scanned += 1
                try:
                    dec = self._decode_map_text((folder / name).read_text(errors="replace"))
                except Exception:
                    dec = None
                if not dec or not dec[3].get("ai_obstacle"):
                    continue
                if map_id is not None and int.from_bytes(dec[0][0:2], "little") != map_id:
                    continue
                if name > best[2]:
                    best = (dec[3]["ai_obstacle"], f"archive_{slot}/{name}", name)
                break
        self._arch_sig, self._arch_val = sig, (best[0], best[1])
        self._arch_scanned = scanned
        return self._arch_val

    ALL_SLOTS = tuple(str(i) for i in range(10)) + ("9.frame",)

    def _frames(self, slots=("0", "1")):
        """[(Slot, JSON-Teil)] der Frames in den Slots, neuester zuerst; fehlende Slots entfallen."""
        root = upload_root(self.data_dir, self.dev.uid, self.dev.did)
        cache = self.__dict__.setdefault("_frame_cache", {})
        found = []
        for name in slots:
            try:
                st = (root / name).stat()
            except OSError:
                continue
            key = (st.st_mtime_ns, st.st_size)
            hit = cache.get(name)
            if hit is None or hit[0] != key:
                value = {}
                try:
                    decoded = self._decode_map_text((root / name).read_text(errors="replace"))
                    if decoded and isinstance(decoded[3], dict):
                        value = decoded[3]
                except Exception:
                    value = {}
                hit = cache[name] = (key, value)
            found.append((st.st_mtime_ns, name, hit[1]))
        found.sort(key=lambda x: x[0], reverse=True)
        return [(n, v) for _t, n, v in found]

    def _frame_json(self):
        """JSON-Teil des neuesten Live-/Protokoll-Frames (Slot 0 oder 1); {} wenn keiner da ist."""
        frames = self._frames()
        return frames[0][1] if frames else {}

    @staticmethod
    def _shape(value):
        """Nur Typen und Laengen, keine Werte (fuer die Diagnose)."""
        if isinstance(value, list):
            first = value[0] if value else None
            if isinstance(first, list):
                first = {"type": "list", "len": len(first), "types": [type(v).__name__ for v in first][:12]}
            else:
                first = Web._shape(first) if value else None
            return {"type": "list", "len": len(value), "first": first}
        if isinstance(value, dict):
            return {"type": "dict", "len": len(value), "keys": sorted(map(str, value))[:12]}
        return {"type": type(value).__name__}

    def _cleanset(self):
        """cleanset aus dem neuesten Live-/Protokoll-Frame; None, wenn keiner da ist."""
        return self._frame_json().get("cleanset")

    def _room_list(self, m):
        raw, width, height = m["raw"], m["width"], m["height"]
        origin_x, origin_y = m["origin"][0], m["origin"][1]
        grid = m["grid"] or 50
        # Raumnamen gehoeren zur gespeicherten Karte; fuer die Live-Karte einer anderen Etage waeren sie falsch.
        names = {} if m.get("live") else self._room_names()
        img = raw[27:27 + width * height]
        bboxes = m.get("_bboxes")
        if bboxes is None:
            bboxes = m["_bboxes"] = room_bboxes(img, width, height)
        palette = ['#4c78a8', '#f58518', '#54a24b', '#b279a2', '#72b7b2', '#e45756', '#9d755d', '#bab0ac']
        try:
            attrs = roomattrs.room_attributes(m.get("info") or {}, self._cleanset())
        except Exception:
            attrs = {}
        hidden = set(mapactions.hidden_rooms(m.get("info")))
        rooms = []
        for rid, b in sorted(bboxes.items()):
            # Rohbild ist von unten nach oben gespeichert; die Integration
            # rendert mit y = height - 1 - raw_y. Fuer die Anzeige und die
            # Klickkoordinaten muessen wir genauso spiegeln.
            display_bbox = [b[0], height - 1 - b[3], b[2], height - 1 - b[1]]
            rooms.append({
                "id": rid,
                "attrs": attrs.get(rid) or {},
                "hidden": rid in hidden,
                "nei": mapactions.neighbor_ids(m.get("info"), rid),
                "name": names.get(str(rid)) or (attrs.get(rid) or {}).get("name") or f"Raum {rid}",
                "color": palette[(rid - 1) % len(palette)],
                "bbox": display_bbox,
                "center": [(display_bbox[0] + display_bbox[2]) / 2, (display_bbox[1] + display_bbox[3]) / 2],
                "map_bbox": [
                    origin_x + b[0] * grid, origin_y + b[1] * grid,
                    origin_x + b[2] * grid, origin_y + b[3] * grid,
                ],
            })
        return rooms

    def _map_png(self, m, show_hidden: bool = False) -> bytes:
        """Kartenbild; ausgeblendete Raeume (``delsr``) erscheinen darin als unbekannt."""
        hidden = [] if show_hidden else mapactions.hidden_rooms(m.get("info"))
        try:
            floors = floor_kinds(roomattrs.room_attributes(m.get("info") or {}))
        except Exception:
            floors = {}
        key = ("_png_all" if not hidden else "_png_" + ",".join(map(str, sorted(hidden)))) \
            + "|" + ",".join(f"{k}{v}" for k, v in sorted(floors.items()))
        cache = m.setdefault("_pngs", {})
        png = cache.get(key)
        if png is None:
            if len(cache) > 4:
                cache.clear()
            png = cache[key] = render_png(
                m["raw"][27:27 + m["width"] * m["height"]], m["width"], m["height"], hidden=hidden, floors=floors)
        return png

    def _saved_maps(self) -> dict:
        try:
            text = (self.dev.upload_root() / "9").read_text(errors="replace")
        except OSError:
            text = ""
        ids, curr = mapactions.saved_maps(text)
        return {"ids": ids, "current": curr, "items": mapactions.saved_map_infos(text)}

    async def rooms_page(self, request: web.Request) -> web.Response:
        return web.Response(text=ROOMS_PAGE, content_type="text/html")

    async def diag_page(self, request: web.Request) -> web.Response:
        return web.Response(text=DIAG_PAGE, content_type="text/html")

    def _robot_and_path(self, m):
        """Roboterposition (Kopf des letzten Live-Frames) und gefahrene Spur in Bildpixeln."""
        origin, grid, height = m["origin"], m["grid"] or 50, m["height"]
        live = self.dev.props.get("6.1")
        robot = robot_marker(mapblob.frame_robot(live) if isinstance(live, str) else None, origin, grid, height)
        raw_path = getattr(self.dev, "map_path", "")
        live = bool(m.get("live"))
        path = path_points(raw_path, origin, grid, height, swap_xy=live, width=m["width"], flip_x=live) \
            if isinstance(raw_path, str) else []
        return robot, path

    async def pathfit(self, request: web.Request) -> web.Response:
        """Diagnose: Trefferquote der gesammelten Fahrspur auf der Karte je Ausrichtung (nur lesend)."""
        view = "saved" if request.query.get("view") == "saved" else "live"
        m = await asyncio.to_thread(self._load_map, view)
        if not m:
            return web.json_response({"ok": False, "error": "keine Kartendaten gefunden"})
        raw_path = getattr(self.dev, "map_path", "") or ""
        fit = await asyncio.to_thread(
            path_fit, raw_path, m["raw"][27:27 + m["width"] * m["height"]], m["width"], m["height"],
            m["origin"], m["grid"] or 50)
        result = {
            "ok": True, "view": view, "map_id": m["map_id"], "width": m["width"], "height": m["height"],
            "origin": m["origin"], "grid": m["grid"], "path_chars": len(raw_path), "fit": fit}
        if request.query.get("shift"):
            # Verschiebung der Spur (Bildpixel) fuer die Ausrichtung der Live-Ansicht: Tausch und Spiegelung der Spalte
            result["shift"] = await asyncio.to_thread(
                path_shift, raw_path, m["raw"][27:27 + m["width"] * m["height"]], m["width"], m["height"],
                m["origin"], m["grid"] or 50, view == "live", view == "live")
        return web.json_response(result)

    async def robot_data(self, request: web.Request) -> web.Response:
        """Leichtgewichtig fuer schnelles Nachfuehren der Roboterposition waehrend der Reinigung."""
        view = await asyncio.to_thread(self._resolve_view, request.query.get("view"))
        m = await asyncio.to_thread(self._load_map, view)
        if not m:
            return web.json_response({"ok": False, "error": "keine Kartendaten gefunden"})
        robot, path = self._robot_and_path(m)
        return web.json_response({"ok": True, "map_id": m["map_id"], "robot": robot, "path": path})

    async def rooms_data(self, request: web.Request) -> web.Response:
        view = await asyncio.to_thread(self._resolve_view, request.query.get("view"))
        m = await asyncio.to_thread(self._load_map, view)
        if not m:
            return web.json_response({"ok": False, "error": "keine Kartendaten gefunden"})
        origin_x, origin_y = m["origin"][0], m["origin"][1]
        grid = m["grid"] or 50
        robot, path = self._robot_and_path(m)
        return web.json_response({
            "ok": True,
            "map_id": m["map_id"],
            "width": m["width"],
            "height": m["height"],
            "origin": m["origin"],
            "grid": m["grid"],
            "view": view,
            "live": await asyncio.to_thread(self._live_summary),
            "map_angle": None if m.get("live") else next(
                (x["angle"] for x in self._saved_maps()["items"] if x["id"] == m["map_id"]), None),
            "map_name": "" if m.get("live") else next(
                (x["name"] for x in self._saved_maps()["items"] if x["id"] == m["map_id"] and x["name"]), ""),
            "source": m["name"],
            "mtime": int(m["mtime"]),
            "rooms": self._room_list(m),
            "room_types": {str(k): v for k, v in roomattrs.SEGMENT_TYPES.items()},
            "maps": self._saved_maps(),
            "zones": m["info"].get("vw") or {},
            "robot": robot,
            "markers": map_markers(m["raw"], self._marker_info(m["info"], m.get("map_id")), m["origin"], m["grid"], m["height"]),
            "path": path,
            # Nur Schluesselnamen (keine Werte): zeigt, in welchem Teil welche Kartenfelder liegen.
            "json_keys": {"map": sorted(m["info"]), "frame": sorted(self._frame_json())},
            "obstacle_source": getattr(self, "_obstacle_source", None),
            "frame_shapes": {slot: {k: self._shape(v) for k, v in fr.items()
                                    if isinstance(v, (list, dict))} for slot, fr in self._frames()},
            # Slots (Datei im Upload-Ordner), in denen ``ai_obstacle`` vorkommt: nur Form.
            "obstacle_shape": {
                "map": self._shape(m["info"].get("ai_obstacle")),
                **{f"slot_{slot}": self._shape(fr.get("ai_obstacle"))
                   for slot, fr in self._frames(self.ALL_SLOTS) if "ai_obstacle" in fr},
            },
            "slots_present": [slot for slot, _fr in self._frames(self.ALL_SLOTS)],
        })

    # ------------------------------------------------------------ Raumlisten
    def _sc_wetness(self) -> dict[str, int] | None:
        return dict(WETNESS_VALUES) if self.dev.model in WETNESS_MODELS else None

    def _sc_modes(self) -> dict[str, int]:
        return mode_values(self.dev.model)

    def _sc_snapshot_path(self) -> Path:
        return self.data_dir / "shortcuts.json"

    def _sc_load_snapshot(self) -> list[dict]:
        try:
            data = json.loads(self._sc_snapshot_path().read_text())
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def _sc_save_snapshot(self, items: list[dict]) -> None:
        """Kopie fuer die Anzeige ohne Roboter; die Wahrheit bleibt der Roboter."""
        try:
            self._sc_snapshot_path().write_text(json.dumps(items, ensure_ascii=False))
        except OSError as exc:
            log.warning("Raumlisten-Kopie nicht gespeichert: %s", exc)

    async def _sc_call(self, cmd: str, params: dict | None = None) -> Any:
        return await self.dev.send("action", shortcuts.action_params(self.dev.did, cmd, params), timeout=15)

    async def _sc_read(self) -> list[dict]:
        """Liste und Details vom Roboter (GET_COMMANDS, GET_COMMAND_BY_ID)."""
        res = await self._sc_call("GET_COMMANDS")
        if isinstance(res, dict) and res.get("code") not in (0, None):
            raise RuntimeError(f"Roboter hat GET_COMMANDS abgelehnt (Code {res.get('code')})")
        value = shortcuts.out_value(res)
        if value is None:
            value = self.dev.props.get(f"{shortcuts.SIID}.{shortcuts.PROP_PIID}")
        items = shortcuts.parse_list(value)
        wet, modes = self._sc_wetness(), self._sc_modes()
        for item in items:
            try:
                det = await self._sc_call("GET_COMMAND_BY_ID", {"id": item["id"]})
                tasks = shortcuts.parse_tasks(shortcuts.out_value(det))
                view = shortcuts.tasks_to_rooms(tasks)
                item["rooms"] = shortcuts.rooms_to_ui(view, mode_values=modes, wetness=wet)
                item["stages"] = view["stages"]
                item["editable"] = view["editable"]
                item["extra"] = any(r["extra"] for r in item["rooms"])
            except Exception as exc:
                item.update(rooms=[], stages=0, editable=False, detail_error=str(exc))
        return items

    async def shortcuts_page(self, request: web.Request) -> web.Response:
        return web.Response(text=SHORTCUTS_PAGE, content_type="text/html")

    async def shortcuts_data(self, request: web.Request) -> web.Response:
        wet, modes = self._sc_wetness(), self._sc_modes()
        m = await asyncio.to_thread(self._load_map)
        rooms = [{"id": r["id"], "name": r["name"], "color": r["color"], "hidden": r["hidden"]} for r in self._room_list(m)] if m else []
        options = {
            "suction": list(shortcuts.SUCTION_LEVELS),
            "water": list(shortcuts.WATER_LEVELS),
            "modes": [k.lower() for k in modes],
            "wetness": bool(wet),
        }
        try:
            items = await self._sc_read()
            await asyncio.to_thread(self._sc_save_snapshot, items)
            return web.json_response({"ok": True, "items": items, "rooms": rooms, "options": options})
        except Exception as exc:
            log.warning("Raumlisten lesen fehlgeschlagen: %s", exc)
            cached = await asyncio.to_thread(self._sc_load_snapshot)
            return web.json_response({"ok": False, "error": str(exc), "cached": bool(cached), "items": cached,
                                      "rooms": rooms, "options": options})

    async def shortcuts_action(self, request: web.Request) -> web.Response:
        body = await request.json()
        action = str(body.get("action") or "")
        try:
            if action == "start":
                sid = shortcuts.check_id(body.get("id"))
                await self.dev.ensure_saved_map()
                result = await self.dev.send("action", shortcuts.start_params(self.dev.did, sid), timeout=20)
                events.add("shortcut_start", id=sid, result=result)
            elif action == "save":
                wet, modes = self._sc_wetness(), self._sc_modes()
                tasks = shortcuts.rooms_from_ui(body.get("rooms"), mode_values=modes, wetness=wet)
                name = shortcuts.clean_name(body.get("name"))
                map_id = self.dev.saved_map_id()
                if body.get("id") in (None, ""):
                    current = await self._sc_read()
                    sid = shortcuts.next_id(i["id"] for i in current)
                    params = shortcuts.edit_create(sid, name, tasks, map_id)
                    result = await self._sc_call("EDIT_COMMAND", params)
                else:
                    sid = shortcuts.check_id(body.get("id"))
                    current = await self._sc_read()
                    old = next((i for i in current if i["id"] == sid), None)
                    if old is None:
                        raise ValueError("Raumliste nicht mehr auf dem Roboter")
                    if not old.get("editable"):
                        raise ValueError("Dieser Kurzbefehl enthält Zonen oder mehrere Durchgänge und wird nicht überschrieben")
                    result = await self._sc_call("EDIT_COMMAND", shortcuts.edit_tasks(sid, tasks, map_id))
                    if shortcuts.result_ok(result) and old["name"] != name:
                        result = await self._sc_call("EDIT_COMMAND", shortcuts.edit_rename(sid, name))
                events.add("shortcut_save", id=sid, result=result)
            elif action == "rename":
                sid = shortcuts.check_id(body.get("id"))
                result = await self._sc_call("EDIT_COMMAND", shortcuts.edit_rename(sid, body.get("name")))
                events.add("shortcut_rename", id=sid, result=result)
            elif action == "delete":
                sid = shortcuts.check_id(body.get("id"))
                result = await self._sc_call("EDIT_COMMAND", shortcuts.edit_delete(sid))
                events.add("shortcut_delete", id=sid, result=result)
            else:
                raise ValueError("unbekannte Aktion")
            if action == "start":
                if isinstance(result, dict) and result.get("code") not in (0, None):
                    return web.json_response({"ok": False, "error": f"Roboter hat den Start abgelehnt (Code {result.get('code')})", "result": result})
            elif not shortcuts.result_ok(result):
                return web.json_response({"ok": False, "error": "Roboter hat die Änderung nicht bestätigt", "result": result})
            return web.json_response({"ok": True, "result": result})
        except Exception as exc:
            log.warning("Raumlisten-Aktion %s fehlgeschlagen: %s", action, exc)
            return web.json_response({"ok": False, "error": str(exc)})

    async def backups_page(self, request: web.Request) -> web.Response:
        return web.Response(text=BACKUPS_PAGE, content_type="text/html")

    async def backups_data(self, request: web.Request) -> web.Response:
        items = await asyncio.to_thread(backups.list_backups, self.data_dir, self.dev.did)
        return web.json_response(items)

    async def backup_image(self, request: web.Request) -> web.Response:
        q = request.query
        body = await asyncio.to_thread(
            backups.read_image, self.data_dir, self.dev.did,
            q.get("slot", ""), q.get("file", ""), q.get("member", ""),
        )
        if body is None:
            raise web.HTTPNotFound()
        return web.Response(body=body, content_type="image/png")

    async def map_png(self, request: web.Request) -> web.Response:
        view = await asyncio.to_thread(self._resolve_view, request.query.get("view"))
        m = await asyncio.to_thread(self._load_map, view)
        if not m:
            raise web.HTTPNotFound()
        show_hidden = request.query.get("hidden") == "1"
        body = await asyncio.to_thread(self._map_png, m, show_hidden)
        return web.Response(body=body, content_type="image/png")

    async def error_image(self, request: web.Request) -> web.Response:
        code = int(request.match_info["code"])
        if code not in ERROR_IMAGES:
            raise web.HTTPNotFound()
        body = await asyncio.to_thread((ERROR_IMAGE_DIR / f"{code}.png").read_bytes)
        return web.Response(body=body, content_type="image/png",
                            headers={"Cache-Control": "public, max-age=86400"})

    async def room_action(self, request: web.Request) -> web.Response:
        body = await request.json()
        action = str(body.get("action") or "")
        try:
            if action == "request_map":
                frame = str(body.get("frame") or '{"frame_type":"I"}')
                result = await self.dev.raw_action(6, 1, [{"piid": 2, "value": frame}])
                events.add("map_request", result=result)
                return web.json_response({"ok": True, "result": result})
            if action == "clear_path":
                # Nur lokal: verwirft die gesammelte Fahrspur der Cloud, sendet nichts an den Roboter.
                self.dev.clear_map_path()
                return web.json_response({"ok": True, "sent": False})
            if action == "fast_map":
                self.dev.clear_map_path()
                # START_CUSTOM mit Status 21 = Schnellkartierung
                result = await self.dev.raw_action(4, 1, [{"piid": 1, "value": 21}])
                events.add("fast_map", result=result)
                return web.json_response({"ok": True, "result": result})

            m = self._load_map()
            if not m:
                return web.json_response({"ok": False, "error": "keine Karte geladen"})
            map_id = int(body.get("map_id") or m["map_id"])

            if action == "clean":
                ids = [int(v) for v in (body.get("ids") or [])]
                if not ids:
                    raise ValueError("keine Räume ausgewählt")
                fan_value = self.dev.get("SUCTION_LEVEL")
                fan = int(fan_value if fan_value is not None else 2)
                water = int(self.dev.get("WATER_VOLUME") or 2)
                picked = body.get("times") if isinstance(body.get("times"), dict) else {}
                per_room = body.get("params") if isinstance(body.get("params"), dict) else {}
                cleanlist = []
                for rid in ids:
                    room_fan, room_water = fan, water
                    want = per_room.get(str(rid)) if isinstance(per_room.get(str(rid)), dict) else {}
                    # Saugstufe 0..3 und Feuchtigkeit 1..3 je Raum (Felder 3 und 4 der selects-Liste)
                    if want.get("suction") in shortcuts.SUCTION_LEVELS:
                        room_fan = shortcuts.SUCTION_LEVELS.index(want["suction"])
                    elif isinstance(want.get("suction"), int) and 0 <= want["suction"] <= 3:
                        room_fan = want["suction"]
                    if want.get("water") in shortcuts.WATER_LEVELS:
                        room_water = shortcuts.WATER_LEVELS.index(want["water"]) + 1
                    elif isinstance(want.get("wetness"), int) and 1 <= want["wetness"] <= 32:
                        room_water = {"low": 1, "medium": 2, "high": 3}[wetness_name(want["wetness"])]
                    cleanlist.append([rid, min(3, max(1, int(picked.get(str(rid)) or 1))), room_fan, room_water, 1])
                payload = {"selects": cleanlist}
                params = {
                    "did": self.dev.did,
                    "siid": 4,
                    "aiid": 1,
                    "in": [
                        {"piid": 1, "value": 18},  # SEGMENT_CLEANING
                        {"piid": 10, "value": json.dumps(payload, separators=(",", ":"))},
                    ],
                }
                log.info("Raumreinigung %s", payload)
                await self.dev.ensure_saved_map()
                result = await self.dev.send("action", params, timeout=20)
                events.add("room_clean", ids=ids, payload=events.payload(payload), result=result)
                if isinstance(result, dict) and result.get("code") not in (0, None):
                    return web.json_response({"ok": False, "error": str(result), "result": result})
                return web.json_response({"ok": True, "result": result})

            if action == "zone_clean":
                areas = []
                for area in (body.get("areas") or []):
                    coords = [int(round(float(v))) for v in area[:4]]
                    if len(coords) == 4:
                        areas.append(coords)
                if not areas:
                    raise ValueError("keine Reinigungszone ausgewählt")
                payload = {"areas": areas}
                params = {
                    "did": self.dev.did,
                    "siid": 4,
                    "aiid": 1,
                    "in": [
                        {"piid": 1, "value": 19},  # ZONE_CLEANING
                        {"piid": 10, "value": json.dumps(payload, separators=(",", ":"))},
                    ],
                }
                log.info("Zonenreinigung %s", payload)
                await self.dev.ensure_saved_map()
                result = await self.dev.send("action", params, timeout=20)
                events.add("zone_clean", areas=areas, payload=events.payload(payload), result=result)
                if isinstance(result, dict) and result.get("code") not in (0, None):
                    return web.json_response({"ok": False, "error": str(result), "result": result})
                return web.json_response({"ok": True, "result": result})

            if action == "backup_map":
                result = await self.dev.raw_action(6, 3, [{"piid": 4, "value": str(map_id)}])
                events.add("map_backup", map_id=map_id, result=result)
                return web.json_response({"ok": True, "result": result})

            if action == "rename":
                rid = int(body.get("id"))
                name = str(body.get("name") or "").strip()
                if not name:
                    raise ValueError("leerer Raumname")
                payload = {
                    "nsr": {str(rid): {
                        "name": base64.b64encode(name.encode("utf-8")).decode("ascii"),
                        "type": 0,
                        "index": 0,
                    }},
                    "mapid": map_id,
                }
            elif action == "hide_room":
                # delsr ersetzt auf dem Roboter die bisherige Liste: immer die ganze Liste senden.
                rid = int(body.get("id"))
                hide = bool(body.get("hidden"))
                current = mapactions.hidden_rooms(m.get("info"))
                payload = mapactions.build_map_payload(
                    "hide_rooms", ids=mapactions.update_hidden(current, rid, hide))
            elif action in ("select_map", "rename_map", "rotate_map"):
                # Karten-Edits auf der gewaehlten Karte; Kartenname/Winkel werden geprueft.
                payload = mapactions.build_map_payload(
                    action, map_id=map_id, name=body.get("name"), angle=body.get("angle"))
            elif action == "set_room_type":
                rid = int(body.get("id"))
                seg = (m.get("info") or {}).get("seg_inf")
                entry = seg.get(str(rid)) if isinstance(seg, dict) else None
                entry = entry if isinstance(entry, dict) else {}
                payload = mapactions.build_map_payload(
                    "set_room_type", id=rid, type=body.get("type"), index=entry.get("index"),
                    name=entry.get("name"), map_id=map_id)
            elif action == "set_floor":
                seg = (m.get("info") or {}).get("seg_inf")
                entry = seg.get(str(body.get("id"))) if isinstance(seg, dict) else None
                payload = mapactions.build_map_payload(
                    "set_floor", id=body.get("id"), material=body.get("material"),
                    direction=body.get("direction"), map_id=map_id,
                    old_material=(entry or {}).get("material") if isinstance(entry, dict) else None)
            elif action == "set_order":
                payload = mapactions.build_order(m.get("info"), body.get("ids"))
            elif action == "set_cleanset":
                # Raumwerte der Individuellen Reinigung (Tasshack set_cleanset: {"customeClean": [...]}).
                if self.dev.snapshot().get("ha_state") in ("cleaning", "returning"):
                    raise ValueError("Raumwerte lassen sich nicht während einer Reinigung ändern")
                rooms = body.get("rooms") if isinstance(body.get("rooms"), dict) else {}
                payload = mapactions.build_cleanset(self._cleanset(), rooms)
            elif action == "save_map":
                # hsm speichert die aktuell geladene Karte, nicht eine frei gewaehlte.
                # Optional ``map_id`` im Body (z. B. ID der neuen, noch ungespeicherten
                # Karte aus dem map_frame-Ereignis); Standard: ID der gespeicherten Karte.
                payload = mapactions.build_map_payload("save_map", map_id=map_id)
            elif action == "merge":
                ids = [int(v) for v in (body.get("ids") or [])]
                if len(ids) != 2:
                    raise ValueError("genau zwei Räume auswählen")
                payload = {"msr": ids, "mapid": map_id}
            elif action == "split":
                rid = int(body.get("id"))
                line = [int(round(float(v))) for v in (body.get("line") or [])]
                if len(line) != 4:
                    raise ValueError("Teilungslinie fehlt")
                payload = {"dsrid": line + [rid], "mapid": map_id}
            elif action == "zones":
                walls = [[int(round(float(v))) for v in wall[:4]] for wall in (body.get("walls") or [])]
                zones = [[int(round(float(v))) for v in zone[:4]] for zone in (body.get("zones") or [])]
                no_mops = [[int(round(float(v))) for v in zone[:4]] for zone in (body.get("no_mops") or [])]
                vw = {"line": walls, "rect": zones, "mop": no_mops}
                extras = body.get("extras") or {}
                if isinstance(extras, dict):
                    for key in ("nocpt", "addcpt"):
                        if isinstance(extras.get(key), list):
                            vw[key] = extras[key]
                payload = {"vw": vw}
            else:
                raise ValueError("unbekannte Aktion")
            params = {
                "did": self.dev.did,
                "siid": 6,
                "aiid": 2,
                "in": [{"piid": 4, "value": json.dumps(payload, separators=(",", ":"))}],
            }
            if body.get("dry_run"):
                # Vorschau: Nutzlast zeigen, nichts an den Roboter senden.
                return web.json_response({"ok": True, "dry_run": True, "sent": False, "params": params})
            log.info("Raum-Aktion %s: %s", action, payload)
            result = await self.dev.send("action", params, timeout=20)
            events.add("room_edit", action=action, map_id=map_id, payload=events.payload(payload), result=result)
            if isinstance(result, dict) and result.get("code") not in (0, None):
                return web.json_response({"ok": False, "error": str(result), "result": result})
            rejected = mapactions.rejection_message(result)
            if rejected:
                return web.json_response({"ok": False, "error": rejected, "result": result})
            if action == "rename":
                self._save_room_name(rid, name)
            return web.json_response({"ok": True, "result": result})
        except Exception as exc:
            log.warning("Raum-Aktion fehlgeschlagen: %s", exc)
            return web.json_response({"ok": False, "error": str(exc)})

    @staticmethod
    def _starts_mapping(method, params) -> bool:
        """START_CUSTOM (siid 4 / aiid 1) mit Modus 2 (Clean & Map) oder 21 (Schnellkartierung).

        Eine neue Kartierung beginnt mit einem neuen Koordinatensystem des Roboters; die alte
        Spur passt dann nicht mehr zur Karte und wird verworfen.
        """
        if str(method) != "action" or not isinstance(params, dict):
            return False
        if str(params.get("siid")) != "4" or str(params.get("aiid")) != "1":
            return False
        for item in params.get("in") or []:
            if isinstance(item, dict) and str(item.get("piid")) == "1" and str(item.get("value")) in ("2", "21"):
                return True
        return False

    async def command(self, request: web.Request) -> web.Response:
        body: dict[str, Any] = await request.json()
        try:
            if "action" in body:
                action = str(body["action"])
                res = await self.dev.action("charge" if action == "return_to_base" else action)
            elif "method" in body:
                params = body.get("params")
                if self._starts_mapping(body["method"], params):
                    self.dev.clear_map_path()
                res = await self.dev.send(str(body["method"]), params)
            elif "set" in body:
                prop = str(body["set"])
                value = body.get("value")
                res = await self.dev.set_named(prop, value)
            elif "get" in body:
                res = await self.dev.get_properties(list(body["get"]))
            else:
                return web.json_response({"ok": False, "error": "action|method|set|get fehlt"}, status=400)
            results = res if isinstance(res, list) else [res]
            failures = [r.get("code") for r in results if isinstance(r, dict) and r.get("code") not in (0, None)]
            if failures:
                return web.json_response({"ok": False, "error": f"Roboter hat den Befehl abgelehnt (Code {failures[0]})", "result": res})
            return web.json_response({"ok": True, "result": res})
        except Exception as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=500)

    async def upload(self, request: web.Request) -> web.Response:
        name = request.match_info["name"].replace("..", "_")
        target = self.data_dir / "uploads" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        size = 0
        with target.open("wb") as f:
            async for chunk in request.content.iter_chunked(65536):
                f.write(chunk)
                size += len(chunk)
        log.info("Upload gespeichert: %s (%d Bytes)", target, size)
        return web.Response(text="ok")
