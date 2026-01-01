import base64
import contextlib
import hashlib
import hmac
import http.client
import io
import json
import select
import socket
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "python"))

from discord import post_to_discord  # noqa: E402
from notify import make_server  # noqa: E402
from verify import isFresh, verifySignature  # noqa: E402

VECTOR = json.loads((Path(__file__).parent / "vector.json").read_text("utf-8"))
SECRET = VECTOR["secret"]
ID = VECTOR["id"]
TIMESTAMP = VECTOR["timestamp"]
BODY = VECTOR["body"].encode()
SIGNATURE = VECTOR["signature"]
SIGNED = {"webhook-id": ID, "webhook-signature": SIGNATURE}
URL = "https://discord.com/api/webhooks/<id>/<token>"


def sign(raw, id=ID):
    key = base64.b64decode(SECRET[len("beam_whsec_"):])
    mac = hmac.new(key, f"{id}.{TIMESTAMP}.".encode() + raw, hashlib.sha256)
    return "v1," + base64.b64encode(mac.digest()).decode()


class VerifyTest(unittest.TestCase):
    def test_vector_verifies(self):
        self.assertTrue(verifySignature(SECRET, ID, str(TIMESTAMP), BODY, SIGNATURE))

    def test_changed_body_byte_does_not_verify(self):
        tampered = BODY.replace(b"Any%", b"Any!")
        self.assertFalse(verifySignature(SECRET, ID, str(TIMESTAMP), tampered, SIGNATURE))

    def test_rotation_header_verifies_on_second_signature(self):
        header = VECTOR["rotation"]["header"]
        self.assertTrue(verifySignature(SECRET, ID, str(TIMESTAMP), BODY, header))

    def test_other_version_does_not_verify(self):
        v2 = SIGNATURE.replace("v1,", "v2,")
        self.assertFalse(verifySignature(SECRET, ID, str(TIMESTAMP), BODY, v2))

    def test_empty_key_secret_rejects_every_signature(self):
        mac = hmac.new(b"", f"{ID}.{TIMESTAMP}.".encode() + BODY, hashlib.sha256)
        forged = "v1," + base64.b64encode(mac.digest()).decode()
        for secret in ("", "beam_whsec_"):
            self.assertFalse(verifySignature(secret, ID, str(TIMESTAMP), BODY, forged))

    def test_ten_minutes_away_is_not_fresh(self):
        self.assertTrue(isFresh(str(TIMESTAMP), TIMESTAMP))
        self.assertFalse(isFresh(str(TIMESTAMP), TIMESTAMP + 600))
        self.assertFalse(isFresh(str(TIMESTAMP), TIMESTAMP - 600))


class HandlerTest(unittest.TestCase):
    def serve(self, now=TIMESTAMP, discord_ok=True, delay=0, url=URL, opener=None, **options):
        self.posts = []

        def post(url, event):
            self.posts.append(event)
            time.sleep(delay)
            return post_to_discord(url, event, opener) if opener else discord_ok

        server = make_server(("127.0.0.1", 0), SECRET, url, post=post, now=lambda: now, **options)
        server.RequestHandlerClass.log_message = lambda *args: None
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_address[1]

    def send(self, headers, raw=BODY, timeout=5):
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/",
            data=raw,
            headers={"webhook-timestamp": str(TIMESTAMP), **headers},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as answer:
                return answer.status
        except urllib.error.HTTPError as error:
            return error.code

    def test_stream_started_posts_once(self):
        self.serve()
        self.assertEqual(self.send(SIGNED), 204)
        self.assertEqual(self.send(SIGNED), 204)
        self.assertEqual([e["data"]["object"]["title"] for e in self.posts], ["Any% practice"])

    def test_two_copies_arriving_at_once_post_once(self):
        self.serve(delay=0.2)
        answers = []

        def send_copy():
            answers.append(self.send(SIGNED))

        copies = [threading.Thread(target=send_copy) for _ in range(2)]
        for copy in copies:
            copy.start()
        for copy in copies:
            copy.join()
        self.assertEqual(answers, [204, 204])
        self.assertEqual(len(self.posts), 1)

    def test_unsigned_tampered_or_stale_is_refused(self):
        self.serve()
        self.assertEqual(self.send({"webhook-id": ID}), 401)
        self.assertEqual(self.send(SIGNED, BODY.replace(b"Any%", b"Any!")), 401)
        self.assertEqual(self.posts, [])
        self.serve(now=TIMESTAMP + 600)
        self.assertEqual(self.send(SIGNED), 401)
        self.assertEqual(self.posts, [])

    def test_body_over_64_kib_is_refused(self):
        self.serve()
        self.assertEqual(self.send(SIGNED, BODY + b" " * 64 * 1024), 400)
        self.assertEqual(self.posts, [])

    def test_non_ascii_digit_content_length_is_refused(self):
        self.serve()
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as conn:
            conn.sendall(b"POST / HTTP/1.1\r\nHost: x\r\nContent-Length: \xb2\r\n\r\n")
            self.assertEqual(conn.recv(64).split(b" ")[1], b"400")

    def test_other_event_type_posts_nothing(self):
        self.serve()
        raw = BODY.replace(b"stream.started", b"stream.ended")
        self.assertEqual(self.send({"webhook-id": ID, "webhook-signature": sign(raw)}, raw), 204)
        self.assertEqual(self.posts, [])

    def test_signed_null_body_posts_nothing(self):
        self.serve()
        self.assertEqual(self.send({"webhook-id": ID, "webhook-signature": sign(b"null")}, b"null"), 204)
        self.assertEqual(self.posts, [])

    def test_failed_discord_post_answers_502(self):
        self.serve(discord_ok=False)
        self.assertEqual(self.send(SIGNED), 502)

    def test_retry_after_failed_discord_post_posts_again(self):
        self.serve(discord_ok=False)
        self.assertEqual(self.send(SIGNED), 502)
        self.assertEqual(self.send(SIGNED), 502)
        self.assertEqual(len(self.posts), 2)

    def test_discord_post_that_raises_answers_502_and_logs_no_url(self):
        def opener(request, timeout):
            raise http.client.BadStatusLine("")

        # With no scheme, building the request raises ValueError.
        for url in (URL, "discord.com/api/webhooks/<id>/<token>"):
            with self.subTest(url=url), contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.serve(url=url, opener=opener)
                self.assertEqual(self.send(SIGNED), 502)
                self.assertEqual(self.send(SIGNED), 502)
                self.assertEqual(len(self.posts), 2)
                self.assertNotIn(url, stderr.getvalue())

    def test_only_last_1000_ids_are_remembered(self):
        self.serve()

        def send_id(n):
            id = f"evt_{n}"
            return self.send({"webhook-id": id, "webhook-signature": sign(BODY, id)})

        for n in range(1000):
            self.assertEqual(send_id(n), 204)
        self.assertEqual(send_id(0), 204)
        self.assertEqual(len(self.posts), 1000)
        self.assertEqual(send_id(1000), 204)
        self.assertEqual(send_id(1), 204)
        self.assertEqual(len(self.posts), 1001)
        self.assertEqual(send_id(0), 204)
        self.assertEqual(len(self.posts), 1002)

    def test_slow_client_does_not_hold_up_other_deliveries(self):
        self.serve()
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as slow:
            slow.sendall(b"POST / HTTP/1.1\r\nHost: x\r\nContent-Length: 100\r\n\r\nx")
            self.assertEqual(self.send(SIGNED, timeout=2), 204)

    def test_whole_request_must_arrive_within_the_limit(self):
        self.serve(request_seconds=0.5)
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as slow:
            slow.sendall(b"POST / HTTP/1.1\r\nHost: x\r\nContent-Length: 100\r\n\r\n")
            started = time.monotonic()
            answer = b"open"
            try:
                # One byte every 0.2 s keeps each read under the limit, but not the whole request.
                while answer and time.monotonic() - started < 3:
                    if select.select([slow], [], [], 0.2)[0]:
                        answer = slow.recv(64)
                    else:
                        slow.sendall(b"x")
            except ConnectionError:
                answer = b""
            self.assertEqual(answer, b"")
            self.assertLess(time.monotonic() - started, 2)


if __name__ == "__main__":
    unittest.main()
