// Screenshot pages of the running site for the documents.
//   node shot.mjs <out.jpg> <url> [wait seconds] [js to run after loading]
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const [, , out, url, wait = '12', js = ''] = process.argv;
const port = 9400 + (process.pid % 500);
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'blackstart-shot-'));
const proc = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', ['--headless=new', '--use-angle=d3d11', '--hide-scrollbars', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, 'about:blank'], { stdio: 'ignore' });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
try {
  let target;
  for (let i = 0; i < 60 && !target; i++) {
    await sleep(250);
    try { target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find((t) => t.type === 'page'); } catch { /* not up yet */ }
  }
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((r) => ws.addEventListener('open', r));
  let id = 0; const pending = new Map();
  ws.addEventListener('message', (e) => { const m = JSON.parse(e.data); pending.get(m.id)?.(m); pending.delete(m.id); });
  const send = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
  await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 860, deviceScaleFactor: 1.4, mobile: false });
  await send('Page.enable'); await send('Page.navigate', { url });
  await sleep(+wait * 1000);
  if (js) { const r = await send('Runtime.evaluate', { expression: js, awaitPromise: true, returnByValue: true }); console.log(JSON.stringify(r.result?.result?.value ?? r.result?.exceptionDetails?.text)); await sleep(1500); }
  const r = await send('Page.captureScreenshot', { format: 'jpeg', quality: 82 });
  fs.writeFileSync(out, Buffer.from(r.result.data, 'base64')); console.log('wrote', out, fs.statSync(out).size);
  ws.close();
} finally { proc.kill(); }
