// 画面なしの Chrome を DevTools Protocol で操作する小さな道具（テストと手元の画面確認用）。
// 追加のパッケージは使わない（Node 22 以降の WebSocket を使う）。
'use strict';
const { spawn } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function launch(chrome) {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'cdp-'));
  const args = ['--headless=new', '--disable-gpu', '--no-first-run', '--hide-scrollbars',
    '--remote-debugging-port=0', `--user-data-dir=${profile}`, 'about:blank'];
  if (process.platform === 'linux') args.unshift('--no-sandbox');
  const child = spawn(chrome, args, { stdio: 'ignore' });
  const portFile = path.join(profile, 'DevToolsActivePort');
  for (let i = 0; i < 200 && !fs.existsSync(portFile); i++) await sleep(100);
  await sleep(100);
  const port = fs.readFileSync(portFile, 'utf8').split('\n')[0];
  const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  const socket = new WebSocket(targets.find((t) => t.type === 'page').webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = reject; });

  let next = 0;
  const waiting = new Map();
  const listeners = new Map();
  socket.onmessage = (event) => {
    const message = JSON.parse(event.data);
    if (message.id) {
      const entry = waiting.get(message.id);
      waiting.delete(message.id);
      if (message.error) entry.reject(new Error(message.error.message)); else entry.resolve(message.result);
    } else if (listeners.has(message.method)) {
      listeners.get(message.method)();
      listeners.delete(message.method);
    }
  };
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    waiting.set(++next, { resolve, reject });
    socket.send(JSON.stringify({ id: next, method, params }));
  });
  await send('Page.enable');

  const page = {
    send,
    async viewport(width, height) {
      await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false });
    },
    async goto(url) {
      const loaded = new Promise((resolve) => listeners.set('Page.loadEventFired', resolve));
      await send('Page.navigate', { url });
      await loaded;
      await sleep(150);                                   // defer のスクリプトと描画が済むのを待つ
    },
    async eval(expression) {
      const done = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
      if (done.exceptionDetails) {
        throw new Error(done.exceptionDetails.exception?.description || done.exceptionDetails.text);
      }
      return done.result.value;
    },
    // 本物のキー入力（Tab の移り先や、Enter・Space の動きはブラウザに任せる）
    async key(name, shift = false) {
      const keys = {
        Tab: { code: 'Tab', windowsVirtualKeyCode: 9 },
        Enter: { code: 'Enter', windowsVirtualKeyCode: 13, text: '\r' },
        Space: { code: 'Space', windowsVirtualKeyCode: 32, key: ' ', text: ' ' },
        ArrowDown: { code: 'ArrowDown', windowsVirtualKeyCode: 40 },
      };
      const info = { key: name, ...keys[name], modifiers: shift ? 8 : 0 };
      await send('Input.dispatchKeyEvent', { type: info.text ? 'keyDown' : 'rawKeyDown', ...info });
      await send('Input.dispatchKeyEvent', { type: 'keyUp', ...info });
      await sleep(30);
    },
    async screenshot(file) {
      const shot = await send('Page.captureScreenshot', { format: 'png' });
      fs.writeFileSync(file, Buffer.from(shot.data, 'base64'));
    },
    async close() {
      try { await send('Browser.close'); } catch (e) { /* すでに閉じている */ }
      socket.close();
      child.kill();
    },
  };
  return page;
}

module.exports = { launch, sleep };
