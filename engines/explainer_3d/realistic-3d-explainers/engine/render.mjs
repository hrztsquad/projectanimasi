// Deterministic frame-by-frame render of a project's shot.html to MP4 (never drops frames).
// usage:
//   node render.mjs <projectDir>                          full quality -> <projectDir>/build/video.mp4
//   node render.mjs <projectDir> --scale 0.5              half-size draft -> build/video_draft.mp4
//   node render.mjs <projectDir> --scale 0.5 --stills 1,4.5,9 [--tag a_]   -> build/still_<tag><t>.jpg
//   node render.mjs <projectDir> --from 12 --to 18 --out part.mp4          render a section only
//   node render.mjs <projectDir> --query "cam=x,y,z,lx,ly,lz&mb=0"         extra URL params for shot.html
//   node render.mjs <projectDir> --serve                  serve only; open the printed URL for a live preview
// shot.html must set window.__info {fps, frames, width, height, duration, voiceOffset, sfx, music},
// window.__frame(i, type, quality) -> dataURL, and window.__ready = true.
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import puppeteer from 'puppeteer-core';

const ENGINE = path.dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
const proj = path.resolve(args[0] || '.');
const opt = (k, d) => { const i = args.indexOf('--' + k); return i < 0 ? d : (args[i + 1] && !args[i + 1].startsWith('--') ? args[i + 1] : true); };
const scale = parseFloat(opt('scale', '1'));
const extra = opt('query', '') ? '&' + opt('query', '') : '';
const stills = opt('stills', null);
const serveOnly = !!opt('serve', false);
const from = parseFloat(opt('from', '0')), to = opt('to', null);
const build = path.join(proj, 'build'); fs.mkdirSync(build, { recursive: true });
if (!fs.existsSync(path.join(proj, 'shot.html'))) { console.error('no shot.html in ' + proj); process.exit(1); }

const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.woff2': 'font/woff2', '.png': 'image/png', '.jpg': 'image/jpeg', '.wav': 'audio/wav', '.mp3': 'audio/mpeg' };
const server = http.createServer((req, res) => {
  const u = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  const file = u.startsWith('/project/') ? path.join(proj, u.slice(9)) : null;
  if (!file || !file.startsWith(proj) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.writeHead(404); return res.end('404 ' + u); }
  res.writeHead(200, { 'Content-Type': MIME[path.extname(file)] || 'application/octet-stream', 'Cache-Control': 'no-store' });
  fs.createReadStream(file).pipe(res);
});
await new Promise(r => server.listen(serveOnly ? parseInt(opt('port', '0')) || 0 : 0, '127.0.0.1', r));
const port = server.address().port;
const base = `http://127.0.0.1:${port}/project/shot.html?scale=${scale}${extra}`;
if (serveOnly) { console.log('live preview: ' + base + '\n(CDN imports load from the internet in a normal browser)'); await new Promise(() => {}); }

const exe = [process.env.R3D_BROWSER, process.env.TOONWORLD_BROWSER, 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', 'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Google/Chrome/Application/chrome.exe', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
  '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser'].find(p => p && fs.existsSync(p));
if (!exe) { console.error('No Edge or Chrome found. Set R3D_BROWSER to a Chromium browser executable.'); process.exit(1); }
// --use-angle=d3d11 puts WebGL on the real GPU on Windows (5-10x faster than software). Harmless elsewhere.
const browser = await puppeteer.launch({ executablePath: exe, headless: 'new', protocolTimeout: 600000,
  args: ['--ignore-gpu-blocklist', '--enable-gpu-rasterization', '--use-angle=d3d11', '--enable-unsafe-swiftshader', '--disable-background-timer-throttling', '--disable-renderer-backgrounding', '--window-size=1200,1000'] });
const page = await browser.newPage();
// serve the CDN imports from engine/node_modules (fast, offline, pinned versions)
const CDN = [[/^https:\/\/cdn\.jsdelivr\.net\/npm\/three@[^/]+\//, 'node_modules/three/'], [/^https:\/\/cdn\.jsdelivr\.net\/npm\/@fontsource\/montserrat@[^/]+\//, 'node_modules/@fontsource/montserrat/']];
await page.setRequestInterception(true);
page.on('request', req => {
  const u = req.url().split('?')[0];
  for (const [re, local] of CDN) if (re.test(u)) { const f = path.join(ENGINE, local, u.replace(re, ''));
    if (fs.existsSync(f)) return req.respond({ status: 200, contentType: MIME[path.extname(f)] || 'application/octet-stream', headers: { 'Access-Control-Allow-Origin': '*' }, body: fs.readFileSync(f) }); }
  req.continue();
});
page.on('console', m => { const t = m.text(); if (!/GPU stall|Automatic fallback/.test(t)) console.log('[page]', t); });
let startupError = null;   // an uncaught error before __ready kills the module script: stop at once and show where
page.on('pageerror', e => { console.error('[page error]', e.message, '\n   ' + String(e.stack || '').split('\n').slice(1, 5).join('\n   ')); if (!startupError) startupError = e; });
await page.goto(base + '&render=1', { waitUntil: 'load', timeout: 120000 });
for (const t0 = Date.now(); !(await page.evaluate(() => window.__ready === true)); await new Promise(r => setTimeout(r, 250))) {
  if (startupError) { console.error('startup failed - fix the error above'); await browser.close(); server.close(); process.exit(1); }
  if (Date.now() - t0 > 300000) { console.error('timed out waiting for window.__ready'); await browser.close(); server.close(); process.exit(1); } }
const info = await page.evaluate(() => window.__info);
fs.writeFileSync(path.join(build, 'info.json'), JSON.stringify(info, null, 1));
const gpu = await page.evaluate(() => { const c = document.createElement('canvas').getContext('webgl2'); const e = c && c.getExtension('WEBGL_debug_renderer_info'); return e ? c.getParameter(e.UNMASKED_RENDERER_WEBGL) : 'unknown'; });
console.log(`renderer: ${gpu}  |  ${info.width}x${info.height} @ ${info.fps}fps, ${info.frames} frames (${info.duration}s), scale ${scale}`);
if (/swiftshader|llvmpipe|software/i.test(gpu)) console.warn('WARNING: software WebGL - renders will be very slow');

const grab = async (i, type, q) => Buffer.from((await page.evaluate((i, type, q) => window.__frame(i, type, q), i, type, q)).split(',')[1], 'base64');

if (stills) {
  for (const s of String(stills).split(',')) {
    const i = Math.min(info.frames - 1, Math.round(parseFloat(s) * info.fps));
    fs.writeFileSync(path.join(build, `still_${opt('tag', '')}${parseFloat(s).toFixed(2)}.jpg`), await grab(i, 'image/jpeg', 0.9));
  }
  console.log('stills written to ' + build);
} else {
  const f0 = Math.round(from * info.fps), f1 = to ? Math.min(info.frames, Math.round(parseFloat(to) * info.fps)) : info.frames;
  const outFile = path.join(build, opt('out', null) || (scale < 1 ? 'video_draft.mp4' : 'video.mp4'));
  const ff = spawn('ffmpeg', ['-y', '-hide_banner', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(info.fps), '-c:v', 'mjpeg', '-i', '-',
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', outFile], { stdio: ['pipe', 'inherit', 'inherit'] });
  const t0 = Date.now();
  for (let i = f0; i < f1; i++) {
    const buf = await grab(i, 'image/jpeg', 0.95);
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
    if (i % 15 === 0) { const ms = (Date.now() - t0) / (i - f0 + 1); process.stdout.write(`\rframe ${i + 1}/${f1}  ${ms.toFixed(0)} ms/frame  ~${Math.ceil(ms * (f1 - i) / 60000)} min left   `); }
  }
  ff.stdin.end(); await new Promise(r => ff.on('close', r));
  console.log(`\nvideo -> ${outFile}  (${((Date.now() - t0) / 1000).toFixed(1)} s)`);
}
await browser.close(); server.close();
