#!/usr/bin/env node
// Local Notion OAuth helper — zero deps.
// Reads creds from .env, runs the OAuth code-exchange flow, writes the
// resulting access_token into ../.mcp.json under the "Notion" server entry.
//
// Usage:
//   node oauth.js              -> starts a localhost listener, prints the
//                                 authorize URL, auto-captures ?code=... when
//                                 Notion redirects back (no copy-paste)
//   node oauth.js "<code|url>" -> non-interactive: exchange the given code/URL
//
// The redirect URI registered on the Notion integration must be exactly:
//   http://localhost:8123/notion/callback

'use strict';

const fs = require('fs');
const path = require('path');
const http = require('http');
const https = require('https');
const readline = require('readline');

const HERE = __dirname;
const ENV_PATH = path.join(HERE, '.env');
const MCP_PATH = path.resolve(HERE, '..', '.mcp.json');
const TARGET_SERVER = 'Notion';
const NOTION_VERSION = '2022-06-28';
const CALLBACK_PORT = 8123;
const CALLBACK_PATH = '/notion/callback';

// --- tiny .env parser (no deps) --------------------------------------------
function loadEnv(file) {
  const out = {};
  const raw = fs.readFileSync(file, 'utf8');
  for (const line of raw.split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#')) continue;
    const eq = trimmed.indexOf('=');
    if (eq === -1) continue;
    const key = trimmed.slice(0, eq).trim();
    let val = trimmed.slice(eq + 1).trim();
    if (
      (val.startsWith('"') && val.endsWith('"')) ||
      (val.startsWith("'") && val.endsWith("'"))
    ) {
      val = val.slice(1, -1);
    }
    out[key] = val;
  }
  return out;
}

function fail(msg) {
  console.error(`\n✗ ${msg}\n`);
  process.exit(1);
}

// --- extract a bare code from either a raw code or a full redirect URL ------
function extractCode(input) {
  const s = (input || '').trim();
  if (!s) return null;
  if (s.includes('code=')) {
    try {
      // works whether it's a full URL or just a query fragment
      const u = new URL(s.includes('://') ? s : `https://x/?${s.replace(/^\?/, '')}`);
      const c = u.searchParams.get('code');
      if (c) return c;
    } catch (_) {
      const m = s.match(/[?&]code=([^&\s]+)/);
      if (m) return decodeURIComponent(m[1]);
    }
  }
  return s; // assume it's already the bare code
}

function buildAuthorizeUrl(clientId, redirectUri) {
  const u = new URL('https://api.notion.com/v1/oauth/authorize');
  u.searchParams.set('client_id', clientId);
  u.searchParams.set('response_type', 'code');
  u.searchParams.set('owner', 'user');
  u.searchParams.set('redirect_uri', redirectUri);
  return u.toString();
}

// --- transient localhost listener that auto-captures the redirect ?code= -----
// Resolves with the captured code, or rejects if the port can't be bound
// (caller falls back to manual paste). Closes itself after one callback hit.
// `onReady` fires once the socket is bound, so the caller can print the URL.
function waitForCallback(onReady) {
  return new Promise((resolve, reject) => {
    let settled = false;
    const server = http.createServer((req, res) => {
      const url = new URL(req.url, `http://localhost:${CALLBACK_PORT}`);
      if (url.pathname !== CALLBACK_PATH) {
        res.writeHead(404, { 'Content-Type': 'text/plain' });
        res.end('Not found');
        return;
      }
      const code = url.searchParams.get('code');
      const oauthError = url.searchParams.get('error');
      const ok = Boolean(code) && !oauthError;
      res.writeHead(ok ? 200 : 400, { 'Content-Type': 'text/html' });
      res.end(callbackPage(ok, oauthError));
      // give the browser a beat to render before tearing down
      setImmediate(() => {
        server.close();
        if (settled) return;
        settled = true;
        if (ok) resolve(code);
        else reject(new Error(`Notion returned error: ${oauthError || 'no code'}`));
      });
    });
    server.on('error', (err) => {
      if (settled) return;
      settled = true;
      reject(err);
    });
    // 127.0.0.1 only — never expose the callback listener beyond this host.
    server.listen(CALLBACK_PORT, '127.0.0.1', () => {
      if (typeof onReady === 'function') onReady();
    });
  });
}

function callbackPage(ok, oauthError) {
  const title = ok ? 'Authorized ✓' : 'Authorization failed';
  const body = ok
    ? 'Notion authorization captured. You can close this tab and return to the terminal.'
    : `Something went wrong: ${oauthError || 'no authorization code received'}. Return to the terminal and retry.`;
  return `<!doctype html><html><head><meta charset="utf-8"><title>${title}</title>
<style>body{font:16px/1.5 system-ui,sans-serif;max-width:32rem;margin:4rem auto;padding:0 1rem;color:#1f2328}
h1{font-size:1.4rem}.ok{color:#1a7f37}.err{color:#cf222e}</style></head>
<body><h1 class="${ok ? 'ok' : 'err'}">${title}</h1><p>${body}</p></body></html>`;
}

// --- token exchange ---------------------------------------------------------
function exchangeCode(env, code) {
  return new Promise((resolve, reject) => {
    const body = JSON.stringify({
      grant_type: 'authorization_code',
      code,
      redirect_uri: env.NOTION_REDIRECT_URI,
    });
    const basic = Buffer.from(
      `${env.NOTION_CLIENT_ID}:${env.NOTION_CLIENT_SECRET}`
    ).toString('base64');

    const req = https.request(
      {
        method: 'POST',
        hostname: 'api.notion.com',
        path: '/v1/oauth/token',
        headers: {
          Authorization: `Basic ${basic}`,
          'Content-Type': 'application/json',
          'Notion-Version': NOTION_VERSION,
          'Content-Length': Buffer.byteLength(body),
        },
      },
      (res) => {
        let data = '';
        res.on('data', (c) => (data += c));
        res.on('end', () => {
          let json;
          try {
            json = JSON.parse(data);
          } catch (_) {
            return reject(new Error(`non-JSON response (${res.statusCode}): ${data}`));
          }
          if (res.statusCode !== 200) {
            return reject(
              new Error(
                `token endpoint ${res.statusCode}: ${json.error || ''} ${json.error_description || data}`
              )
            );
          }
          resolve(json);
        });
      }
    );
    req.on('error', reject);
    req.write(body);
    req.end();
  });
}

// --- write token into .mcp.json --------------------------------------------
function writeToken(accessToken) {
  const raw = fs.readFileSync(MCP_PATH, 'utf8');
  const cfg = JSON.parse(raw);
  if (!cfg.mcpServers || !cfg.mcpServers[TARGET_SERVER]) {
    fail(`server "${TARGET_SERVER}" not found in ${MCP_PATH}`);
  }
  const headers = {
    Authorization: `Bearer ${accessToken}`,
    'Notion-Version': NOTION_VERSION,
  };
  cfg.mcpServers[TARGET_SERVER].env = cfg.mcpServers[TARGET_SERVER].env || {};
  cfg.mcpServers[TARGET_SERVER].env.OPENAPI_MCP_HEADERS = JSON.stringify(headers);

  // backup once, then write pretty-printed JSON
  const backup = `${MCP_PATH}.bak`;
  if (!fs.existsSync(backup)) fs.writeFileSync(backup, raw);
  fs.writeFileSync(MCP_PATH, JSON.stringify(cfg, null, 4) + '\n');
}

function ask(question) {
  return new Promise((resolve) => {
    const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
    rl.question(question, (answer) => {
      rl.close();
      resolve(answer);
    });
  });
}

async function main() {
  if (!fs.existsSync(ENV_PATH)) fail(`.env not found at ${ENV_PATH}`);
  const env = loadEnv(ENV_PATH);
  for (const k of ['NOTION_CLIENT_ID', 'NOTION_CLIENT_SECRET', 'NOTION_REDIRECT_URI']) {
    if (!env[k]) fail(`missing ${k} in .env`);
  }

  const authUrl = buildAuthorizeUrl(env.NOTION_CLIENT_ID, env.NOTION_REDIRECT_URI);

  let code;
  const codeArg = process.argv[2];
  if (codeArg) {
    // Non-interactive: a code or full redirect URL was passed as an arg.
    code = extractCode(codeArg);
  } else {
    // Default: auto-capture. Bind localhost listener, let the browser
    // redirect land on it, grab the code — no copy-paste.
    try {
      code = await waitForCallback(() => {
        console.log('\n1. Open this URL in your browser and grant access:\n');
        console.log(`   ${authUrl}\n`);
        console.log(
          `2. Waiting for Notion to redirect to http://localhost:${CALLBACK_PORT}${CALLBACK_PATH} ...\n   (Ctrl-C to abort)\n`
        );
      });
      console.log('✓ Authorization code captured.');
    } catch (listenError) {
      if (listenError.code !== 'EADDRINUSE') throw listenError;
      // Port busy — fall back to the manual paste flow.
      console.log(`\n⚠ Port ${CALLBACK_PORT} is in use; falling back to manual paste.`);
      console.log('\n1. Open this URL in your browser and grant access:\n');
      console.log(`   ${authUrl}\n`);
      console.log(
        `2. Notion redirects to ${env.NOTION_REDIRECT_URI}?code=...\n   Grab that code (or paste the whole redirected URL) below.\n`
      );
      code = extractCode(await ask('Paste code or redirect URL: '));
    }
  }

  if (!code) fail('no code provided');

  console.log('\n→ Exchanging code for token...');
  const tok = await exchangeCode(env, code);
  console.log(`✓ Got token for workspace: ${tok.workspace_name || '(unknown)'} (bot ${tok.bot_id || '?'})`);

  writeToken(tok.access_token);
  console.log(`✓ Wrote access_token into ${MCP_PATH} -> mcpServers.${TARGET_SERVER}`);
  console.log('\nDone. Restart Claude Code (or reload MCP) to pick up the new token.\n');
}

main().catch((e) => fail(e.message));
