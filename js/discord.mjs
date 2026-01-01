const USER_AGENT =
  'DiscordBot (https://github.com/beam-stream/go-live-notifier, 1.0.0)'

export function discordMessage(event) {
  const title = String(event.data?.object?.title ?? '').slice(0, 1800)
  // Mentions are switched off, so a stream title cannot ping @everyone.
  return { content: `Live now: ${title}`, allowed_mentions: { parse: [] } }
}

export async function postToDiscord(post, discordUrl, event) {
  try {
    const answer = await post(discordUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'User-Agent': USER_AGENT },
      body: JSON.stringify(discordMessage(event)),
      signal: AbortSignal.timeout(5000),
    })
    return answer.ok
  } catch {
    return false
  }
}
