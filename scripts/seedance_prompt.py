#!/usr/bin/env python3
"""
seedance_prompt.py - turn a previz shot spec into a ready-to-paste Seedance 2.5
reference-to-video prompt, plus the upload order for the reference files.

Usage:
    python3 seedance_prompt.py shot.json [--video previz.mp4] [--out prompt.md]
                               [--ref-style brackets|at]

Plain Python 3 (no Blender needed). The prompt follows the structure in the
Seedance 2.5 prompt guide: asset roles first, a one-line summary, timestamped
beats, then style, sound and things to keep consistent.
"""

import argparse
import json
import math
import os
import sys

NAMED = {
    "black": (0.05, 0.05, 0.05), "dark grey": (0.25, 0.25, 0.25), "grey": (0.5, 0.5, 0.5),
    "white": (0.95, 0.95, 0.95), "red": (0.85, 0.15, 0.12), "orange": (0.9, 0.32, 0.08),
    "yellow": (0.95, 0.8, 0.12), "green": (0.2, 0.65, 0.3), "teal": (0.1, 0.6, 0.6),
    "blue": (0.15, 0.4, 0.85), "purple": (0.6, 0.3, 0.8), "pink": (0.95, 0.5, 0.7),
    "brown": (0.45, 0.28, 0.15),
}

TYPE_WORD = {"humanoid": "blocky figure", "motorbike": "motorbike", "car": "car", "box": "box"}


def color_name(rgb):
    rgb = tuple(rgb[:3])
    return min(NAMED, key=lambda k: sum((a - b) ** 2 for a, b in zip(NAMED[k], rgb)))


def ref(kind, n, style):
    return f"@{kind.lower()}{n}" if style == "at" else f"[{kind} {n}]"


def fmt_t(x):
    x = float(x)
    return str(int(x)) if x == int(x) else f"{x:.1f}"


def angle_word(deg):
    """Orbit angle -> words. 0 = behind the subject, +90 = its right, -90 = its left, 180 = in front."""
    d = ((float(deg) + 180) % 360) - 180
    if abs(d) <= 30:
        return "behind"
    if abs(d) >= 150:
        return "the front"
    side = "right" if d > 0 else "left"
    if abs(d) < 70:
        return f"behind-{side}"
    if abs(d) > 110:
        return f"front-{side}"
    return f"the {side} side"


def camera_phrase(cam):
    mode = cam.get("mode", "static")
    lens = cam.get("lens", 35)
    lens_word = "wide" if lens <= 28 else ("long" if lens >= 70 else "normal")
    if mode in ("follow", "chase", "tracking"):
        off = cam.get("offset", [0, -6, 1.6])
        side = "behind" if off[1] < -1 else ("ahead of" if off[1] > 1 else "beside")
        if mode == "tracking":
            side = "alongside"
        height = "low" if off[2] < 0.8 else ("high" if off[2] > 3 else "eye-level")
        txt = f"a {height} {mode} shot staying {side} the subject"
        if "offset_end" in cam:
            txt += ", swinging round to a new angle as the shot goes on"
    elif mode == "orbit":
        txt = (f"an arc around the subject, moving from {angle_word(cam.get('start_deg', -30))} "
               f"to {angle_word(cam.get('end_deg', 60))}")
    elif mode == "dolly":
        txt = "a smooth dolly move"
    elif mode == "crane":
        txt = "a crane move"
    elif mode == "keyframes":
        txt = "a planned camera move with several key positions"
    else:
        txt = "a locked-off static shot"
    if cam.get("shake"):
        txt += ", with slight handheld shake"
    if "lens_end" in cam:
        txt += f", zooming from {lens}mm to {cam['lens_end']}mm"
    else:
        txt += f", {lens_word} lens, about {lens}mm"
    return txt


def build_prompt(spec, video_name="previz.mp4", style="brackets"):
    sd = spec.get("seedance", {})
    actors = {a.get("id"): a for a in spec.get("actors", [])}
    v1 = ref("Video", 1, style)
    uploads = [("Video 1", video_name, "motion, camera and timing reference (the Blender previz)")]
    lines = []

    lines.append(f"{v1} is a rough 3D blockout of this shot. Use it only for the camera movement, "
                 f"framing, timing and the movement of each subject. Do not copy its blocky shapes, "
                 f"flat colors or untextured look.")

    img_n = 0
    for ch in sd.get("characters", []):
        img_n += 1
        r = ref("Image", img_n, style)
        uploads.append((f"Image {img_n}", ch.get("image", f"character{img_n}.png"), f"appearance of {ch.get('name')}"))
        where = ""
        a = actors.get(ch.get("actor"))
        if a:
            where = f" In {v1}, {ch.get('name')} is the {color_name(a.get('color', [0.5, 0.5, 0.5]))} " \
                    f"{TYPE_WORD.get(a.get('type'), 'shape')}."
        note = f" ({ch['note']})" if ch.get("note") else ""
        lines.append(f"{ch.get('name', 'The character').capitalize()}{note} must look exactly like {r}.{where}")

    loc = sd.get("location")
    if loc:
        img_n += 1
        r = ref("Image", img_n, style)
        uploads.append((f"Image {img_n}", loc.get("image", "location.png"), "location / background"))
        note = f", {loc['note']}" if loc.get("note") else ""
        lines.append(f"Use {r} as the location and background{note}.")

    for k, extra in enumerate(sd.get("extra_images", []), start=1):
        img_n += 1
        r = ref("Image", img_n, style)
        uploads.append((f"Image {img_n}", extra.get("image", f"extra{k}.png"), extra.get("role", "style reference")))
        lines.append(f"Refer to {r} for {extra.get('role', 'lighting and color')}.")

    summary = sd.get("summary")
    if summary:
        lines.append("")
        lines.append(summary)

    beats = spec.get("beats", [])
    if beats:
        lines.append("")
        for b in beats:
            t = b.get("t", [0, spec.get("duration", 5)])
            t0, t1 = (t if isinstance(t, list) else [t, t])
            lines.append(f"{fmt_t(t0)}-{fmt_t(t1)} seconds: {b['text']}")

    lines.append("")
    lines.append(f"Camera: strictly follow the camera movement and framing in {v1}: "
                 f"{camera_phrase(spec.get('camera', {}))}. Keep the sequence and timing the same as {v1}.")
    if sd.get("style"):
        lines.append(f"Style and lighting: {sd['style']}.")
    if sd.get("audio"):
        lines.append(f"Sound: {sd['audio']}.")
    keep = sd.get("keep", "keep every character's face, clothing and proportions consistent for the whole shot")
    lines.append(f"Keep consistent: {keep}.")
    if sd.get("avoid"):
        lines.append(f"Avoid: {sd['avoid']}.")

    w, h = spec.get("resolution", [1080, 1920])
    ratio = "9:16" if w < h else ("16:9" if w > h else "1:1")
    settings = {
        "duration_seconds": spec.get("duration", 5),
        "aspect_ratio": ratio,
        "reference_video": video_name,
        "images": [u[1] for u in uploads if u[0].startswith("Image")],
    }
    return "\n".join(lines).strip(), uploads, settings


def to_markdown(spec, prompt, uploads, settings):
    out = [f"# Seedance 2.5 package: {spec.get('name', 'shot')}", "",
           "## Upload in this order", "",
           "Seedance numbers references by upload order, so upload them exactly like this:", ""]
    for slot, fname, role in uploads:
        out.append(f"- **{slot}:** `{fname}`, {role}")
    out += ["", "## Settings", "",
            f"- Duration: {settings['duration_seconds']} s",
            f"- Aspect ratio: {settings['aspect_ratio']}",
            "", "## Prompt", "", "```text", prompt, "```", "",
            f"Prompt length: {len(prompt)} characters.", ""]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("spec")
    ap.add_argument("--video", default=None, help="file name of the rendered previz video")
    ap.add_argument("--out", default=None, help="write the package as markdown here")
    ap.add_argument("--json", default=None, help="also write upload order + settings as JSON")
    ap.add_argument("--ref-style", choices=["brackets", "at"], default="brackets",
                    help='"brackets" writes [Video 1]/[Image 1]; "at" writes @video1/@image1')
    a = ap.parse_args(argv)
    with open(a.spec, encoding="utf-8") as fh:
        spec = json.load(fh)
    video = a.video or f"{spec.get('name', 'previz')}.mp4"
    prompt, uploads, settings = build_prompt(spec, os.path.basename(video), a.ref_style)
    md = to_markdown(spec, prompt, uploads, settings)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(md)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump({"prompt": prompt, "uploads": [dict(slot=s, file=f, role=r) for s, f, r in uploads],
                       "settings": settings}, fh, indent=2)
    sys.stdout.write(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
