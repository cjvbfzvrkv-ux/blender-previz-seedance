# Writing the Seedance 2.5 package

These notes summarize the public Seedance 2.5 prompt guide (BytePlus ModelArk docs) and what the
script does with it. Check your Seedance front end's own docs too; limits differ by plan.

## How references work

- References are numbered by upload order: the first video is Video 1, the first image Image 1.
  Interfaces write them as `[Video 1]` / `Image 1` or `@video1` / `@image1`.
- Give every reference one clear job in the prompt. Don't rely on labels drawn inside the images.
- Reference clips of about 5 to 10 seconds work best. Seedance 2.5 accepts many images (up to 30 on
  the full model, 10 on flash) and several videos (10 / 5).
- Aspect ratios from 0.4 to 2.5 are supported; keep the previz in the final shape.

## How the prompt is laid out

1. **Asset roles.** Video 1 is the previz: take camera, framing, timing and motion from it, and
   not its look. Each character image is mapped to a name and to its previz stand-in by color.
   The location image is the background.
2. **One-sentence summary.** Subject, place, event.
3. **Timed beats.** `0-3 seconds: ...` from the spec's `beats`.
4. **Camera line.** "Strictly follow the camera movement in Video 1", plus a short description.
   When the reference is accurate, the guide advises not to re-describe the move in detail, which
   can conflict with the video.
5. **Style, sound, what to keep consistent, what to avoid.**

## Fixing a bad generation

| Problem | Fix |
|---|---|
| Camera or timing doesn't match | Fix the previz, not the prompt. Re-render and regenerate. |
| Output looks blocky or flat | Keep the "do not copy its look" line, add a concrete style line, simplify the previz (fewer props). |
| Characters swapped or merged | More distinct previz colors; one image per character; name the colors in the mapping. |
| Face or outfit drifts | A cleaner reference photo: front-on, even light, plain background, whole outfit visible. |
| Background ignored | Mention the location image again in the summary; use a wider location photo. |
| Too much motion or extra people | Add them to `avoid`; check the previz has no stray props moving. |

Generating spends credits. Plan in the previz, generate once the stills look right.
