import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { discordMessage, postToDiscord } from '../js/discord.mjs'

const vector = JSON.parse(
  readFileSync(new URL('./vector.json', import.meta.url), 'utf8'),
)
const event = JSON.parse(vector.body)
const url = 'https://discord.com/api/webhooks/<id>/<token>'

test('the post is JSON, with a user agent and a timeout', async () => {
  let seen
  const post = async (to, init) => {
    seen = { to, init }
    return { ok: true }
  }
  assert.equal(await postToDiscord(post, url, event), true)
  assert.equal(seen.to, url)
  assert.equal(seen.init.headers['Content-Type'], 'application/json')
  assert.match(seen.init.headers['User-Agent'], /^DiscordBot \(/)
  assert.ok(seen.init.signal instanceof AbortSignal)
  assert.deepEqual(JSON.parse(seen.init.body), discordMessage(event))
})

test('the Discord post times out after five seconds', async (t) => {
  const timeouts = []
  const timeout = AbortSignal.timeout
  t.mock.method(AbortSignal, 'timeout', (ms) => {
    timeouts.push(ms)
    return timeout.call(AbortSignal, ms)
  })
  await postToDiscord(async () => ({ ok: true }), url, event)
  assert.deepEqual(timeouts, [5000])
})

test('a network error or a non-2xx answer is a failure', async () => {
  const fails = async () => {
    throw new TypeError('fetch failed')
  }
  assert.equal(await postToDiscord(fails, url, event), false)
  assert.equal(
    await postToDiscord(async () => ({ ok: false }), url, event),
    false,
  )
})
