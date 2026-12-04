/** Shared isolated server and browser lifecycle for regression suites. */
const {spawn} = require('node:child_process');
const {createInterface} = require('node:readline');
const path = require('node:path');
const fs = require('node:fs/promises');
const root = path.resolve(__dirname, '../../..');
const servers = new Set();

function startServer() {
  const python = process.env.FORMA_TEST_PYTHON || path.join(root,
    process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python');
  const server = spawn(python, [path.join(__dirname, 'ui_test_server.py')], {
    cwd: root, windowsHide: true, env: {...process.env, PYTHONUTF8: '1'},
  });
  servers.add(server);
  server.once('exit', () => servers.delete(server));
  return server;
}

function serverReady(server) {
  return new Promise((resolve, reject) => {
    const lines = createInterface({input: server.stdout});
    const finish = (error, line) => {
      clearTimeout(timer); lines.close();
      server.off('error', failed); server.off('exit', exited);
      error ? reject(error) : resolve([line]);
    };
    const failed = error => finish(error);
    const exited = code => finish(new Error(`UI server exited before readiness: ${code}`));
    const timer = setTimeout(() => finish(new Error('UI server readiness timed out (30s)')), 30000);
    server.once('error', failed); server.once('exit', exited);
    lines.once('line', line => finish(null, line));
  });
}

async function stopServer(server) {
  if (!server.pid || server.exitCode !== null || server.signalCode !== null) return;
  await new Promise(resolve => {
    const timer = setTimeout(() => server.kill(), 5000);
    server.once('close', () => {clearTimeout(timer); resolve();});
    server.stdin.on('error', () => {});
    server.stdin.end('stop\n');
  });
}

async function launchBrowser() {
  const options = {headless: true};
  if (process.env.FORMA_TEST_BROWSER) options.channel = process.env.FORMA_TEST_BROWSER;
  const browser = await require('playwright').chromium.launch(options);
  const close = browser.close.bind(browser);
  browser.close = async () => {
    try {
      const report = process.env.FORMA_TEST_REPORT;
      if (report) {
        await fs.mkdir(report, {recursive: true});
        let index = 0;
        for (const context of browser.contexts()) for (const page of context.pages()) {
          await page.screenshot({path: path.join(report, `page-${index++}.png`), timeout: 5000})
            .catch(error => console.error('Screenshot:', error.message));
        }
      }
    } finally {
      try {await close();}
      finally {for (const server of servers) await stopServer(server);}
    }
  };
  return browser;
}
module.exports = {startServer, serverReady, stopServer, launchBrowser};
