import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from box_client import connector_status, upload_packet
from matcher import rank_matches, redact, reveal_allowed, score_pair

WANT = {
    "id": "want_one",
    "side": "want",
    "category": "packaging",
    "place": "North City",
    "budget": "medium",
    "timeline": "soon",
    "language": "English",
    "summary": "Bakery wants packaging, write to mira@example.com or call +44 7700 900123",
    "private_name": "Mira Lane",
    "private_contact": "sealed",
    "trust": "Three shops trading, manager reference ready, budget approved.",
}
OFFER = {
    "id": "offer_one",
    "side": "offer",
    "category": "packaging",
    "place": "North City",
    "budget": "medium",
    "timeline": "soon",
    "language": "English",
    "summary": "Maker offers packaging runs",
    "private_name": "Jonas Reed",
    "private_contact": "sealed",
    "trust": "Workshop photos ready, cafe references ready, samples in stock.",
}


class MatcherTests(unittest.TestCase):
    def test_perfect_match_scores_one_hundred(self):
        match = score_pair(WANT, OFFER)
        self.assertEqual(match["score"], 100)
        self.assertTrue(match["reasons"])

    def test_ranking_puts_best_first(self):
        weak = dict(OFFER, id="offer_weak", category="training", place="Far Town")
        matches = rank_matches([WANT, weak, OFFER])
        self.assertEqual(matches[0]["offer_id"], "offer_one")

    def test_redaction_removes_email_and_phone(self):
        cleaned = redact(WANT["summary"])
        self.assertNotIn("mira@example.com", cleaned)
        self.assertNotIn("7700", cleaned)
        self.assertIn("[redacted email]", cleaned)

    def test_public_card_masks_name_and_contact(self):
        match = score_pair(WANT, OFFER)
        self.assertEqual(match["want"]["masked_name"], "M*** L***")
        self.assertEqual(match["want"]["masked_contact"], "sealed contact")

    def test_consent_gate_needs_all_three(self):
        self.assertFalse(reveal_allowed(True, True, False))
        self.assertFalse(reveal_allowed(True, False, True))
        self.assertTrue(reveal_allowed(True, True, True))


class BoxTests(unittest.TestCase):
    def setUp(self):
        os.environ.pop("BOX_GATEWAY_URL", None)
        os.environ.pop("SPRITES_BOX_GATEWAY_URL", None)

    def test_local_fallback_is_honest(self):
        status = connector_status()
        self.assertFalse(status["configured"])
        with tempfile.TemporaryDirectory() as folder:
            result = upload_packet("packet text", "packet.txt", folder)
            self.assertTrue(result["ok"])
            self.assertEqual(result["label"], "local packet saved")
            self.assertEqual(result["file_id"], "")
            self.assertTrue(Path(result["path"]).exists())


if __name__ == "__main__":
    unittest.main()


class SecurityFixTests(unittest.TestCase):
    def test_consent_gate_rejects_string_false(self):
        self.assertFalse(reveal_allowed("false", "false", "false"))
        self.assertFalse(reveal_allowed(1, 1, 1))

    def test_redaction_covers_link_handle_and_obfuscated_email(self):
        cleaned = redact("see https://example.com/x and @secret_handle or mira at example dot com")
        self.assertNotIn("example.com/x", cleaned)
        self.assertNotIn("secret_handle", cleaned)
        self.assertNotIn("mira at example", cleaned)

    def test_public_fields_are_redacted(self):
        card = dict(WANT, category="mail mira@example.com", place="www.example.com")
        match = score_pair(card, dict(OFFER, category=card["category"], place=card["place"]))
        self.assertNotIn("mira@example.com", str(match))
        self.assertNotIn("www.example.com", str(match))

    def test_box_filename_cannot_traverse(self):
        from box_client import safe_filename
        self.assertEqual(safe_filename("../../etc/passwd"), "passwd")
        self.assertNotIn("/", safe_filename('a"b\n.txt'))

    def test_gateway_scheme_guard(self):
        from box_client import gateway_allowed
        self.assertTrue(gateway_allowed("https://gateway.example.com/box"))
        self.assertTrue(gateway_allowed("http://127.0.0.1:9000/box"))
        self.assertFalse(gateway_allowed("http://169.254.169.254/latest"))
        self.assertFalse(gateway_allowed("file:///etc/passwd"))

    def test_gateway_without_file_id_is_not_claimed(self):
        import box_client
        os.environ["BOX_GATEWAY_URL"] = "https://gateway.example.com/box"
        original = box_client.urllib.request.urlopen
        class FakeResponse:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return b'{"entries": []}'
        box_client.urllib.request.urlopen = lambda request, timeout=20: FakeResponse()
        try:
            result = upload_packet("packet", "packet.txt", tempfile.gettempdir())
        finally:
            box_client.urllib.request.urlopen = original
            os.environ.pop("BOX_GATEWAY_URL", None)
        self.assertFalse(result["ok"])
        self.assertEqual(result["file_id"], "")

    def test_post_guard_and_reset_gate(self):
        import app
        good = {"Content-Type": "application/json", "X-Sealed-Request": "1", "Origin": "https://demo.example.com", "Host": "demo.example.com"}
        bad_origin = dict(good, Origin="https://evil.example.com")
        self.assertTrue(app.post_guard_ok(good))
        self.assertFalse(app.post_guard_ok(bad_origin))
        self.assertFalse(app.post_guard_ok({"Content-Type": "text/plain", "X-Sealed-Request": "1"}))
        os.environ.pop("ALLOW_SEED_RESET", None)
        self.assertFalse(app.reset_allowed())


class BeyondTomorrowUpdateTests(unittest.TestCase):
    def test_opportunity_desk_groups_work_lanes(self):
        import app
        lanes = app.opportunity_desk({"cards": [WANT, OFFER]})
        self.assertEqual(lanes[0]["category"], "packaging")
        self.assertEqual(lanes[0]["best_score"], 100)
        self.assertEqual(lanes[0]["strong_matches"], 1)
        self.assertIn("sealed room", lanes[0]["next_action"])

    def test_packet_summary_export_is_masked_and_redacted(self):
        import app
        match = score_pair(WANT, OFFER)
        summary = app.packet_summary(match, WANT, OFFER)
        self.assertIn("exportable packet summary", summary)
        self.assertNotIn("Mira Lane", summary)
        self.assertNotIn("Jonas Reed", summary)
        self.assertNotIn("mira@example.com", summary)
        self.assertIn("names and contacts are not included", summary)

    def test_judge_seed_has_future_of_work_pair(self):
        import app
        state = app.load_seed()
        lanes = app.opportunity_desk(state)
        community = [lane for lane in lanes if lane["category"] == "community work"]
        self.assertEqual(len(community), 1)
        self.assertEqual(community[0]["best_score"], 100)
        self.assertEqual(community[0]["wants"], 1)
        self.assertEqual(community[0]["offers"], 1)
