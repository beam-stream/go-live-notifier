import { createServer } from 'node:http'
import { createHandler } from './notify.mjs'

// Both values are secrets: they come from the environment and are never logged.
const secret = process.env.BEAM_WEBHOOK_SECRET
const discordUrl = process.env.DISCORD_WEBHOOK_URL
if (!secret || !discordUrl) {
  console.error('Set BEAM_WEBHOOK_SECRET and DISCORD_WEBHOOK_URL.')
  process.exit(1)
}
const port = Number(process.env.PORT ?? 8080)
const host = process.env.HOST ?? '127.0.0.1'
const server = createServer(createHandler({ secret, discordUrl }))
server.requestTimeout = 10_000
server.listen(port, host, () => console.log(`Listening on ${host}:${port}`))
