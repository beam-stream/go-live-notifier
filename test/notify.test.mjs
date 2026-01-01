import assert from 'node:assert/strict'
import { createHmac } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { Readable } from 'node:stream'
import { test } from 'node:test'
import { createHandler } from '../js/notify.mjs'
import { isFresh, verifySignature } from '../js/verify.mjs'

const vector = JSON.parse(
  readFileSync(new URL('./vector.json', import.meta.url), 'utf8'),
)
const { secret, id, timestamp, body, signature } = vector

test('the test vector verifies', () => {
  assert.equal(verifySignature(secret, id, timestamp, body, signature), true)
})

test('a changed body byte does not verify', () => {
  const tampered = body.replace('Any%', 'Any!')
  assert.equal(
    verifySignature(secret, id, timestamp, tampered, signature),
    false,
  )
})

test('a rotation header verifies on its second signature', () => {
  const { header } = vector.rotation
  assert.equal(verifySignature(secret, id, timestamp, body, header), true)
})

test('a signature with another version does not verify', () => {
  const v2 = signature.replace('v1,', 'v2,')
  assert.equal(verifySignature(secret, id, timestamp, body, v2), false)
})

test('a signing secret that decodes to an empty key rejects every signature', () => {
  const mac = createHmac('sha256', Buffer.alloc(0))
  const forged = `v1,${mac.update(`${id}.${timestamp}.${body}`).digest('base64')}`
  for (const empty of ['', 'beam_whsec_'])
    assert.equal(verifySignature(empty, id, timestamp, body, forged), false)
})

test('a timestamp ten minutes away either way is not fresh', () => {
  assert.equal(isFresh(String(timestamp), timestamp), true)
  assert.equal(isFresh(String(timestamp), timestamp + 600), false)
  assert.equal(isFresh(String(timestamp), timestamp - 600), false)
})

const sign = (eventId, raw) => {
  const key = Buffer.from(secret.slice('beam_whsec_'.length), 'base64')
  const mac = createHmac('sha256', key).update(`${eventId}.${timestamp}.${raw}`)
  return `v1,${mac.digest('base64')}`
}

async function withServer(options, run) {
  const posts = []
  const post = async (url, init) => {
    posts.push({ url, message: JSON.parse(init.body) })
    await new Promise((resolve) => setTimeout(resolve, options.delay ?? 0))
    return { ok: options.discordOk ?? true }
  }
  const handler = createHandler({
    secret,
    discordUrl: 'https://discord.com/api/webhooks/<id>/<token>',
    post,
    now: () => options.now ?? timestamp,
  })
  const server = createServer(handler).listen(0, '127.0.0.1')
  await new Promise((resolve) => server.once('listening', resolve))
  const send = (headers, raw = body) =>
    fetch(`http://127.0.0.1:${server.address().port}/`, {
      method: 'POST',
      headers: { 'webhook-timestamp': String(timestamp), ...headers },
      body: raw,
      signal: AbortSignal.timeout(2000),
    }).then((answer) => answer.status)
  try {
    await run(send, posts)
  } finally {
    server.closeAllConnections()
    server.close()
  }
}

const signed = { 'webhook-id': id, 'webhook-signature': signature }

test('a stream.started delivery posts once to Discord, with mentions off', async () => {
  await withServer({}, async (send, posts) => {
    assert.equal(await send(signed), 204)
    assert.equal(await send(signed), 204)
    assert.deepEqual(
      posts.map((p) => p.message),
      [{ content: 'Live now: Any% practice', allowed_mentions: { parse: [] } }],
    )
  })
})

test('two copies of a delivery arriving at once post once', async () => {
  await withServer({ delay: 50 }, async (send, posts) => {
    assert.deepEqual(
      await Promise.all([send(signed), send(signed)]),
      [204, 204],
    )
    assert.equal(posts.length, 1)
  })
})

test("after a failed Discord post, BEAM's retry posts again", async () => {
  await withServer({ discordOk: false }, async (send, posts) => {
    assert.equal(await send(signed), 502)
    assert.equal(await send(signed), 502)
    assert.equal(posts.length, 2)
  })
})

test('only the last 1000 ids are remembered', async () => {
  let posts = 0
  const handler = createHandler({
    secret,
    discordUrl: 'https://discord.com/api/webhooks/<id>/<token>',
    post: async () => {
      posts++
      return { ok: true }
    },
    now: () => timestamp,
  })
  // The handler is called directly: a thousand HTTP requests take seconds.
  const sendId = (n) =>
    new Promise((resolve) => {
      const req = Readable.from([Buffer.from(body)])
      req.method = 'POST'
      req.headers = {
        'webhook-id': `evt_${n}`,
        'webhook-timestamp': String(timestamp),
        'webhook-signature': sign(`evt_${n}`, body),
      }
      handler(req, { writeHead: (status) => ({ end: () => resolve(status) }) })
    })
  for (let n = 0; n < 1000; n++) assert.equal(await sendId(n), 204)
  assert.equal(await sendId(0), 204)
  assert.equal(posts, 1000)
  assert.equal(await sendId(1000), 204)
  assert.equal(await sendId(1), 204)
  assert.equal(posts, 1001)
  assert.equal(await sendId(0), 204)
  assert.equal(posts, 1002)
})

test('a signed body of null is accepted and posts nothing', async () => {
  const headers = { 'webhook-id': id, 'webhook-signature': sign(id, 'null') }
  await withServer({}, async (send, posts) => {
    assert.equal(await send(headers, 'null'), 204)
    assert.equal(posts.length, 0)
  })
})

test('an unsigned, tampered or stale delivery is refused and posts nothing', async () => {
  await withServer({}, async (send, posts) => {
    assert.equal(await send({ 'webhook-id': id }), 401)
    assert.equal(await send(signed, body.replace('Any%', 'Any!')), 401)
    assert.equal(posts.length, 0)
  })
  await withServer({ now: timestamp + 600 }, async (send, posts) => {
    assert.equal(await send(signed), 401)
    assert.equal(posts.length, 0)
  })
})

test('a body over 64 KiB is refused', async () => {
  await withServer({}, async (send, posts) => {
    assert.equal(await send(signed, body + ' '.repeat(64 * 1024)), 400)
    assert.equal(posts.length, 0)
  })
})

test('another event type is accepted and posts nothing', async () => {
  const raw = body.replace('stream.started', 'stream.ended')
  const headers = { 'webhook-id': id, 'webhook-signature': sign(id, raw) }
  await withServer({}, async (send, posts) => {
    assert.equal(await send(headers, raw), 204)
    assert.equal(posts.length, 0)
  })
})

test('a failed Discord post answers 502, so BEAM retries', async () => {
  await withServer({ discordOk: false }, async (send) => {
    assert.equal(await send(signed), 502)
  })
})
