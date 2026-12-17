# Blender Previz → Seedance 2.5 (Claude skill)

Plan an AI video shot in Blender before you spend a single generation credit.

You describe the shot to Claude. Claude builds a rough 3D blockout of it in Blender, with blocky
stand-ins for your characters, a simple set and the exact camera move you want, and renders it as
a short reference video. That video goes into **Seedance 2.5** as the motion and camera
reference, while your photos decide what the characters and the location look like. Claude also
writes the Seedance prompt and tells you what order to upload the files in.

![Previz preview](docs/previz-preview.gif)

## Why

Text prompts leave the camera, framing and timing up to the model, and every miss costs credits.
A previz pins those down for free: you check stills, change the camera, check again, and only
generate once it's right.

## What's inside

```
blender-previz-seedance/
├── SKILL.md                    # the skill Claude follows
├── scripts/
│   ├── previz.py               # builds + animates + renders the blockout (Blender / bpy)
│   └── seedance_prompt.py      # writes the Seedance 2.5 package (plain Python 3)
├── references/
│   ├── setup.md                # install Blender + Blender MCP for Claude
│   ├── shot-spec.md            # every field of the shot spec
│   └── seedance.md             # how the prompt is built, fixes for bad generations
├── examples/
│   ├── motorbike-street.json   # follow cam swinging from behind to the side
│   └── walk-and-talk-orbit.json
└── docs/previz-preview.gif
```

## Install the skill

**Claude Code** (personal skill):

```bash
git clone https://github.com/<your-username>/blender-previz-seedance.git ~/.claude/skills/blender-previz-seedance
```

Or for one project only, clone it into `<project>/.claude/skills/blender-previz-seedance`.

**Claude apps (claude.ai / Desktop):** zip the `blender-previz-seedance` folder (with `SKILL.md`
at its top level) and upload it where you manage skills in Claude's settings.

## Set up Blender

1. Install [Blender](https://www.blender.org/download/) (4.2+; tested on 5.3).
2. For the live workflow, connect Claude to Blender with
   [Blender MCP](https://github.com/ahujasid/blender-mcp):
   ```bash
   claude mcp add blender uvx mcp-for-blender      # Claude Code
   uvx mcp-for-blender install-addon               # then enable "MCP for Blender" in Blender
   ```
   Full steps for Claude Desktop and Claude Code are in [`references/setup.md`](references/setup.md).

No MCP? The scripts also run headless with the Blender app or the `bpy` Python package.

## Use it

Ask Claude something like:

> Make a previz for Seedance: my character rides a motorbike down a city street, camera low behind
> the back wheel, then swings round to the side as he passes a pedestrian. 6 seconds, vertical.
> I've got a photo of the rider and one of the street.

Claude will write a shot spec, build it in Blender, show you stills, render the reference video,
and hand you a Seedance package like this:

```text
[Video 1] is a rough 3D blockout of this shot. Use it only for the camera movement, framing,
timing and the movement of each subject. Do not copy its blocky shapes, flat colors or
untextured look.
The rider (...) must look exactly like [Image 1]. In [Video 1], the rider is the orange motorbike.
Use [Image 2] as the location and background, ...
0-3 seconds: ...
3-6 seconds: ...
Camera: strictly follow the camera movement and framing in [Video 1]: ...
```

### Run the scripts yourself

```bash
# build + stills + video (Blender app)
blender -b -P scripts/previz.py -- examples/motorbike-street.json out/moto.mp4 --stills out/stills

# same with the bpy package
pip install bpy
python scripts/previz.py examples/motorbike-street.json out/moto.mp4 --stills out/stills

# Seedance package
python3 scripts/seedance_prompt.py examples/motorbike-street.json --video moto.mp4 --out out/seedance.md
```

Inside a live Blender session (through Blender MCP or Blender's own Python console):

```python
import sys, importlib
sys.path.insert(0, "/path/to/blender-previz-seedance/scripts")
import previz; importlib.reload(previz)
spec = previz.load_spec("/path/to/shot.json")
previz.build(spec)                        # new scene "Previz_<name>", your other scenes untouched
previz.render_stills(spec, "/path/to/stills")
previz.render_video(spec, "/path/to/shot.mp4")
```

## Safety

Blender MCP lets Claude run Python inside Blender. Save your work before a session, keep the
add-on on localhost, and read [`references/setup.md`](references/setup.md) for details.
Generating in Seedance spends your credits; the skill leaves that step to you.

## Credits

- Workflow idea: [Victor C (@aisavvy)](https://www.tiktok.com/@aisavvy), who showed connecting
  Blender to Claude to make a video reference for Seedance 2.5.
- [Blender MCP](https://github.com/ahujasid/blender-mcp) by Siddharth Ahuja.
- Seedance 2.5 by ByteDance Seed.

This project isn't affiliated with Blender, Anthropic, ByteDance or the people above.

## License

MIT, see [LICENSE](LICENSE).
