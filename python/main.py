import os
import sys

from notify import make_server

# Both values are secrets: they come from the environment and are never logged.
secret = os.environ.get("BEAM_WEBHOOK_SECRET")
discord_url = os.environ.get("DISCORD_WEBHOOK_URL")
if not secret or not discord_url:
    sys.exit("Set BEAM_WEBHOOK_SECRET and DISCORD_WEBHOOK_URL.")
host = os.environ.get("HOST", "127.0.0.1")
port = int(os.environ.get("PORT", "8080"))
print(f"Listening on {host}:{port}")
make_server((host, port), secret, discord_url).serve_forever()
