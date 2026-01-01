import json
import urllib.request

USER_AGENT = "DiscordBot (https://github.com/beam-stream/go-live-notifier, 1.0.0)"


def discord_message(event):
    stream = (event.get("data") or {}).get("object") or {}
    title = str(stream.get("title") or "")[:1800]
    # Mentions are switched off, so a stream title cannot ping @everyone.
    return {"content": f"Live now: {title}", "allowed_mentions": {"parse": []}}


def post_to_discord(discord_url, event, opener=urllib.request.urlopen):
    # Any failure returns False and prints nothing: an error message can hold the secret URL.
    try:
        request = urllib.request.Request(
            discord_url,
            data=json.dumps(discord_message(event)).encode(),
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
            method="POST",
        )
        with opener(request, timeout=5) as answer:
            return 200 <= answer.status < 300
    except Exception:
        return False
