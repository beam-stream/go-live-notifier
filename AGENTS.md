# Instructions for coding assistants

This repository is a BEAM webhook receiver that posts to Discord when a stream starts. The
JavaScript version is in `js/`, the Python version in `python/`, and both are tested in `test/`.

## Commands

- Run the JavaScript tests: `node --test`
- Run the Python tests: `python -m unittest discover -s test`
- Start the JavaScript receiver: `node js/main.mjs`
- Start the Python receiver: `python python/main.py`

Both receivers need `BEAM_WEBHOOK_SECRET` and `DISCORD_WEBHOOK_URL` in the environment.

## Rules

- Keep secrets in the environment. Never write the signing secret or the Discord webhook URL into
  code, tests, logs, error messages or commits.
- Don't edit `test/vector.json`. It is a copy of BEAM's published test vector, and its secret is
  public test data, not a leak.
- Keep the order in the handler: limit the body size, check the timestamp and the signature over
  the raw body, and only then parse JSON. Never skip or weaken verification, not even for a test.
  Tests sign their requests with the test vector's secret instead.
- Compare signatures only with the constant-time functions already used (`timingSafeEqual` in
  JavaScript, `hmac.compare_digest` in Python).
- Keep both versions working the same way, and change their tests with them.
- Add no dependency without a clear need. If you add one, list it and its license in
  `THIRD-PARTY.md`.

## Docs

- This sample's guide: https://developers.beamstream.gg/docs/guides/go-live-notifier
- Webhooks and verification: https://developers.beamstream.gg/docs/reference/events/webhooks
- Events and their fields: https://developers.beamstream.gg/docs/reference/events/
