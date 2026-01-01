# BEAM go-live notifier

Posts a message to a Discord channel when a BEAM channel starts a stream. It is a small webhook
receiver: BEAM sends it a `stream.started` event, it checks the signature, and it posts
`Live now: <stream title>` to a Discord webhook. There are two versions that do the same thing, one
in JavaScript and one in Python. Neither has any dependencies.

Guide: https://developers.beamstream.gg/docs/guides/go-live-notifier

## What you need

- Node.js 22 or later, or Python 3.12 or later.
- A BEAM app, from https://developers.beamstream.gg.
- A webhook URL for your Discord channel, which you create in Discord.
- A public HTTPS address for the receiver. BEAM sends webhooks only to `https` URLs on port 443 or
  8443, so run the receiver behind a reverse proxy or tunnel that terminates TLS and forwards to
  it.

## Set up

1. On your app's **Webhooks** page, add an endpoint with your public HTTPS URL, the event type
   `stream.started` and the channels to follow. Copy the signing secret (`beam_whsec_...`). It is
   shown only once.
2. Set two environment variables. Both are secrets: keep them out of your code and out of git.
   - `BEAM_WEBHOOK_SECRET`: the signing secret.
   - `DISCORD_WEBHOOK_URL`: the Discord webhook URL.
3. Start one version:
   - JavaScript: `node js/main.mjs`
   - Python: `python python/main.py`

The receiver listens on `127.0.0.1:8080`. Set `HOST` and `PORT` to change that.

## Before your app is Live

While your app is Testing, try it in test mode: use a test-mode endpoint and its secret, and send a
simulated `stream.started` event from the app's **Test events** page. In live mode, a Testing app
can be allowed only on channels of your organization's members and test users, and it receives
real events only from channels it is allowed on.

## What it does with each request

- It accepts at most 64 KiB of body. A larger body gets `400`.
- It checks the signature over the raw body, before it parses any JSON, and refuses a timestamp
  more than five minutes from its clock. Either failure gets `401`.
- For `stream.started`, it posts to Discord with mentions switched off, so a stream title cannot
  ping `@everyone`. If Discord does not answer with success within five seconds, the receiver
  answers `502`, and BEAM retries the delivery later.
- It posts each event once. BEAM sends a retry with the same `webhook-id`, and the receiver
  remembers the last 1000 ids it posted, in memory only, so a restart forgets them.
- Any other event type gets `204` and nothing is posted.

## Tests

- JavaScript: `node --test`
- Python: `python -m unittest discover -s test`

The tests use BEAM's published webhook test vector. `test/vector.json` is a copy of it.

## More

- Webhooks and signature verification: https://developers.beamstream.gg/docs/reference/events/webhooks
- Questions and bug reports: open an issue on this repository, or email developers@beamstream.gg.

## License

MIT. See `LICENSE`.
