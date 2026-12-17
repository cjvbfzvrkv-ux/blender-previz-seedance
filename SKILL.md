---
name: blender-previz-seedance
description: Plan an AI video shot in Blender before spending generation credits. Claude builds a blocky 3D "previz" (blockout animation) of the shot in Blender, through Blender MCP or headless, renders it as a reference video, then writes a Seedance 2.5 reference-to-video package (upload order, prompt, settings) that pairs the previz with character and location images. Use this whenever someone wants to control camera movement, framing or action in Seedance (or a similar reference-to-video model), mentions Blender + Claude for AI video, asks for a "video reference", "motion reference", "blockout", "previz" or "animatic" for an AI clip, or wants to plan a shot before generating, even if they don't say "previz".
---

# Blender previz to Seedance 2.5

AI video models guess the camera and the action from words, and every miss costs credits. This
skill moves those decisions into Blender, where they're free: you describe the shot, Claude builds
a rough 3D blockout with simple blocky stand-ins, you approve the camera and timing from stills,
then the rendered blockout goes into Seedance 2.5 as the motion reference while photos supply how
the characters and the place look.

The pipeline, in order:

1. Check the setup (Blender, and Blender MCP if they want to watch it build live).
2. Turn the idea into a shot spec (JSON).
3. Build the previz in Blender from the spec.
4. Check framing with stills, adjust, repeat until they're happy.
5. Render the reference video.
6. Write the Seedance package: upload order, prompt, settings.
7. After they generate, compare the result with the previz and fix the shot at the right layer.

Paths below are relative to this skill's folder. `scripts/previz.py` runs inside Blender (it needs
`bpy`); `scripts/seedance_prompt.py` is plain Python 3.

## 1. Setup

There are two ways to drive Blender. Pick by what's available:

- **Live, through Blender MCP (the way the original workflow does it).** Use this when Blender
  MCP tools such as `execute_blender_code` and `get_scene_info` are in your tool list. Call
  `get_scene_info` first to confirm Blender answers. The user sees the scene appear in Blender,
  which is half the fun and lets them nudge things by hand.
- **Headless.** Use this when there's no MCP connection but you can run commands: either the
  Blender app (`blender -b -P scripts/previz.py -- ...`) or the `bpy` package
  (`pip install bpy`, needs the Python version that `bpy` release targets).

If neither works, walk them through `references/setup.md` (install Blender, install and connect
Blender MCP for Claude Desktop or Claude Code). Don't push past setup by guessing; a previz you
can't render is no use.

## 2. Write the shot spec

Get these from the user, and only ask about what's missing. Sensible defaults are fine for the rest
and you can say which ones you picked:

- **Who or what moves:** people, a motorbike, a car, a box-shaped prop. Each gets its own flat color.
- **Where:** street, room, field or empty ground (presets), plus any key props.
- **The action, beat by beat:** what happens from second 0 to the end.
- **The camera:** follow / chase / tracking / orbit / dolly / crane / static, or explicit keyframes;
  lens; how close; any shake.
- **Length and shape:** 5 to 10 seconds works best as a Seedance reference; 9:16 (1080x1920) for
  TikTok, Reels and Shorts unless they say otherwise. Match the aspect ratio of the final video.
- **Their reference images:** character photos and a location photo, if they have them.

Read `references/shot-spec.md` for every field, the coordinate conventions and camera modes.
Start from the closest file in `examples/` rather than from scratch. Save the spec next to the
user's project (for example `previz/<shot-name>/shot.json`) so it can be re-run and tweaked.

A few things make a previz read well as a reference, which is the whole point:

- Distinct, saturated colors per subject against a neutral world, so the model can tell who is who.
- Proportions close to the real subjects (a child is smaller, a car is car-sized). Use `scale`.
- One continuous shot per reference. Cuts belong in separate clips.
- Motion that's physically plausible at real-world speeds (a sprint is about 7 m/s, city riding
  10 to 15 m/s). The script derives walk vs run from speed.

## 3. Build it in Blender

**Through MCP**, send this with `execute_blender_code` (fill in the absolute paths):

```python
import sys, importlib
sys.path.insert(0, r"<skill folder>/scripts")
import previz; importlib.reload(previz)
spec = previz.load_spec(r"<project>/previz/<shot>/shot.json")
previz.build(spec)
print(previz.describe(spec))
```

`build()` creates a new scene called `Previz_<name>` and switches the window to it. It never
touches the user's other scenes, and running it again replaces only that previz scene. It still runs
Python in their Blender, so if they have unsaved work open, suggest they save first.

If the shot needs something the spec can't express (a special prop, a doorway, stairs), add it
with a small extra `execute_blender_code` call into the same scene using simple primitives and flat
colors. Keep it a blockout: detail, textures and lighting are Seedance's job, and extra detail in
the previz tends to leak into the result.

**Headless**:

```bash
python scripts/previz.py shot.json --stills stills/            # bpy package
blender -b -P scripts/previz.py -- shot.json --stills stills/  # Blender app
```

## 4. Check framing before rendering

Render stills at the start, the middle, the end and each beat:

```python
paths = previz.render_stills(spec, r"<project>/previz/<shot>/stills")
```

Look at them (open the PNGs, or use the MCP `look` tool if it's available) and check: is each
subject in frame and readable, does the camera do what the beats say, is anything clipping through
the ground or a wall, is the subject too small. Show the user the stills (or a side-by-side) and
fix the spec rather than hand-editing keyframes, so the spec stays the source of truth. Two or
three rounds is normal; this is the cheap place to iterate.

## 5. Render the reference video

```python
previz.render_video(spec, r"<project>/previz/<shot>/<shot>.mp4")
```

or `python scripts/previz.py shot.json out.mp4`. The default engine is Workbench (flat shading,
fast on any GPU). Use `"engine": "eevee"` if they want sun shadows and depth, or `"cycles"` on a
machine with no GPU (slow but always works). Confirm the file exists and its length matches the
spec before moving on.

## 6. Write the Seedance package

Fill the spec's `seedance` block (characters mapped to actor ids, location, style, sound, things
to avoid), then:

```bash
python3 scripts/seedance_prompt.py shot.json --video <shot>.mp4 --out seedance.md
```

This writes the upload order, the duration and aspect ratio, and the prompt. Seedance numbers
references by upload order, so the order in the file is the order they must upload. Use
`--ref-style at` if their Seedance front end writes references as `@video1` / `@image1`
instead of `[Video 1]` / `[Image 1]`.

Read the prompt back before handing it over and tighten anything vague. `references/seedance.md`
explains why the prompt is shaped this way and lists fixes for common failures.

Generating costs the user money or credits, so leave the actual generation to them unless they
ask you to run it with a connected tool; in that case tell them the price first and wait for
their yes.

## 7. Review the result

When they share the Seedance output, compare it with the previz beat by beat and fix the problem
where it lives:

- Camera or timing wrong: fix the previz, re-render, regenerate. Don't fight it in the prompt.
- Wrong person or look: better character image (clear, front-on, plain background) or a clearer
  mapping line.
- Blocky or untextured look leaking in: strengthen the "do not copy its look" line, and simplify
  the previz (fewer props, flatter colors).
- Subjects swapped: make their previz colors more different and name the colors in the mapping.

## Files

- `scripts/previz.py`: builds, animates, renders the previz from a spec (Blender / `bpy`).
- `scripts/seedance_prompt.py`: writes the Seedance 2.5 package from the same spec.
- `references/setup.md`: installing Blender and Blender MCP for Claude Desktop and Claude Code.
- `references/shot-spec.md`: every spec field, conventions, camera modes, examples.
- `references/seedance.md`: how the prompt is built and how to fix bad generations.
- `examples/`: ready specs (motorbike chase on a street, two people walking with an orbit).
