// Procedural sound design + music bed, then the final mix with the voiceover.
// usage: node audio.mjs <projectDir>      (needs build/info.json from render.mjs and build/voice.mp3 from voice_in.py / free_voice.py)
// writes build/sfx.wav, build/mix.wav and muxes <projectDir>/final.mp4 if build/video.mp4 exists.
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';

const proj = path.resolve(process.argv[2] || '.');
const build = path.join(proj, 'build');
const info = JSON.parse(fs.readFileSync(path.join(build, 'info.json'), 'utf8'));
const SR = 44100, N = Math.ceil(info.duration * SR) + SR;
const L = new Float32Array(N), R = new Float32Array(N);

// ---------- tiny DSP toolkit ----------
let seed = 12345; const rnd = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296) * 2 - 1;
const add = (i, v, pan = 0) => { if (i < 0 || i >= N) return; L[i] += v * Math.min(1, 1 - pan); R[i] += v * Math.min(1, 1 + pan); };
class SVF { // state-variable filter (lp/bp/hp)
  constructor() { this.lp = 0; this.bp = 0; }
  run(x, fc, q = 0.7) { const f = 2 * Math.sin(Math.PI * Math.min(fc, SR / 6) / SR); const hp = x - this.lp - this.bp / q; this.bp += f * hp; this.lp += f * this.bp; return { lp: this.lp, bp: this.bp, hp }; }
}
const env = (t, a, d) => (t < 0 ? 0 : t < a ? t / a : Math.exp(-(t - a) / d));
const s2i = t => Math.round(t * SR);

const synth = {
  wind(e) { // gusty band-passed noise
    const f = new SVF(), f2 = new SVF(); const n = s2i(e.dur);
    for (let i = 0; i < n; i++) { const t = i / SR; const gust = 0.55 + 0.45 * Math.sin(t * 1.3) * Math.sin(t * 0.47 + 1);
      const fade = Math.min(1, t / 0.3) * (t > e.dur - (e.fadeOut || 0.5) ? (e.dur - t) / (e.fadeOut || 0.5) : 1);
      const x = rnd(); const v = f.run(x, 380 + 500 * gust, 0.9).bp * 0.9 + f2.run(x, 1600 + 900 * gust, 2).bp * 0.25;
      add(s2i(e.t) + i, v * gust * fade * e.gain, Math.sin(t * 0.7) * 0.4); }
  },
  shower(e) { // running shower: dense hiss + spatter on tiles, slow wobble
    const f = new SVF(), f2 = new SVF(); const n = s2i(e.dur);
    for (let i = 0; i < n; i++) { const t = i / SR; const w = 0.85 + 0.15 * Math.sin(t * 2.1) * Math.sin(t * 0.7 + 2); const x = rnd();
      const fade = Math.min(1, t / 0.15, (e.dur - t) / 0.15); const sp = rnd() > 0.995 ? rnd() * 2 : 0;
      const v = f.run(x, 2600 + 900 * w, 0.8).bp * 0.7 + f2.run(x + sp, 700, 0.9).bp * 0.35;
      add(s2i(e.t) + i, v * w * fade * e.gain, Math.sin(t * 0.5) * 0.25); }
  },
  sea(e) { // lapping water; gets quieter and slower once calm
    const f = new SVF(), f2 = new SVF(); const n = s2i(e.dur);
    for (let i = 0; i < n; i++) { const t = i / SR; const calm = e.calmAt && t > e.calmAt ? Math.max(0.25, 1 - (t - e.calmAt) * 0.8) : 1;
      const rate = calm > 0.5 ? 0.55 : 0.3; const lap = Math.pow(0.5 + 0.5 * Math.sin(t * Math.PI * 2 * rate), 3);
      const x = rnd(); const v = f.run(x, 500 + 700 * lap, 0.6).lp * 0.8 + f2.run(x, 3000, 1.2).bp * 0.08 * lap;
      add(s2i(e.t) + i, v * (0.3 + 0.7 * lap) * calm * e.gain * Math.min(1, t / 0.2), Math.sin(t * 0.3) * 0.3); }
  },
  creak(e) { // wooden creak: buzzy pulse train with wandering pitch through a resonant band
    const f = new SVF(); const n = s2i(0.75); let ph = 0;
    for (let i = 0; i < n; i++) { const t = i / SR; const fr = 70 + 60 * Math.sin(t * 7) + 20 * rnd(); ph += fr / SR; const pulse = (ph % 1) < 0.08 ? 1 : 0;
      const v = f.run(pulse, 900 + 300 * Math.sin(t * 5), 6).bp; add(s2i(e.t) + i, v * Math.sin(Math.PI * t / 0.75) * e.gain * 1.4, -0.3); }
  },
  whoosh(e) { const f = new SVF(); const n = s2i(e.dur || 0.6);
    for (let i = 0; i < n; i++) { const u = i / n; const fc = 300 + 3500 * Math.sin(Math.PI * u) ** 2; const v = f.run(rnd(), fc, 1.4).bp;
      add(s2i(e.t) + i, v * Math.sin(Math.PI * u) ** 1.5 * e.gain * 1.6, -0.8 + 1.6 * u); } },
  slide(e) { // descending slide whistle: the wind dying
    const n = s2i(e.dur || 0.8); let ph = 0;
    for (let i = 0; i < n; i++) { const u = i / n; const fr = 950 * Math.pow(0.28, u) * (1 + 0.01 * Math.sin(i / SR * 38)); ph += fr / SR;
      add(s2i(e.t) + i, Math.sin(2 * Math.PI * ph) * env(i / SR, 0.03, 0.6) * (1 - u * 0.5) * e.gain); } },
  fly(e) { const n = s2i(e.dur); let ph = 0;
    for (let i = 0; i < n; i++) { const t = i / SR; const fr = 210 + 25 * Math.sin(t * 13) + 15 * Math.sin(t * 31); ph += fr / SR;
      const saw = 2 * (ph % 1) - 1; const am = 0.6 + 0.4 * Math.sin(t * 90); const fade = Math.min(1, t / 0.08, (e.dur - t) / 0.1);
      add(s2i(e.t) + i, saw * am * fade * e.gain * 0.5, Math.sin(t * 2.3) * 0.9); } },
  tick(e) { const n = s2i(0.03); for (let i = 0; i < n; i++) { const t = i / SR; add(s2i(e.t) + i, (rnd() * 0.5 + Math.sin(t * 2 * Math.PI * 2400)) * Math.exp(-t / 0.004) * e.gain, 0.2); } },
  ding(e) { const n = s2i(1.2); const parts = [[1, 1], [2.76, 0.4], [5.4, 0.2], [8.9, 0.1]];
    for (let i = 0; i < n; i++) { const t = i / SR; let v = 0; parts.forEach(([m, a]) => (v += a * Math.sin(2 * Math.PI * 1320 * m * t) * Math.exp(-t * (1.5 + m)))); add(s2i(e.t) + i, v * e.gain * 0.5); } },
  drip(e) { // plink: fast upward pitch glide + tiny splash
    const n = s2i(0.35); let ph = 0;
    for (let i = 0; i < n; i++) { const t = i / SR; const fr = 700 + 1500 * (1 - Math.exp(-t / 0.012)); ph += fr / SR;
      const v = Math.sin(2 * Math.PI * ph) * Math.exp(-t / 0.05) + rnd() * 0.15 * Math.exp(-t / 0.01);
      add(s2i(e.t) + i, v * e.gain, 0.15); add(s2i(e.t + 0.07) + i, v * e.gain * 0.25, -0.2); } },
  scratch(e) { // record scratch: music stops
    const f = new SVF(); const n = s2i(0.32);
    for (let i = 0; i < n; i++) { const u = i / n; const fc = u < 0.45 ? 600 + 2600 * (u / 0.45) : 3200 - 2800 * ((u - 0.45) / 0.55);
      const v = f.run(rnd(), fc, 3).bp; add(s2i(e.t) + i, v * Math.sin(Math.PI * u) * e.gain * 2.2); } },
  hit(e) { // punch-in boom + whoosh tail
    const n = s2i(0.9); let ph = 0; const f = new SVF();
    for (let i = 0; i < n; i++) { const t = i / SR; ph += (110 * Math.exp(-t / 0.08) + 42) / SR;
      const v = Math.sin(2 * Math.PI * ph) * env(t, 0.004, 0.22) + f.run(rnd(), 1800 * Math.exp(-t / 0.1) + 200, 0.8).lp * env(t, 0.002, 0.08) * 0.8;
      add(s2i(e.t) + i, v * e.gain); } },
  pop(e) { const n = s2i(0.09); let ph = 0; for (let i = 0; i < n; i++) { const t = i / SR; ph += (700 - 3500 * t) / SR; add(s2i(e.t) + i, Math.sin(2 * Math.PI * ph) * Math.exp(-t / 0.03) * e.gain); } },
  ocean(e) { // open-sea swell: deep rumble + rolling wash, stereo decorrelated
    const fl = [new SVF(), new SVF()], fm = [new SVF(), new SVF()]; const n = s2i(e.dur);
    for (let i = 0; i < n; i++) { const t = i / SR; const sw = 0.55 + 0.45 * Math.sin(t * 0.9) * Math.sin(t * 0.37 + 1.2); const fade = Math.min(1, t / 0.4, (e.dur - t) / 0.5);
      for (let c = 0; c < 2; c++) { const x = rnd(); const v = fl[c].run(x, 180 + 120 * sw, 0.7).lp * 1.6 + fm[c].run(x, 700 + 900 * sw, 0.9).bp * 0.35 * sw;
        (c ? R : L)[s2i(e.t) + i] += v * sw * fade * e.gain; } } },
  windsea(e) { const f = [new SVF(), new SVF()]; const n = s2i(e.dur);
    for (let i = 0; i < n; i++) { const t = i / SR; const g = 0.6 + 0.4 * Math.sin(t * 0.5 + 2); const fade = Math.min(1, t / 0.5, (e.dur - t) / 0.5);
      for (let c = 0; c < 2; c++) (c ? R : L)[s2i(e.t) + i] += f[c].run(rnd(), 900 + 600 * g + c * 120, 1.4).bp * g * fade * e.gain; } },
  flag(e) { const f = new SVF(); const n = s2i(e.dur);
    for (let i = 0; i < n; i++) { const t = i / SR; const am = Math.pow(0.5 + 0.5 * Math.sin(t * 2 * Math.PI * (9 + 2 * Math.sin(t * 0.8))), 3); const fade = Math.min(1, t / 0.5, (e.dur - t) / 0.5);
      add(s2i(e.t) + i, f.run(rnd(), 2400, 1.2).bp * am * fade * e.gain, 0.3); } },
  splash(e) { // dolphin entering the water: hit + bubbly tail + droplets
    const f = new SVF(), f2 = new SVF(); const n = s2i(1.1); let ph = 0;
    for (let i = 0; i < n; i++) { const t = i / SR; ph += (95 * Math.exp(-t / 0.05) + 40) / SR;
      const body = f.run(rnd(), 1800 * Math.exp(-t / 0.25) + 300, 0.7).lp * env(t, 0.006, 0.18);
      const bub = Math.sin(2 * Math.PI * (600 + 900 * Math.random()) * t) * (Math.random() < 0.002 ? 1 : 0) * Math.exp(-t / 0.4);
      const drops = f2.run(rnd(), 4000, 2).bp * env(t - 0.15, 0.02, 0.35) * 0.5;
      add(s2i(e.t) + i, (body * 1.8 + Math.sin(2 * Math.PI * ph) * env(t, 0.004, 0.08) * 0.6 + bub * 0.3 + drops) * e.gain, -0.25); } },
  wash(e) { const f = new SVF(); const n = s2i(1.4);
    for (let i = 0; i < n; i++) { const u = i / n; add(s2i(e.t) + i, f.run(rnd(), 500 + 1800 * Math.sin(Math.PI * u), 0.8).bp * Math.pow(Math.sin(Math.PI * u), 1.5) * e.gain * 1.6, 0.35); } },
  crickets(e) { // night field: several crickets chirping in pulse trains, panned around
    const n = s2i(e.dur); const bugs = [[4300, 0.0, -0.7], [4800, 0.37, 0.5], [3900, 0.71, 0.1], [5200, 0.19, -0.2]];
    for (let i = 0; i < n; i++) { const t = i / SR; const fade = Math.min(1, t / 0.5, (e.dur - t) / 0.4);
      bugs.forEach(([f, ph, pan], k) => { const cyc = (t * (1.6 + k * 0.17) + ph) % 1; const on = cyc < 0.22 ? Math.pow(Math.sin(cyc / 0.22 * Math.PI), 2) * (Math.sin(2 * Math.PI * 34 * t) > 0 ? 1 : 0.15) : 0;
        add(s2i(e.t) + i, Math.sin(2 * Math.PI * f * t) * on * fade * e.gain * 0.25, pan); }); } },
  fire(e) { // crackling campfire: rumble bed + random pops and snaps
    const f = new SVF(), f2 = new SVF(); const n = s2i(e.dur); let pop = 0, popF = 2000;
    for (let i = 0; i < n; i++) { const t = i / SR; const fade = Math.min(1, t / 0.3, (e.dur - t) / 0.4);
      if (Math.random() < 0.0009) { pop = 1; popF = 1200 + Math.random() * 3500; }
      pop *= 0.9965; const bed = f.run(rnd(), 380, 0.7).lp * 0.8; const crack = f2.run(rnd() * pop, popF, 3).bp * 3.0;
      add(s2i(e.t) + i, (bed + crack) * fade * e.gain, 0.15); } },
  roll(e) { // heavy iron ball rolling on dirt/boards: gritty rumble that slows down
    const f = new SVF(), f2 = new SVF(); const n = s2i(e.dur);
    for (let i = 0; i < n; i++) { const t = i / SR; const sp = Math.pow(1 - t / e.dur, 1.5); const grit = f2.run(rnd() * (Math.random() < 0.02 ? 3 : 0.4), 1600 + 1200 * sp, 1.5).bp;
      const rum = f.run(rnd(), 120 + 160 * sp, 0.8).lp * (0.6 + 0.4 * Math.sin(t * 2 * Math.PI * (3 + 6 * sp)));
      add(s2i(e.t) + i, (rum * 1.8 + grit * 0.6) * sp * Math.min(1, t / 0.05) * e.gain, 0.0); } },
  taiko(e) { // big war drum: pitched body + skin slap + room
    const n = s2i(2.0); let ph = 0; const f = new SVF();
    for (let i = 0; i < n; i++) { const t = i / SR; ph += (78 * Math.exp(-t / 0.18) + 52) / SR;
      const v = Math.sin(2 * Math.PI * ph) * env(t, 0.003, 0.45) + f.run(rnd(), 900, 0.8).lp * env(t, 0.001, 0.05) * 0.8;
      add(s2i(e.t) + i, v * e.gain, 0); add(s2i(e.t + 0.09) + i, v * e.gain * 0.25, -0.5); add(s2i(e.t + 0.15) + i, v * e.gain * 0.18, 0.5); } },
  clunk(e) { // iron on wood
    const n = s2i(0.4); let ph = 0, ph2 = 0;
    for (let i = 0; i < n; i++) { const t = i / SR; ph += 165 / SR; ph2 += 610 / SR;
      add(s2i(e.t) + i, (Math.sin(2 * Math.PI * ph) * env(t, 0.002, 0.09) + Math.sin(2 * Math.PI * ph2) * env(t, 0.001, 0.03) * 0.5 + rnd() * env(t, 0.0005, 0.006) * 0.6) * e.gain, 0.1); } },
  cloth(e) { const f = new SVF(); const n = s2i(0.6);
    for (let i = 0; i < n; i++) { const u = i / n; const am = Math.pow(Math.sin(Math.PI * u), 2) * (0.6 + 0.4 * Math.sin(u * 40)); add(s2i(e.t) + i, f.run(rnd(), 2800, 0.9).bp * am * e.gain * 1.2, -0.3); } },
  hum(e) { // big electrical machines: 60 Hz hum with harmonics + rotor whir
    const n = s2i(e.dur); let p = 0;
    for (let i = 0; i < n; i++) { const t = i / SR; p += (60 + 0.5 * Math.sin(t * 0.7)) / SR; const v = Math.sin(2 * Math.PI * p) * 0.5 + Math.sin(4 * Math.PI * p) * 0.3 + Math.sin(6 * Math.PI * p) * 0.15 + Math.sin(2 * Math.PI * 410 * t) * 0.05 * (0.6 + 0.4 * Math.sin(t * 9));
      add(s2i(e.t) + i, v * Math.min(1, t / 0.3, (e.dur - t) / 0.3) * e.gain * 0.6); } },
  crowd(e) { // crowd murmur / cheer: many band-passed noise voices with swelling envelopes
    const fs = [new SVF(), new SVF(), new SVF()]; const n = s2i(e.dur);
    for (let i = 0; i < n; i++) { const t = i / SR; const sw = 0.6 + 0.4 * Math.sin(t * 1.3) * Math.sin(t * 0.7 + 1); const fade = Math.min(1, t / 0.25, (e.dur - t) / 0.6); let v = 0;
      fs.forEach((f, k) => { v += f.run(rnd(), [450, 900, 1700][k] * (1 + 0.15 * Math.sin(t * (3 + k))), 1.5).bp * [1, 0.7, 0.35][k]; });
      add(s2i(e.t) + i, v * sw * fade * e.gain * 1.2, Math.sin(t * 0.4) * 0.3); } },
  zap(e) { // electric arcs: crackling bursts with a buzzing carrier
    const f = new SVF(); const n = s2i(e.dur); let burst = 0;
    for (let i = 0; i < n; i++) { const t = i / SR; if (Math.random() < 0.0012) burst = 1; burst *= 0.9993; const buzz = Math.sign(Math.sin(2 * Math.PI * 120 * t)) * 0.3;
      add(s2i(e.t) + i, (f.run(rnd(), 2500 + 2000 * burst, 1.2).bp * 2 * burst + buzz * burst * 0.4) * Math.min(1, t / 0.05, (e.dur - t) / 0.2) * e.gain, Math.sin(t * 3) * 0.5); } },
  coo(e) { // pigeons cooing: low warbling "hoo-oo" calls
    const n = s2i(e.dur); let ph = 0; const r = Math.random;
    for (let c = 0; c < Math.max(1, Math.floor(e.dur / 0.9)); c++) { const st = s2i(e.t + c * 0.85 + r() * 0.2), len = s2i(0.55); ph = 0;
      for (let i = 0; i < len; i++) { const u = i / len; const f0 = 380 + 90 * Math.sin(Math.PI * u) - 60 * u + 25 * Math.sin(u * 40); ph += f0 / SR; const v = (Math.sin(2 * Math.PI * ph) + 0.3 * Math.sin(4 * Math.PI * ph)) * Math.sin(Math.PI * u) * (0.7 + 0.3 * Math.sin(u * 60));
        add(st + i, v * e.gain * 0.4, (c % 2 ? 0.3 : -0.3)); } } },
  thud(e) { const n = s2i(0.35); let ph = 0; for (let i = 0; i < n; i++) { const t = i / SR; ph += (85 * Math.exp(-t / 0.1) + 38) / SR; add(s2i(e.t) + i, Math.sin(2 * Math.PI * ph) * env(t, 0.003, 0.12) * e.gain); } },
  // ---- added for "the doorway effect": interiors, props, a 2006 video game ----
  step(e) { // footstep on a wooden/tiled floor: soft heel thump + short scuff
    const f = new SVF(), f2 = new SVF(); const n = s2i(0.16); let ph = 0; const pan = rnd() * 0.15;
    for (let i = 0; i < n; i++) { const t = i / SR; ph += (95 + 40 * Math.exp(-t / 0.01)) / SR; const thump = Math.sin(2 * Math.PI * ph) * env(t, 0.002, 0.03);
      const scuff = f.run(rnd(), 1400, 0.7).bp * env(t - 0.012, 0.004, 0.04) * 0.6 + f2.run(rnd(), 4200, 1).bp * env(t, 0.001, 0.012) * 0.3; add(s2i(e.t) + i, (thump * 0.9 + scuff) * e.gain, pan); } },
  clap(e) { // film clapperboard: two hard wooden sticks slapping (double transient) + a short woody ring
    const f = new SVF(), f2 = new SVF(); const n = s2i(0.35);
    for (let i = 0; i < n; i++) { const t = i / SR; const hit = env(t, 0.0005, 0.012) + 0.6 * env(t - 0.006, 0.0005, 0.01); const n1 = f.run(rnd(), 2600, 0.6).bp * hit * 2.2;
      const body = Math.sin(2 * Math.PI * 520 * t) * env(t, 0.001, 0.05) * 0.35 + Math.sin(2 * Math.PI * 1180 * t) * env(t, 0.001, 0.03) * 0.2; const room = f2.run(rnd(), 900, 0.5).bp * env(t - 0.02, 0.01, 0.12) * 0.15;
      add(s2i(e.t) + i, (n1 + body + room) * e.gain, 0.1); } },
  snip(e) { // scissors: two quick metallic clicks + a shearing hiss
    const f = new SVF(); const n = s2i(0.18); const click = tt => (tt < 0 ? 0 : (Math.sin(2 * Math.PI * 3200 * tt) * 0.6 + Math.sin(2 * Math.PI * 5100 * tt) * 0.4) * env(tt, 0.0005, 0.012));
    for (let i = 0; i < n; i++) { const t = i / SR; add(s2i(e.t) + i, (click(t) + click(t - 0.07) * 0.8 + f.run(rnd(), 6000, 1.5).bp * env(t - 0.01, 0.01, 0.05) * 0.5) * e.gain, -0.1); } },
  blip(e) { // video-game UI blip: two-step square chirp
    const n = s2i(0.12); let ph = 0; for (let i = 0; i < n; i++) { const t = i / SR; ph += (t < 0.05 ? 880 : 1320) / SR; add(s2i(e.t) + i, ((ph % 1) < 0.5 ? 1 : -1) * env(t, 0.002, 0.05) * e.gain * 0.35, 0); } },
  glitch(e) { // digital glitch: stuttered sample-and-hold noise + falling square
    const n = s2i(0.4); let ph = 0, hold = 0, hv = 0;
    for (let i = 0; i < n; i++) { const t = i / SR; if (hold-- <= 0) { hold = 30 + Math.floor(Math.abs(rnd()) * 400); hv = rnd(); } ph += (1600 * Math.pow(0.15, t / 0.4)) / SR; const gate = Math.sin(t * 2 * Math.PI * 23) > -0.2 ? 1 : 0;
      add(s2i(e.t) + i, (hv * 0.7 + ((ph % 1) < 0.5 ? 0.3 : -0.3)) * gate * env(t, 0.003, 0.2) * e.gain, Math.sin(t * 40) * 0.5); } },
  page(e) { // a big page turning: rustle that swells, then a soft flap
    const f = new SVF(), f2 = new SVF(); const n = s2i(0.75);
    for (let i = 0; i < n; i++) { const u = i / n, t = i / SR; const am = Math.pow(Math.sin(Math.PI * u), 1.5) * (0.6 + 0.4 * Math.sin(t * 60 + Math.sin(t * 13) * 3)); const flap = f2.run(rnd(), 500, 0.7).lp * env(t - 0.55, 0.005, 0.06);
      add(s2i(e.t) + i, (f.run(rnd(), 3500, 0.9).bp * am * 0.9 + flap * 1.4) * e.gain, 0.2); } },
  stamp(e) { // rubber stamp on a desk: hollow wooden thunk + paper slap
    const f = new SVF(); const n = s2i(0.3); let ph = 0;
    for (let i = 0; i < n; i++) { const t = i / SR; ph += (140 * Math.exp(-t / 0.04) + 70) / SR; add(s2i(e.t) + i, (Math.sin(2 * Math.PI * ph) * env(t, 0.002, 0.07) + f.run(rnd(), 1800, 0.8).bp * env(t, 0.001, 0.015) * 1.2) * e.gain, 0); } },
  drawer(e) { // metal filing drawer rolling out on ball bearings
    const f = new SVF(), f2 = new SVF(); const n = s2i(e.dur || 0.4);
    for (let i = 0; i < n; i++) { const u = i / n, t = i / SR; const roll = f.run(rnd(), 700 + 500 * u, 1.2).bp * (0.6 + 0.4 * Math.sin(t * 2 * Math.PI * 38)); const rat = f2.run(Math.abs(rnd()) > 0.992 ? 3 : 0, 2600, 4).bp;
      add(s2i(e.t) + i, (roll * 0.8 + rat * 0.5) * Math.sin(Math.PI * u) * e.gain, 0.3); } },
  slam(e) { // drawer slam: metallic clang (inharmonic partials) + thud
    const n = s2i(0.9); let ph = 0; const parts = [[240, 1, 0.25], [557, 0.6, 0.18], [963, 0.45, 0.12], [1480, 0.3, 0.08], [2210, 0.2, 0.05]];
    for (let i = 0; i < n; i++) { const t = i / SR; ph += (70 * Math.exp(-t / 0.05) + 45) / SR; let v = Math.sin(2 * Math.PI * ph) * env(t, 0.002, 0.08) * 0.9; parts.forEach(([fr, a, d]) => (v += a * Math.sin(2 * Math.PI * fr * t) * env(t, 0.001, d) * 0.35)); v += rnd() * env(t, 0.0005, 0.008) * 0.8;
      add(s2i(e.t) + i, v * e.gain, 0.35); } },
  fridge(e) { // fridge door: rubber-seal unstick, then the compressor hum while it stands open
    const f = new SVF(); const n = s2i(e.dur); let p = 0;
    for (let i = 0; i < n; i++) { const t = i / SR; p += 50 / SR; const seal = f.run(rnd(), 380, 0.8).lp * env(t, 0.004, 0.06) * 1.5; const hum = (Math.sin(2 * Math.PI * p) * 0.5 + Math.sin(4 * Math.PI * p) * 0.3 + Math.sin(2 * Math.PI * 300 * t) * 0.04) * Math.min(1, t / 0.4, (e.dur - t) / 0.3) * 0.35;
      add(s2i(e.t) + i, (seal + hum) * e.gain, 0.4); } },
  birds(e) { // daytime birdsong outside the window: random chirps and trills, panned
    const fade = t => Math.max(0, Math.min(1, t / 0.3, (e.dur - t) / 0.3)); let s = 7 + Math.floor(e.t * 1000);
    const r = () => ((s = (s * 1103515245 + 12345) >>> 0) / 4294967296);
    for (let k = 0; k < e.dur * 1.6; k++) { const st = r() * e.dur, pan = (r() - 0.5) * 1.4, f0 = 2800 + r() * 2600, notes = 1 + Math.floor(r() * 4); let ph = 0;
      for (let q = 0; q < notes; q++) { const t0 = st + q * (0.09 + r() * 0.05), len = s2i(0.05 + r() * 0.06), s0 = s2i(e.t + t0);
        for (let i = 0; i < len; i++) { const u = i / len; ph += f0 * (1 + 0.25 * Math.sin(Math.PI * u) * (q % 2 ? -1 : 1)) / SR; add(s0 + i, Math.sin(2 * Math.PI * ph) * Math.sin(Math.PI * u) * e.gain * 0.25 * fade(t0), pan); } } } },
  roomtone(e) { // a big wooden archive: warm low air + a little hiss
    const f = new SVF(), f2 = new SVF(); const n = s2i(e.dur);
    for (let i = 0; i < n; i++) { const t = i / SR; add(s2i(e.t) + i, (f.run(rnd(), 180, 0.6).lp * 0.8 + f2.run(rnd(), 900, 0.5).bp * 0.08) * Math.min(1, t / 0.3, (e.dur - t) / 0.3) * e.gain, Math.sin(t * 0.3) * 0.2); } },
  gamebed(e) { // 2006 virtual-world ambience: soft synth pad + low pulse
    const n = s2i(e.dur); let p1 = 0, p2 = 0, p3 = 0; const f = new SVF();
    for (let i = 0; i < n; i++) { const t = i / SR; p1 += 220 / SR; p2 += 277.2 / SR; p3 += 329.6 / SR; const pad = (Math.sin(2 * Math.PI * p1) + Math.sin(2 * Math.PI * p2) * 0.8 + Math.sin(2 * Math.PI * p3) * 0.7) * (0.6 + 0.4 * Math.sin(t * 1.3)); const pulse = Math.sin(2 * Math.PI * 55 * t) * Math.pow(0.5 + 0.5 * Math.sin(t * 2 * Math.PI * 2), 4);
      add(s2i(e.t) + i, (f.run(pad, 900, 0.5).lp * 0.3 + pulse * 0.25) * Math.min(1, t / 0.3, (e.dur - t) / 0.3) * e.gain, 0); } },
};

for (const e of info.sfx || []) { if (synth[e.type]) synth[e.type](e); else console.warn('unknown sfx', e.type); }

// ---------- music bed: Karplus-Strong plucked strings ----------
function pluck(t0, freq, dur, gain, pan = 0, bright = 0.5) {
  const p = Math.max(2, Math.round(SR / freq)); const buf = new Float32Array(p); for (let i = 0; i < p; i++) buf[i] = rnd() * (0.5 + bright * 0.5);
  const n = s2i(dur); let idx = 0, last = 0; const st = s2i(t0);
  for (let i = 0; i < n; i++) { const cur = buf[idx]; const nxt = buf[(idx + 1) % p]; const v = 0.996 * (0.5 * (cur + nxt)); buf[idx] = v; idx = (idx + 1) % p;
    last = v; add(st + i, v * gain * Math.min(1, (n - i) / 400), pan); }
}
const m = info.music;
if (m && m.style === 'cinematic') {
  // warm string pad (detuned saws through an opening low-pass) + low drone + sparse soft piano, all through a reverb
  const ML = new Float32Array(N), MR = new Float32Array(N);
  const keyOff = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, Bb: 10 }[m.key || 'D'] || 0;
  const hz = semi => 261.63 * Math.pow(2, (semi + keyOff) / 12);
  const dur = (m.to ?? info.duration) - (m.from ?? 0), t0m = m.from ?? 0;
  const prog = m.prog || [[-12, 0, 3, 7], [-16, -4, 0, 3], [-21, -9, -5, 0], [-14, -2, 2, 5]];   // i  VI  III  VII  (minor, hopeful)
  const seg = dur / prog.length;
  prog.forEach((chord, ci) => {
    const cs = t0m + ci * seg, ce = cs + seg + 1.2;
    chord.forEach((semi, ni) => {
      const f0 = hz(semi - 12); const voices = 5; const phs = Array.from({ length: voices }, () => Math.random());
      const flt = [new SVF(), new SVF()];
      for (let i = s2i(cs); i < Math.min(N, s2i(ce)); i++) {
        const t = i / SR - cs; const a = Math.min(1, t / 1.4) * Math.min(1, (ce - cs - t) / 1.2);
        let l = 0, r = 0;
        for (let v = 0; v < voices; v++) { const det = 1 + (v - 2) * 0.0042; phs[v] = (phs[v] + f0 * det / SR) % 1; const s = 2 * phs[v] - 1; const pan = (v - 2) / 2; l += s * (1 - pan * 0.6); r += s * (1 + pan * 0.6); }
        const fc = 450 + 1500 * Math.min(1, (i / SR - t0m) / dur) + 300 * Math.sin(t * 0.7);
        ML[i] += flt[0].run(l, fc, 0.8).lp * a * 0.05; MR[i] += flt[1].run(r, fc, 0.8).lp * a * 0.05;
      }
    });
  });
  // drone
  for (let i = s2i(t0m); i < N; i++) { const t = i / SR - t0m; const a = Math.min(1, t / 2) * Math.max(0, Math.min(1, (dur + 0.5 - t) / 1.5)); const v = (Math.sin(2 * Math.PI * hz(-24) * t) * 0.6 + Math.sin(2 * Math.PI * hz(-36) * t) * 0.4) * a * 0.09; ML[i] += v; MR[i] += v; }
  // soft piano motif
  const piano = (t, semi, g) => { const f = hz(semi); for (let i = 0; i < s2i(2.5); i++) { const tt = i / SR; const v = (Math.sin(2 * Math.PI * f * tt) + 0.35 * Math.sin(4 * Math.PI * f * tt) * Math.exp(-tt * 3) + 0.12 * Math.sin(6 * Math.PI * f * tt) * Math.exp(-tt * 5)) * Math.exp(-tt * 1.6) * Math.min(1, tt / 0.004) * g; const k = s2i(t) + i; if (k < N) { ML[k] += v * 0.9; MR[k] += v * 1.1; } } };
  (m.motif || [[1.2, 12], [2.6, 15], [3.9, 19], [5.6, 17], [6.9, 15], [8.3, 12]]).forEach(([t, s]) => piano(t0m + t, s, 0.07));
  // Schroeder reverb (4 combs + 2 allpasses per channel)
  const verb = (x, off) => { const out = new Float32Array(N); [1557, 1617, 1491, 1422].forEach(d0 => { const d = d0 + off; const buf = new Float32Array(d); let idx = 0, lp = 0;
      for (let i = 0; i < N; i++) { const y = buf[idx]; lp = y * 0.75 + lp * 0.25; buf[idx] = x[i] + lp * 0.86; idx = (idx + 1) % d; out[i] += y * 0.25; } });
    [556, 441].forEach(d0 => { const d = d0 + off; const buf = new Float32Array(d); let idx = 0; for (let i = 0; i < N; i++) { const b = buf[idx]; const y = -out[i] + b; buf[idx] = out[i] + b * 0.5; idx = (idx + 1) % d; out[i] = y; } });
    return out; };
  const RL = verb(ML, 0), RR = verb(MR, 23);
  for (let i = 0; i < N; i++) { L[i] += (ML[i] * 0.75 + RL[i] * 0.45) * m.gain * 4; R[i] += (MR[i] * 0.75 + RR[i] * 0.45) * m.gain * 4; }
} else if (m) {
  const keyOff = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, Bb: 10 }[m.key || 'C'] || 0;
  const hz = semi => 261.63 * Math.pow(2, (semi + keyOff) / 12);
  const prog = [[0, 4, 7], [9, 12, 16], [5, 9, 12], [7, 11, 14]]; // I vi IV V
  const beat = 60 / m.bpm, eighth = beat / 2;
  const stop = m.stopAt ?? info.duration;
  for (let t = 0, k = 0; t < stop; t += eighth, k++) {
    const bar = Math.floor(k / 8) % 4, chord = prog[bar], step = k % 8;
    const inLively = t >= m.lively[0] && t < m.lively[1];
    const inSparse = m.sparse && t >= m.sparse[0] && t < m.sparse[1];
    if (!inLively && !inSparse) continue;
    const g = m.gain * (inSparse ? 0.7 : 1);
    if (inLively) {
      if (step % 4 === 0) pluck(t, hz(chord[0] - 24), 0.9, g * 1.3, 0, 0.3);                 // bass
      const pat = [0, 1, 2, 1, 2, 1, 0, 2]; pluck(t, hz(chord[pat[step]] + (step % 2 ? 12 : 0)), 0.45, g * 0.8, step % 2 ? 0.35 : -0.35, 0.7);
    } else if (inSparse && step % 4 === 0 && (k / 4) % 2 === 0) {                             // lonely single plucks, slower
      pluck(t, hz(chord[0] - 12), 1.4, g * 1.1, -0.2, 0.2);
      pluck(t + beat * 1.5, hz(chord[2] - 12), 1.2, g * 0.7, 0.2, 0.2);
    }
  }
}

// ---------- write sfx.wav ----------
function writeWav(file, l, r) {
  const n = l.length, b = Buffer.alloc(44 + n * 4);
  b.write('RIFF', 0); b.writeUInt32LE(36 + n * 4, 4); b.write('WAVE', 8); b.write('fmt ', 12); b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(2, 22);
  b.writeUInt32LE(SR, 24); b.writeUInt32LE(SR * 4, 28); b.writeUInt16LE(4, 32); b.writeUInt16LE(16, 34); b.write('data', 36); b.writeUInt32LE(n * 4, 40);
  for (let i = 0; i < n; i++) { b.writeInt16LE(Math.max(-1, Math.min(1, l[i])) * 32767 | 0, 44 + i * 4); b.writeInt16LE(Math.max(-1, Math.min(1, r[i])) * 32767 | 0, 46 + i * 4); }
  fs.writeFileSync(file, b);
}
let peak = 0; for (let i = 0; i < N; i++) peak = Math.max(peak, Math.abs(L[i]), Math.abs(R[i]));
const norm = peak > 0.95 ? 0.95 / peak : 1; for (let i = 0; i < N; i++) { L[i] *= norm; R[i] *= norm; }
const sfxFile = path.join(build, 'sfx.wav'); writeWav(sfxFile, L, R);
console.log('sfx bed -> ' + sfxFile + (norm < 1 ? `  (normalised x${norm.toFixed(2)})` : ''));

// ---------- mix: voice on top, bed ducked under the voice, loudness for Shorts (-14 LUFS) ----------
const voice = path.join(build, 'voice.mp3'), mix = path.join(build, 'mix.wav');
const fc = `[0:a]aresample=44100,aformat=channel_layouts=stereo,highpass=f=75,equalizer=f=3200:t=q:w=1.2:g=2.5,acompressor=threshold=-20dB:ratio=3:attack=5:release=90:makeup=2${info.voiceOffset ? `,adelay=${Math.round(info.voiceOffset * 1000)}:all=1` : ''},apad=whole_dur=${info.duration},asplit=2[v1][v2];` +
  `[1:a][v1]sidechaincompress=threshold=0.03:ratio=5:attack=15:release=300[bed];` +
  `[v2][bed]amix=inputs=2:weights='1 0.9':normalize=0,atrim=0:${info.duration},afade=t=out:st=${info.duration - 0.35}:d=0.35,loudnorm=I=-14:TP=-1.5:LRA=9[out]`;
let r = spawnSync('ffmpeg', ['-y', '-hide_banner', '-loglevel', 'error', '-i', voice, '-i', sfxFile, '-filter_complex', fc, '-map', '[out]', '-ar', '44100', mix], { stdio: 'inherit' });
if (r.status !== 0) process.exit(r.status);
console.log('mix -> ' + mix);
const video = path.join(build, 'video.mp4');
if (fs.existsSync(video)) {
  const out = path.join(proj, 'final.mp4');
  r = spawnSync('ffmpeg', ['-y', '-hide_banner', '-loglevel', 'error', '-i', video, '-i', mix, '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', out], { stdio: 'inherit' });
  console.log(r.status === 0 ? 'FINAL -> ' + out : 'mux failed');
}
