// Рендер анимации в MP4 (1920×1080) кадр за кадром + склейка с озвучкой.
//   node tools/render.mjs                         — без звука
//   node tools/render.mjs assets/interview.mp3    — со звуком (тайминг подстроится под длину)
//   node tools/render.mjs "" 30 0 20              — fps=30, только с 0 по 20 сек (превью)
import { createRequire } from 'node:module';
const { chromium } = createRequire(import.meta.url)('playwright');
import { spawn, execFileSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const [audioArg = '', fpsArg = '25', fromArg = '0', toArg = ''] = process.argv.slice(2);
const fps = +fpsArg;
let q = '?render=1';
let audio = audioArg ? path.resolve(audioArg) : '';
if (audio) {
  const dur = +execFileSync('ffprobe', ['-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', audio]).toString().trim();
  q += `&dur=${dur}`;
}
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
await page.goto(pathToFileURL(path.join(root, 'index.html')).href + q);
await page.evaluate(() => document.fonts.ready);
await page.waitForTimeout(500);
const total = await page.evaluate(() => window.getDuration());
const t0 = +fromArg, t1 = toArg ? Math.min(+toArg, total) : total;
const leader = await page.evaluate(() => 4.5);
const out = path.join(root, 'out', `montage${audio ? '' : '-silent'}${toArg ? '-preview' : ''}.mp4`);
execFileSync('mkdir', ['-p', path.dirname(out)]);
const args = ['-y', '-f', 'image2pipe', '-framerate', String(fps), '-i', '-'];
if (audio) args.push('-itsoffset', String(leader - t0), '-i', audio, '-map', '0:v', '-map', '1:a', '-c:a', 'aac', '-b:a', '192k', '-shortest');
args.push('-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out);
const ff = spawn('ffmpeg', args, { stdio: ['pipe', 'ignore', 'inherit'] });
const n = Math.ceil((t1 - t0) * fps);
const started = Date.now();
for (let i = 0; i < n; i++) {
  await page.evaluate(t => window.seek(t), t0 + i / fps);
  const buf = await page.screenshot({ type: 'jpeg', quality: 92 });
  if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
  if (i % (fps * 10) === 0) console.log(`кадр ${i}/${n}  (${((Date.now() - started) / 1000).toFixed(0)} с)`);
}
ff.stdin.end();
await new Promise(r => ff.on('close', r));
await browser.close();
console.log('Готово:', out);
