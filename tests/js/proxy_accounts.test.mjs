// The /api proxy and accounts: only our cookies go through, the browser's real Origin goes with them, and the answer's
// cookies and Cache-Control come back untouched. Run: node --test tests/js/proxy_accounts.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import https from 'node:https';
import { createRequire } from 'node:module';
import { PassThrough } from 'node:stream';

const proxy = createRequire(import.meta.url)('../../api/proxy.js');

const send = (headers, answer = { 'cache-control': 'private, no-store' }) => {
  let sent;
  const got = {};
  const real = https.request;
  https.request = (options, onResponse) => {
    sent = options;
    const body = new PassThrough();
    Object.assign(body, { statusCode: 200, headers: answer });
    onResponse(body);
    return { on() {}, end() {}, setHeader() {} };
  };
  const res = Object.assign(new PassThrough(), { setHeader: (k, v) => { got[k.toLowerCase()] = v; } });
  try { proxy({ url: '/api/account/me', method: 'GET', headers: { host: 'hindsightcricket.com', ...headers } }, res); } finally { https.request = real; }
  return { sent, got };
};

test('only hs_ cookies are forwarded', () => {
  const { sent } = send({ cookie: '_ga=1; __Host-hs_session=abc; other=2; hs_signin=x; not_hs_y=3' });
  assert.equal(sent.headers.Cookie, '__Host-hs_session=abc; hs_signin=x');
  assert.equal('Cookie' in send({ cookie: '_ga=1' }).sent.headers, false);
  assert.equal('Cookie' in send({}).sent.headers, false);
});

test("the browser's own origin is passed, and can't be chosen by the page", () => {
  const { sent } = send({ origin: 'https://evil.example', 'x-browser-origin': 'https://hindsightcricket.com' });
  assert.equal(sent.headers['X-Browser-Origin'], 'https://evil.example');
  assert.equal(send({ 'x-browser-origin': 'https://hindsightcricket.com' }).sent.headers['X-Browser-Origin'], '');
});

test('cookies and no-store come back', () => {
  const { got } = send({}, { 'cache-control': 'private, no-store', 'set-cookie': ['a=1; HttpOnly', 'b=2'] });
  assert.deepEqual(got['set-cookie'], ['a=1; HttpOnly', 'b=2']);
  assert.equal(got['cache-control'], 'private, no-store');
});
