// Рендер монтажа в MP4 кадр за кадром со звуком assets/mix.mp3.
//   node tools/render.mjs              — 1280×720, 25 к/с (для проектора)
//   node tools/render.mjs 1080         — 1920×1080
//   node tools/render.mjs 720 0 20     — превью первых 20 секунд
// Перед рендером: node tools/export_sfx.mjs && python3 tools/mix.py
import { createRequire } from 'node:module';
import { spawn, execFileSync } from 'node:child_process';
import path from 'node:path';
import fs from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
const { chromium } = createRequire(import.meta.url)('playwright');

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const [hArg = '720', fromArg = '0', toArg = ''] = process.argv.slice(2);
const H = +hArg, W = Math.round(H * 16 / 9), fps = 25;
const audio = path.join(root, 'assets', process.env.MIX || 'mix.mp3');

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: W, height: H } });
await page.goto(pathToFileURL(path.join(root, process.env.PAGE || 'v3.html')).href + '?render=1');
await page.evaluate(() => document.fonts.ready);
await page.waitForTimeout(600);
const total = await page.evaluate(() => window.getDuration());
const t0 = +fromArg, t1 = toArg ? Math.min(+toArg, total) : total;
fs.mkdirSync(path.join(root, 'out'), { recursive: true });
const out = path.join(root, 'out', `montage-${H}p${toArg ? '-preview' : ''}.mp4`);
const args = ['-y', '-v', 'error', '-f', 'image2pipe', '-framerate', String(fps), '-i', '-'];
if (fs.existsSync(audio)) args.push('-ss', String(t0), '-i', audio, '-map', '0:v', '-map', '1:a', '-c:a', 'aac', '-b:a', '160k', '-shortest');
args.push('-c:v', 'libx264', '-preset', 'medium', '-crf', '23', '-maxrate', H > 720 ? '6M' : '3M', '-bufsize', '8M', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out);
const ff = spawn('ffmpeg', args, { stdio: ['pipe', 'ignore', 'inherit'] });
const n = Math.ceil((t1 - t0) * fps), started = Date.now();
for (let i = 0; i < n; i++) {
  await page.evaluate(t => window.seek(t), t0 + i / fps);
  const buf = await page.screenshot({ type: 'jpeg', quality: 90 });
  if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
  if (i % (fps * 10) === 0) console.log(`кадр ${i}/${n}  (${((Date.now() - started) / 1000).toFixed(0)} с)`);
}
ff.stdin.end();
await new Promise(r => ff.on('close', r));
await browser.close();
console.log('Готово:', out);
