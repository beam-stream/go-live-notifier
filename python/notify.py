import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from discord import post_to_discord
from verify import isFresh, verifySignature

MAX_BODY_BYTES = 64 * 1024
REQUEST_SECONDS = 10


def make_server(address, secret, discord_url, **options):
    # One thread per request, so a slow client cannot hold up other deliveries.
    return ThreadingHTTPServer(address, make_handler(secret, discord_url, **options))


def make_handler(
    secret, discord_url, post=post_to_discord, now=time.time, request_seconds=REQUEST_SECONDS
):
    seen = {}
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            # The whole request must arrive in time, however slowly a client sends it.
            self.deadline = threading.Timer(request_seconds, self.cut)
            self.deadline.daemon = True
            self.deadline.start()

        def cut(self):
            try:
                self.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        def finish(self):
            self.deadline.cancel()
            super().finish()

        def do_POST(self):
            length = self.headers.get("Content-Length", "")
            if not (length.isascii() and length.isdigit()) or int(length) > MAX_BODY_BYTES:
                return self.answer(400)
            raw = self.rfile.read(int(length))
            self.deadline.cancel()
            if len(raw) < int(length):
                return
            id = self.headers.get("webhook-id")
            timestamp = self.headers.get("webhook-timestamp")
            signature = self.headers.get("webhook-signature")
            verified = (
                None not in (id, timestamp, signature)
                and isFresh(timestamp, now())
                and verifySignature(secret, id, timestamp, raw, signature)
            )
            if not verified:
                return self.answer(401)
            try:
                event = json.loads(raw)
            except ValueError:
                return self.answer(400)
            # A retry keeps its webhook-id, so an id already posted or still posting is skipped.
            if isinstance(event, dict) and event.get("type") == "stream.started":
                with lock:
                    if id in seen:
                        return self.answer(204)
                    seen[id] = True
                if not post(discord_url, event):
                    with lock:
                        seen.pop(id, None)
                    return self.answer(502)
                with lock:
                    if len(seen) > 1000:
                        del seen[next(iter(seen))]
            self.answer(204)

        def answer(self, status):
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()

    return Handler
