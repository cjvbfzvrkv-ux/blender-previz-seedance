# Shot spec reference

A shot spec is one JSON file that describes one continuous shot. Both scripts read it:
`previz.py` builds and renders it, `seedance_prompt.py` writes the Seedance package from it.

## Conventions

- Units: meters and seconds. Z is up. Ground is at z = 0.
- On the `street` preset the road runs along the Y axis, centered on x = 0, and is 9 m wide.
  Sidewalks are 0.3 m high, so people on them stand at z = 0.15.
- Actors are built facing +Y and turn to face their direction of travel (`face_motion`).
- "Behind" a subject means toward -Y in its own space; "right" is +X.

## Top level

| Field | Default | Meaning |
|---|---|---|
| `name` | `"shot"` | Used for the scene name `Previz_<name>` and file names. Letters, digits, underscores. |
| `fps` | 24 | Frames per second. |
| `duration` | 6 | Seconds. 5 to 10 works best as a Seedance reference. |
| `resolution` | `[1080, 1920]` | Width, height. 9:16 vertical by default. |
| `engine` | `"workbench"` | `workbench` (fast, flat), `eevee` (shadows), `cycles` (CPU-safe, slow). |
| `samples` | 16 | Render samples for EEVEE / Cycles. |
| `seed` | 7 | Changes the random building heights and tree positions. |
| `environment` | street | See below. |
| `actors` | `[]` | See below. |
| `camera` | static | See below. |
| `beats` | `[]` | `[{"t": [start, end], "text": "..."}]`, what happens when. Used for stills and the prompt. |
| `seedance` | none | Prompt package details. See below. |

## environment

| Field | Meaning |
|---|---|
| `preset` | `street`, `room`, `field` or `empty`. |
| `length` | Size of the set along Y (street, field, empty). Default 160. |
| `road_width`, `sidewalk_width`, `buildings` | Street options (`buildings: false` for an open road). |
| `room_size` | `[width, depth, height]` for `room`. |
| `trees` | Number of trees for `field`. |
| `ground_color`, `road_color`, `wall_color`, `sky_color` | RGB 0..1. |
| `sun_strength`, `sun_angle_deg` | Sun light for EEVEE / Cycles. |
| `props` | Extra boxes: `[{"id", "size": [x,y,z], "pos": [x,y,z_center], "color"}]`. |

## actors

Each actor:

| Field | Meaning |
|---|---|
| `id` | Name. The camera and the Seedance block refer to actors by id. |
| `type` | `humanoid`, `motorbike` (with a seated rider unless `"rider": false`), `car`, `box`. |
| `color` | Main RGB color. Keep subjects clearly different. |
| `path` | Waypoints `[{"t": seconds, "pos": [x,y,z], "ease": "linear|in|out|in_out"}]`. `ease` shapes the segment that ends at that waypoint. One waypoint = standing still. |
| `face_motion` | Default true: turn to face the direction of travel. |
| `yaw_deg` | Facing when standing still (0 = facing +Y). |
| `gait` | Humanoids: `auto` (from speed), `idle`, `walk`, `run`. |
| `scale` | Humanoid size multiplier (0.6 for a child). |
| `size` | Box size `[x, y, z]`. |
| `rider_color`, `skin_color`, `legs_color` | Extra colors. |
| `lean` | Motorbike lean into turns, multiplier (0 = none). |

Useful speeds: walk 1.4 m/s, jog 3 m/s, sprint 7 m/s, city traffic 10 to 15 m/s.

## camera

All modes take `lens` (mm, default 35), optional `lens_end` (animated zoom), `shake` (meters, try
0.02 to 0.06 for handheld) and `ease`.

| `mode` | Fields | What it does |
|---|---|---|
| `static` | `pos`, `look_at` | Locked-off camera. |
| `follow` | `target`, `offset` (default `[3.5,-6,1.6]`), `offset_end`, `relative`, `look_offset` | Moves with the target. With `relative: true` (default) the offset turns with the target, so `[0,-6,1.8]` stays behind it. `offset_end` blends to a new angle over the shot. |
| `chase` | same as follow, default offset `[0,-6,1.8]` | Straight behind. |
| `tracking` | same as follow, default offset `[6,0,1.2]` | Alongside, parallel to the subject. |
| `orbit` | `target`, `radius`, `height`, `start_deg`, `end_deg`, `relative` | Arcs around the target. 0 deg = behind, 90 = its right, -90 = its left, 180 = in front. |
| `dolly` / `crane` | `from`, `to`, `look_at` | Straight move between two points. |
| `keyframes` | `keys: [{"t", "pos", "look_at", "lens", "ease"}]` | Full control. |

`look_at` and `target` take an actor id (aims at about 60% of its height) or a point `[x, y, z]`.

## seedance

| Field | Meaning |
|---|---|
| `summary` | One sentence: subject, place, event, style. |
| `characters` | `[{"name", "image", "actor", "note"}]`. `actor` links the photo to a previz actor so the prompt can say "the orange motorbike in Video 1". |
| `location` | `{"image", "note"}` for the background photo. |
| `extra_images` | `[{"image", "role"}]`, for example a lighting or color reference. |
| `style` | Look and lighting. |
| `audio` | Sound to generate. |
| `keep` | What must stay consistent. |
| `avoid` | What to keep out. |

## Example

See `examples/motorbike-street.json` (follow camera swinging from behind to the side, like the
original workflow) and `examples/walk-and-talk-orbit.json` (two people, orbit camera).
