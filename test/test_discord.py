import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "python"))

from discord import discord_message, post_to_discord  # noqa: E402

EVENT = json.loads(json.loads((Path(__file__).parent / "vector.json").read_text("utf-8"))["body"])


class Answer:
    def __init__(self, status):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class DiscordTest(unittest.TestCase):
    def test_message_has_mentions_off(self):
        self.assertEqual(
            discord_message(EVENT),
            {"content": "Live now: Any% practice", "allowed_mentions": {"parse": []}},
        )

    def test_post_sends_json_with_a_user_agent_and_a_timeout(self):
        seen = {}

        def opener(request, timeout):
            seen.update(request=request, timeout=timeout)
            return Answer(204)

        self.assertTrue(post_to_discord("https://discord.com/api/webhooks/<id>/<token>", EVENT, opener))
        self.assertEqual(seen["timeout"], 5)
        self.assertEqual(seen["request"].get_header("Content-type"), "application/json")
        self.assertTrue(seen["request"].get_header("User-agent").startswith("DiscordBot ("))
        self.assertEqual(json.loads(seen["request"].data), discord_message(EVENT))

    def test_network_error_is_a_failure(self):
        def opener(request, timeout):
            raise OSError("unreachable")

        self.assertFalse(post_to_discord("https://discord.com/api/webhooks/<id>/<token>", EVENT, opener))


if __name__ == "__main__":
    unittest.main()
