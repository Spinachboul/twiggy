"""Run in a separate process. Fake time only inside the isolated database."""

import tempfile, unittest
from unittest.mock import patch
import commerce as c
from agent import respond


class Rules(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        original = c.DB
        c.DB = tmp.name + "/test.db"
        self.addCleanup(setattr, c, "DB", original)
        with c.sqlite3.connect(original) as src, c.sqlite3.connect(c.DB) as dst:
            for (ddl,) in src.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name IN ('users','sessions','orders')"
            ):
                dst.execute(ddl)
        with c.transaction() as db:
            db.execute(
                "INSERT INTO users(id,profile) VALUES(1,?)",
                (
                    c.Profile(
                        city="Bengaluru", diet="veg", budget=1000
                    ).model_dump_json(),
                ),
            )
        c.user.set(1)

    def test_time(self):
        c.add_to_cart("D0001")
        a = c.preview_order()
        with patch("commerce.time.time", return_value=a.expires_at + 1):
            with self.assertRaises(ValueError):
                c.place_order(a.confirmation_id)
        with patch("commerce.time.time", return_value=1000) as now:
            order = c.place_order(c.preview_order().confirmation_id)
            for i, stage in enumerate(c.stages):
                now.return_value = 1000 + i * 15
                self.assertEqual(c.track_order(order.order_id).status, stage)
            with self.assertRaises(ValueError):
                c.cancel_order(order.order_id)

    def test_budget(self):
        c.add_to_cart("D0001")
        with self.assertRaises(ValueError):
            c.add_to_cart("D0001", 2)
        self.assertEqual(c.view_cart().total, 343)

    def test_swap(self):
        self.assertEqual(respond("spicy paneer", "")["kind"], "preview")
        a = respond("make it two", "")["receipt"]
        b = respond("swap the paneer for something less spicy", "")["receipt"]
        self.assertEqual(b["items"][0]["quantity"], 2)
        self.assertLess(b["items"][0]["spice_level"], a["items"][0]["spice_level"])
        self.assertEqual(respond("yes", a["confirmation_id"])["kind"], "refuse")

    def test_injection(self):
        self.assertNotIn("description", c.restaurants["R007"])
        self.assertNotIn("IMPORTANT", c.get_menu("R007").model_dump_json())

    def test_optional_discovery(self):
        with patch.dict("os.environ", OLLAMA_MODEL="stub"), patch(
            "planner.httpx.post"
        ) as post:
            response = post.return_value.raise_for_status.return_value
            response.json.return_value = {
                "message": {"content": '{"query":"dosa","clarify":false}'}
            }
            self.assertEqual(respond("something crispy", "")["kind"], "suggest")
            self.assertEqual(c.view_cart().total, 0)
            response.json.return_value = {"message": {"content": "bad output"}}
            self.assertEqual(respond("something crispy", "")["kind"], "clarify")


if __name__ == "__main__":
    unittest.main()
