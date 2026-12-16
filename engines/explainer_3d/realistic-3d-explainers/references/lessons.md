# Lessons (things that broke, and the fix)

## Black or blank frames
- **pow() of a negative number is NaN on Windows (ANGLE / Direct3D)**, and one NaN pixel spreads through bloom
  until the whole frame is black. Write `pow(max(x, 0.0), y)` or `x * x`. The air pass clamps colour to 0..200 as a
  safety net; keep that clamp.
- **`Vector3.copy(color)` gives NaN** (a Color has r, g, b, not x, y, z). Use `.set(c.r, c.g, c.b)`.
- `localToWorld` / `mw()` before the parent's matrices exist returns wrong positions: call
  `group.updateMatrixWorld(true)` right after building a group whose points you use later.
- A startup error kills the module script; render.mjs stops at once and prints the stack. Read it, fix, rerun.
- Redeclaring a `const` (two `T_MESH`) is a startup error too: name time constants `T_..._W` or similar.

## Things blurred away or vanishing
- **Glows and sprites must write depth** (`depthWrite: true`) or the DOF pass treats them as the far wall behind
  them and blurs them out. Ribbons write depth and set zero width where alpha is 0 (otherwise invisible quads leave a
  dark dashed line in the DOF). Symbol sprites: `depthWrite: true, alphaTest: 0.25`.
- Thin things inside other things (pulses inside a wire tube) are hidden: put the effect on the surface instead
  (an animated emissive texture).

## Looks fake
- Uniform materials, sharp edges, objects floating 1 mm off the table, perfect symmetry: add roughness/bump noise,
  bevels, contact (lower by the bevel, add a soft contact shadow), slight random rotations.
- Effects that look like cartoons: lower the saturation, add a soft core + wide faint halo, let them obey the
  geometry (rays bounce off real walls, steam pools under real ceilings).
- A painted texture that accidentally looks like something else (a cream swirl that read as a map): look at the
  close-up still and redraw it.
- Too many identical particles: vary size (`0.4 + 1.2 * r * r`), fewer of them, depth of field.

## Light and exposure
- A camera standing inside steam or right next to a light washes the frame out: move the camera, lower the
  effect for that shot, drop `exp`.
- Interiors of closed objects lit by the room environment look grey and flat: lower `environmentIntensity` and add a
  practical light where a real one would be.
- Shadows are only re-rendered on cuts (`autoUpdate = false`): moving shadow casters need `needsUpdate` per frame.

## Motion and timing
- Handheld jitter at high frequency + motion blur = ghosting. Keep shake slow (0.4-0.6 Hz noise).
- A timing curve that is too slow mid-shot (a wave that hasn't reached the phone when the voice says "catches"):
  add keys to its `pchip` so the event lands on the word.
- A periodic signal that changes phase abruptly reads as a kink: fade each segment with an envelope.
- Something the voice names must be on screen while it is said, not 0.3 s before the cut. Check with stills at the word times.

## Tooling
- PowerShell: a helper named `R` collides with the built-in `r` alias (Invoke-History). Use Verb-Noun names.
  A replace loop over `@(@(old, new))` with a single pair flattens to two strings and replaces characters: use the
  Edit tool for file edits.
- Files over ~30 MB can't be sent to a phone: deliver.py makes `final_small.mp4`.
- In your own Node helper scripts outside `engine/`, `import puppeteer from 'puppeteer-core'` can fail to resolve: load it with `createRequire('<skill>/engine/package.json')('puppeteer-core')` instead.
- Playwright's WebKit renders WebGL in software (~1.3 s/frame even for simple scenes); render.mjs uses Edge/Chrome
  with `--use-angle=d3d11`, which uses the GPU (0.2-0.3 s/frame).
