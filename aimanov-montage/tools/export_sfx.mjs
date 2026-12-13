// Выгружает из страницы список звуков монтажа (свуши, удары…) в out/sfx.json
import { createRequire } from 'node:module';
import fs from 'node:fs'; import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
const { chromium } = createRequire(import.meta.url)('playwright');
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const b = await chromium.launch(); const p = await b.newPage();
await p.goto(pathToFileURL(path.join(root, process.env.PAGE || 'v3.html')).href + '?render=1');
const data = await p.evaluate(() => ({ duration: getDuration(), leader: 2.6, post: window.POST_START || null, sfx: window.SFX }));
fs.mkdirSync(path.join(root, 'out'), { recursive: true });
fs.writeFileSync(path.join(root, 'out', 'sfx.json'), JSON.stringify(data));
console.log('звуков:', data.sfx.length, 'длина:', data.duration.toFixed(2));
await b.close();
