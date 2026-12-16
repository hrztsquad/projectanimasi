# Building the scene (shot.html)

Contents: 1 Anatomy · 2 Shot plan from the voice · 3 Sets and objects · 4 Light · 5 Effects · 6 Camera ·
7 Labels and captions · 8 Sound · 9 The check loop · 10 Speed

## 1. Anatomy

`shot.html` is one self-contained page: Three.js 0.170 from the CDN (served offline by render.mjs), a custom post
chain, a 2D overlay for captions, and three hooks the engine calls: `window.__info`, `window.__frame(i)`,
`window.__ready`. Everything on screen is a pure function of time `t`, so any frame renders on its own and the
render never drops frames.

Start from `templates/starter.html` (`scripts/new_project.py`). Its sections, top to bottom:

| section | keep / replace |
|---|---|
| CONFIG + helpers (sstep, easeIO, rng, fbm, pchip) | keep |
| VOICE: words.json -> `LINES`, `SEQ`, `WT/WE/LS/LE/WF`, `CFG.duration` from the voice | keep |
| RENDERER (HalfFloat, shadows updated per cut) | keep |
| TEXTURES: `woodTex`, `noiseTex`, painted canvases | keep the functions, write your own textures |
| MATERIALS `M` | replace with the video's palette |
| ROOM SET (walls, window, sun) | replace or adapt (keep the window + `SUN_DIR` + `BEAM_GLSL` if a window fits) |
| HERO | replace: the subject of the video |
| INSIDE SET | replace: the macro / inside world (or delete if the video never goes inside) |
| LIGHTS + FX: sun, hemi, dust, `Ribbon` | keep, add your own |
| SHOTS: `LIB`, `buildShots()` with `PLAN`, `camAt`, `focusDist` | rewrite `LIB` and `PLAN` |
| POST: air (sun shafts) -> DOF -> bloom -> ACES grade, grain, vignette | keep; add volumes to the air pass if needed |
| UPDATE `update(t)` | rewrite the animation part, keep the camera/set/light switching |
| CAPTIONS + TAGS | keep; set `TAGS` |
| INIT: env capture (CubeCamera -> PMREM, twice), SFX, music, hooks | keep; write SFX events |

The finished examples are the best reference for detail:
- `examples/microwave/shot.html` (30 s): kitchen, microwave with a full interior (magnetron with fins and magnets,
  transformer, capacitor, fan, waveguide, cavity, turntable, door mesh), instanced water molecules with +/- signs,
  field streaks, bouncing ray ribbons, steam that pools under the cavity roof, a hot-spot volume in the air pass,
  an emissive display canvas, current pulses along wires via an animated emissive texture.
- `examples/wifi/shot.html` (20 s): living room, router with a PCB inside, cable, phone; spherical wave shells done
  analytically in the air pass plus a surface sweep injected into materials (`onBeforeCompile`), a wave front timed with `pchip`.
Copy pieces from them freely (search for the part you need; both have the same skeleton as the starter).

## 2. Shot plan from the voice

After `voice_in.py`, read the line table it printed (or `build/words.json`). Plan:
- **One shot per line** as the base; split long lines (more than ~4 s) into two shots on a stressed word.
- **Cut a few frames before the word** that the new image illustrates: `{ at: WF('magnetron'), ...LIB.mag }`
  (WF finds a word, `at: [line, word]` also works). buildShots subtracts 0.12 s.
- Rhythm for explainers: shots of 1.8-4.5 s. The hook shot can hold 2.5-3 s; never hold one image more than ~5 s.
- Map words to events, not only shots: `const T_PULSE = WT(1, 4)` and animate from it (`sstep(T_PULSE - 0.2, T_PULSE + 0.3, t)`).
  If the voice is replaced, everything re-times.
- A shot list that tells the story with the sound off: object in its place -> the part that matters ->
  inside, the mechanism step by step -> the effect -> back out to the object for the payoff.

## 3. Sets and objects

- **Real sizes in metres**. Look up the real dimensions of the hero (a microwave cavity is about 31 x 21 x 33 cm,
  a waveguide 86 x 43 mm). Real proportions are a large part of what makes it read as real.
- Build with: `slabGeo(rrShape(...))` for anything flat with bevelled edges (tops, panels, doors),
  `boxUV` for walls and cabinets (textures keep their scale), `latheSmooth` for turned objects (vases, cups, knobs,
  bottles), `RoundedBoxGeometry` for housings, `TubeGeometry` along a `CatmullRomCurve3` for cables and pipes,
  `ExtrudeGeometry` with holes for grilles, `InstancedMesh` for anything repeated (molecules, screws, leaves, fins).
- **Bevel everything** a camera gets close to: sharp 90-degree CG edges are the first giveaway. 2-6 mm bevels.
- **Materials**: every surface gets colour + roughness variation + a little bump from the same procedural pattern
  (`woodTex`, `noiseTex`). Metals: metalness 1 and a roughness map. Plastics: roughness 0.3-0.6. Glass: thin
  transparent `MeshPhysicalMaterial` with `depthWrite: false`. Paint: slight noise. Nothing perfectly uniform.
- **Opened-up objects**: model the inside parts the script names (and a few it doesn't, for density): coils,
  boards with chips and solder dots, wires with insulation colours, screws, labels. Hide the outer shell or cut it
  (place the camera inside the casing) instead of making it transparent.
- **Set dressing** sells the place: a few props with clear purpose (kettle, plant, books, cables), never clutter
  in front of the hero. One wall of the room can be unfinished if the camera never sees it.
- **The inside / macro world**: a dark gradient background sphere (its own environment map via `pm.fromScene`),
  its own key + rim light, instanced subjects, depth of field with a very close focus. Make the scale jump obvious
  with a corner label ("SHOWN ABOUT 100 MILLION TIMES BIGGER").

## 4. Light

- **One motivated key**: low sun through a window (`SUN_DIR`, 4096 shadow map), or a practical lamp. Warm key
  (1.0, 0.86, 0.68), cool fill (hemisphere, 0.2-0.3). Sun intensity around 7 with exposure 1.
- **Environment from the set itself**: the CubeCamera capture in INIT (twice, so reflections see lit surfaces).
  Re-capture per set if you have several rooms. Inside closed objects lower `scene.environmentIntensity` (0.1-0.35).
- **Practical lights** for compartments the sun can't reach: a small `SpotLight` from where a vent or lamp would be,
  short range, plus emissive surfaces (glowing parts, displays, LEDs). Toggle lights per shot in `update`.
- **Exposure per shot** (`exp`): balance cuts between the bright room and dark interiors (0.9-1.35).
- **Glows**: emissive + bloom (threshold 3.0 on HDR values), never a flat sprite where a real light source should be.
- Shadows only re-render on a cut (`shadowMap.needsUpdate` in update): if something casting a shadow moves a lot
  inside a shot, set `renderer.shadowMap.needsUpdate = true` every frame for that shot.

## 5. Effects

- **Ribbon** (in the starter): glowing camera-facing strips through points `{p, a}`. Waves (a sine along the path),
  rays bouncing off walls (fold coordinates with a triangle wave), current, field lines, trajectories.
  `update(pts, camera, baseWidthMetres, minWidthPx)`.
- **Points with a ShaderMaterial**: dust in the sunbeam (starter), steam (microwave: rising, clamped under a ceiling,
  escaping when a door opens), sparks, bubbles. Size from `uProj / -mv.z` so they scale with distance.
- **Air pass volumes** (POST): anything volumetric is a ray march in the air shader using the depth buffer: sun
  shafts (starter), hot spots inside a box (microwave), expanding wave shells (Wi-Fi). Cheap and consistent with DOF.
- **Animated emissive textures**: current flowing in a wire = emissive map of dashes with `offset.x = -t * speed`.
- **Displays and labels in the world**: draw on a canvas each frame (`CanvasTexture`, `needsUpdate = true`).
- **Material injection** (`onBeforeCompile`): a wave front lighting up surfaces as it passes (Wi-Fi example).
- **Instanced molecules / particles**: one `InstancedMesh` per part, matrices set per frame from t.
- Signs and symbols floating in 3D (+, -, arrows): Sprites with a canvas glyph, `depthWrite: true, alphaTest: 0.25`.

## 6. Camera

- Every shot moves, slowly: push-in, slide, crane, orbit. One move per shot. Ease in/out across the shot (camAt does).
- Handheld drift (`shake` 0.002-0.004 m) at low frequency. A fast jitter ghosts when motion blur is on.
- **Depth of field directs attention**: focus on what the line names (`focus` point), pull focus on the key word
  (`focus: [[0, a], [0.55, b]]`). `K` 5-9 for close shots, 0.3-1 inside small objects (they are already tiny), `maxB` 16-22.
- Lenses: 30-38 degrees vertical FOV for room shots, 55-76 inside tight spaces (feels like a tiny camera inside).
- `near` clip: 0.002-0.005 inside small objects, 0.02 in rooms. Keep the camera inside walls and casings
  (check stills for clipped geometry and for the camera standing inside steam or a light).
- Motion blur `mb: 3` only for fast moves (it renders the frame 3 times).
- Debug a framing with `--query "cam=x,y,z,lx,ly,lz,fov"` on render.mjs (or `?cam=` in a preview).

## 7. Labels and captions

- Captions: word by word from words.json, current word in `CAP.hi` (warm amber by default), two rows max, bottom
  centre (16:9) or lower third (9:16). Keep them; change only colour/size if the look needs it.
- **TAGS** (corner labels): name the part when it first appears, in caps, two lines: what it is / one fact.
  Also use them to be honest about scale and speed: "SHOWN ABOUT 1 BILLION TIMES SLOWER".
  `TAGS.push({ lines: ['MAGNETRON', 'TURNS ELECTRICITY INTO 2.45 GHz MICROWAVES'], t0: shot.t0 + 0.4, t1: shot.t1 - 0.2 })`.

## 8. Sound

`window.__info.sfx` is a list of events `{ t, type, gain, dur? }` synthesised by `engine/audio.mjs`; `music`
is a generated bed. The voice is mixed on top, the bed ducks under it, the mix is mastered to -14 LUFS.

Useful types (gain is linear, typical 0.03-0.3): `whoosh` (dur; on cuts, 0.07 same set / 0.2 into another world),
`tick` (rhythm, bounces, each flip), `pop` (a label or sign appears), `ding`, `clunk` (door, latch), `hum` (dur;
machines running, mains hum), `zap` (dur; electricity), `blip`, `glitch`, `drip`, `splash`, `shower` (dur; sizzle,
spray), `wind` (dur, fadeOut; airflow), `roomtone` (dur; constant bed), `birds` (dur; sunny room), `fridge`, `drawer`,
`step`, `page`, `fire`, `crowd`, `sea`, `ocean`, `crickets` (night), `taiko`, `hit` (impact), `thud`, `snip`, `stamp`, `slam`.

Music: `{ style: 'cinematic', key: 'C'|'D'|'E'|'F'|'G'|'A'|'Bb', from, to, gain: 0.07-0.1, prog?, motif? }`.
`motif: [[time, semitone], ...]` places soft piano notes; land them on line starts or key events.
`prog` is a chord list in semitones (default minor, hopeful); a major progression suits light topics:
`[[-12, 0, 4, 7], [-15, -3, 0, 4], [-19, -7, -3, 0], [-17, -5, -1, 2]]`.

Sound design adds realism as much as the picture: every visible event that would make a noise gets one
(a door, a click, a spark), plus one constant bed per place.

## 9. The check loop (look before the long render)

You can't watch playback or hear audio: verify with stills, contact sheets and numbers.
1. **Stills of every shot** (middle of each, plus key moments), half size:
   `node <skill>/engine/render.mjs <P> --scale 0.5 --stills 1.2,4,7.5,... --tag a_` then
   `python <skill>/scripts/sheet.py <P> --tag a_` and open `build/sheet_a.jpg`.
   List what looks fake, empty, dark, blown out, clipped or confusing; fix; next tag (b_, c_, ...). 2-4 passes is normal.
2. **Draft render** at half size (about 4x faster): `node <skill>/engine/render.mjs <P> --scale 0.5`
   -> `build/video_draft.mp4`; `python <skill>/scripts/sheet.py <P> --video build/video_draft.mp4 --every 1`.
   Check motion: does every event happen on its word, does any shot sit still, do labels overlap captions?
3. **Full render** in the background: `node <skill>/engine/render.mjs <P>` -> `build/video.mp4`.
4. **Sound + mux**: `node <skill>/engine/audio.mjs <P>` -> `<P>/final.mp4`.
5. **Deliver**: `python <skill>/scripts/deliver.py <P>` (format, length, loudness, contact sheet, small copy).
To fix one shot after the full render: render that span with `--from a --to b --out fix.mp4` and splice by frame,
or simply re-render everything if it is short.

## 10. Speed

On a laptop GPU (AMD Vega 8 through Edge/ANGLE D3D11) a 1080p frame of these scenes takes 0.2-0.3 s:
30 s of video = 900 frames ≈ 3.5-4.5 minutes. Half-size drafts are about 4x faster. `mb: 3` shots cost 3x.
render.mjs prints the GPU; "SwiftShader" or "llvmpipe" means software rendering (10x slower): close other GPU-heavy
apps or set `R3D_BROWSER` to Chrome/Edge with GPU access.
