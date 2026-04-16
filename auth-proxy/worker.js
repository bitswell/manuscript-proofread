/**
 * Cloudflare Worker — GitHub Device Flow OAuth Proxy
 *
 * Proxies the two GitHub endpoints that lack CORS support:
 *   POST /login/device/code
 *   POST /login/oauth/access_token
 *
 * Deploy:
 *   1. npm create cloudflare@latest -- auth-proxy
 *   2. Replace src/index.js with this file
 *   3. npx wrangler deploy
 *
 * Or paste directly into the Cloudflare dashboard:
 *   Workers & Pages → Create → "Hello World" → paste this code → Deploy
 */

const GITHUB_DEVICE_CODE_URL = 'https://github.com/login/device/code';
const GITHUB_ACCESS_TOKEN_URL = 'https://github.com/login/oauth/access_token';

function corsHeaders(origin) {
  return {
    'Access-Control-Allow-Origin': origin || '*',
    'Access-Control-Allow-Methods': 'POST, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type',
    'Access-Control-Max-Age': '86400',
  };
}

async function handleRequest(request, env) {
  const url = new URL(request.url);
  const origin = request.headers.get('Origin') || '*';

  // CORS preflight
  if (request.method === 'OPTIONS') {
    return new Response(null, { status: 204, headers: corsHeaders(origin) });
  }

  if (request.method !== 'POST') {
    return new Response('Method not allowed', { status: 405, headers: corsHeaders(origin) });
  }

  let targetUrl;
  if (url.pathname === '/login/device/code') {
    targetUrl = GITHUB_DEVICE_CODE_URL;
  } else if (url.pathname === '/login/oauth/access_token') {
    targetUrl = GITHUB_ACCESS_TOKEN_URL;
  } else {
    return new Response('Not found', { status: 404, headers: corsHeaders(origin) });
  }

  // Forward the request body to GitHub
  const body = await request.text();

  const ghResponse = await fetch(targetUrl, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Accept': 'application/json',
    },
    body: body,
  });

  const ghBody = await ghResponse.text();

  return new Response(ghBody, {
    status: ghResponse.status,
    headers: {
      ...corsHeaders(origin),
      'Content-Type': 'application/json',
    },
  });
}

export default {
  fetch: handleRequest,
};
