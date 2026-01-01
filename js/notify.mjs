import { postToDiscord } from './discord.mjs'
import { isFresh, verifySignature } from './verify.mjs'

const MAX_BODY_BYTES = 64 * 1024

export function createHandler({
  secret,
  discordUrl,
  post = fetch,
  now = () => Date.now() / 1000,
}) {
  const seen = new Set()
  return (req, res) => {
    const chunks = []
    let size = 0
    req.on('data', (chunk) => {
      size += chunk.length
      if (size <= MAX_BODY_BYTES) chunks.push(chunk)
    })
    req.on('end', async () => {
      const { headers } = req
      const id = headers['webhook-id']
      const timestamp = headers['webhook-timestamp']
      const signature = headers['webhook-signature']
      const raw = Buffer.concat(chunks)
      if (req.method !== 'POST' || size > MAX_BODY_BYTES)
        return res.writeHead(400).end()
      const verified =
        [id, timestamp, signature].every((h) => typeof h === 'string') &&
        isFresh(timestamp, now()) &&
        verifySignature(secret, id, timestamp, raw, signature)
      if (!verified) return res.writeHead(401).end()
      let event
      try {
        event = JSON.parse(raw.toString('utf8'))
      } catch {
        return res.writeHead(400).end()
      }
      // A retry keeps its webhook-id, so an id already posted or still posting is skipped.
      if (event?.type === 'stream.started' && !seen.has(id)) {
        seen.add(id)
        if (!(await postToDiscord(post, discordUrl, event))) {
          seen.delete(id)
          return res.writeHead(502).end()
        }
        if (seen.size > 1000) seen.delete(seen.values().next().value)
      }
      res.writeHead(204).end()
    })
  }
}
