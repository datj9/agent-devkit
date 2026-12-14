#!/usr/bin/env node
// Local Agent Requests web UI — zero deps.
// Serves a localhost page listing the Agent Requests Notion database and
// lets the engineer claim / mark done / decline straight from the browser.
//
// Token is read server-side from ../.mcp.json (written by oauth.js / setup.sh)
// and NEVER sent to the browser. Database id comes from .env. Identity comes
// from ~/.claude/devkit-identity.json.
//
// Usage: node server.js   (or ./serve.sh) -> http://localhost:8124

'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');
const https = require('https');
const http = require('http');

const HERE = __dirname;
const ENV_PATH = path.join(HERE, '.env');
const MCP_PATH = path.resolve(HERE, '..', '.mcp.json');
const PUBLIC_DIR = path.join(HERE, 'public');
const IDENTITY_PATH = path.join(os.homedir(), '.claude', 'devkit-identity.json');
const TARGET_SERVER = 'Notion';
const NOTION_VERSION = '2022-06-28';
const UI_PORT = 8124;

// --- tiny .env parser (no deps; mirrors oauth.js) ---------------------------
function loadEnv(file) {
  const out = {};
  if (!fs.existsSync(file)) return out;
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

function die(message) {
  console.error(`\n✗ ${message}\n`);
  process.exit(1);
}

// --- read the Bearer token oauth.js wrote into .mcp.json --------------------
function loadToken() {
  if (!fs.existsSync(MCP_PATH)) {
    die(`${MCP_PATH} not found. Run ./setup.sh first to authorize Notion.`);
  }
  const cfg = JSON.parse(fs.readFileSync(MCP_PATH, 'utf8'));
  const server = cfg.mcpServers && cfg.mcpServers[TARGET_SERVER];
  const rawHeaders = server && server.env && server.env.OPENAPI_MCP_HEADERS;
  if (!rawHeaders) {
    die(`No Notion token in ${MCP_PATH}. Run ./setup.sh first to authorize.`);
  }
  const headers = JSON.parse(rawHeaders);
  const auth = headers.Authorization || '';
  const token = auth.replace(/^Bearer\s+/i, '').trim();
  if (!token) die(`Notion token in ${MCP_PATH} is empty. Re-run ./setup.sh.`);
  return token;
}

// --- engineer identity (best-effort; UI still works without it) -------------
function loadIdentity() {
  try {
    const id = JSON.parse(fs.readFileSync(IDENTITY_PATH, 'utf8'));
    return { name: id.name || '', role: id.role || '', notion_person: id.notion_person || '' };
  } catch (_) {
    return { name: '', role: '', notion_person: '' };
  }
}

const env = loadEnv(ENV_PATH);
const DB_ID = env.NOTION_AGENT_REQUESTS_DB_ID;
if (!DB_ID) {
  die('NOTION_AGENT_REQUESTS_DB_ID missing in .env. Add the Agent Requests database id.');
}
const TOKEN = loadToken();
const ME = loadIdentity();

// --- one Notion API helper (https, JSON in/out) -----------------------------
function notion(method, apiPath, body) {
  return new Promise((resolve, reject) => {
    const payload = body ? JSON.stringify(body) : null;
    const req = https.request(
      {
        method,
        hostname: 'api.notion.com',
        path: apiPath,
        headers: {
          Authorization: `Bearer ${TOKEN}`,
          'Notion-Version': NOTION_VERSION,
          'Content-Type': 'application/json',
          ...(payload ? { 'Content-Length': Buffer.byteLength(payload) } : {}),
        },
      },
      (res) => {
        let data = '';
        res.on('data', (chunk) => (data += chunk));
        res.on('end', () => {
          let json;
          try {
            json = data ? JSON.parse(data) : {};
          } catch (_) {
            return reject(new Error(`non-JSON response (${res.statusCode})`));
          }
          if (res.statusCode < 200 || res.statusCode >= 300) {
            return reject(new Error(`Notion ${res.statusCode}: ${json.message || data}`));
          }
          resolve(json);
        });
      }
    );
    req.on('error', reject);
    if (payload) req.write(payload);
    req.end();
  });
}

// --- property readers --------------------------------------------------------
const readTitle = (prop) => (prop && prop.title || []).map((t) => t.plain_text).join('');
const readText = (prop) => (prop && prop.rich_text || []).map((t) => t.plain_text).join('');
const readSelect = (prop) => (prop && prop.select && prop.select.name) || '';
const readUrl = (prop) => (prop && prop.url) || '';

// pure mapper: Notion page -> flat request the UI understands
function mapPage(page) {
  const properties = page.properties || {};
  return {
    id: page.id,
    title: readTitle(properties['Title']),
    type: readSelect(properties['Type']),
    status: readSelect(properties['Status']),
    from: readText(properties['From']),
    assignee: readText(properties['Assignee']),
    targetRole: readSelect(properties['Target Role']),
    project: readSelect(properties['Project']),
    ticket: readText(properties['Ticket']),
    link: readUrl(properties['Link']),
    claimedBy: readText(properties['Claimed By']),
    url: page.url || '',
  };
}

const today = () => new Date().toISOString().slice(0, 10);
const meLabel = () => (ME.name ? `${ME.name}/agent` : 'unknown/agent');

// --- request handlers --------------------------------------------------------
async function listRequests() {
  const result = await notion('POST', `/v1/databases/${DB_ID}/query`, {
    sorts: [{ property: 'Created', direction: 'descending' }],
    page_size: 100,
  });
  return (result.results || []).map(mapPage);
}

async function claimRequest(pageId) {
  // claim-race guard (team-context rule 4): re-fetch, reject if taken
  const page = await notion('GET', `/v1/pages/${pageId}`);
  const current = mapPage(page);
  if (current.claimedBy && current.claimedBy !== meLabel()) {
    return { conflict: true, claimedBy: current.claimedBy };
  }
  await notion('PATCH', `/v1/pages/${pageId}`, {
    properties: {
      'Claimed By': { rich_text: [{ text: { content: meLabel() } }] },
      Status: { select: { name: 'Claimed' } },
    },
  });
  return { ok: true };
}

async function doneRequest(pageId) {
  await notion('PATCH', `/v1/pages/${pageId}`, {
    properties: {
      Status: { select: { name: 'Done' } },
      Resolved: { date: { start: today() } },
    },
  });
  await postComment(pageId, `Resolved by ${meLabel()} via the local Agent Requests UI.`);
  return { ok: true };
}

async function declineRequest(pageId, reason) {
  await notion('PATCH', `/v1/pages/${pageId}`, {
    properties: {
      Status: { select: { name: 'Declined' } },
      Resolved: { date: { start: today() } },
    },
  });
  // Plain-text comment with the reason. Full @mention push is the /inbox flow's
  // job; the requester still hears via /inbox pull + SessionStart nudge.
  await postComment(pageId, `Declined by ${meLabel()}: ${reason}`);
  return { ok: true };
}

function postComment(pageId, content) {
  return notion('POST', '/v1/comments', {
    parent: { page_id: pageId },
    rich_text: [{ text: { content } }],
  });
}

// --- http plumbing -----------------------------------------------------------
function sendJson(res, status, obj) {
  const body = JSON.stringify(obj);
  res.writeHead(status, { 'Content-Type': 'application/json' });
  res.end(body);
}

function readBody(req) {
  return new Promise((resolve) => {
    let data = '';
    req.on('data', (chunk) => (data += chunk));
    req.on('end', () => {
      try {
        resolve(data ? JSON.parse(data) : {});
      } catch (_) {
        resolve({});
      }
    });
  });
}

const isValidPageId = (id) => /^[0-9a-fA-F-]{32,40}$/.test(id || '');

function serveIndex(res) {
  const file = path.join(PUBLIC_DIR, 'index.html');
  fs.readFile(file, (err, buf) => {
    if (err) {
      res.writeHead(500, { 'Content-Type': 'text/plain' });
      res.end('index.html not found');
      return;
    }
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
    res.end(buf);
  });
}

const server = http.createServer(async (req, res) => {
  try {
    const url = new URL(req.url, `http://localhost:${UI_PORT}`);
    const { pathname } = url;

    if (req.method === 'GET' && pathname === '/') return serveIndex(res);
    if (req.method === 'GET' && pathname === '/api/me') {
      return sendJson(res, 200, { name: ME.name, role: ME.role });
    }
    if (req.method === 'GET' && pathname === '/api/requests') {
      const requests = await listRequests();
      return sendJson(res, 200, { requests });
    }

    // POST /api/requests/:id/(claim|done|decline)
    const action = pathname.match(/^\/api\/requests\/([^/]+)\/(claim|done|decline)$/);
    if (req.method === 'POST' && action) {
      const pageId = decodeURIComponent(action[1]);
      const verb = action[2];
      if (!isValidPageId(pageId)) return sendJson(res, 400, { error: 'invalid page id' });
      const body = await readBody(req);

      if (verb === 'claim') {
        const out = await claimRequest(pageId);
        if (out.conflict) {
          return sendJson(res, 409, { error: `already claimed by ${out.claimedBy}` });
        }
        return sendJson(res, 200, out);
      }
      if (verb === 'done') return sendJson(res, 200, await doneRequest(pageId));
      if (verb === 'decline') {
        const reason = (body.reason || '').trim();
        if (!reason) return sendJson(res, 400, { error: 'decline reason is required' });
        return sendJson(res, 200, await declineRequest(pageId, reason));
      }
    }

    sendJson(res, 404, { error: 'not found' });
  } catch (err) {
    sendJson(res, 502, { error: err.message });
  }
});

// 127.0.0.1 only — this UI exposes a Notion-mutating API with no auth of its
// own, so it must never be reachable beyond localhost.
server.listen(UI_PORT, '127.0.0.1', () => {
  console.log(`\nAgent Requests UI → http://localhost:${UI_PORT}`);
  console.log(`Identity: ${ME.name || '(none — run the identity wizard)'} (${ME.role || '?'})`);
  console.log('Ctrl-C to stop.\n');
});
