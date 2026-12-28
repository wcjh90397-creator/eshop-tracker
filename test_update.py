import unittest
import json

from update import apply_price, parse_details, verdict


def api(price, start, end, regular=1000):
    p = {"regular_price": {"raw_value": str(regular)}}
    if price:
        p["discount_price"] = {"raw_value": str(price), "start_datetime": start, "end_datetime": end}
    return p


class T(unittest.TestCase):
    def run_sales(self, *prices):
        g = {}
        for i, price in enumerate(prices, 1):
            apply_price(g, api(price, f"2027-0{i}-01T", f"2027-0{i}-20T"), f"2027-0{i}-05T")
        return g

    def test_same_sale_recorded_once_and_kept_after_end(self):
        g = {}
        for day in ("05", "06"):
            apply_price(g, api(500, "2027-01-01T", "2027-01-20T"), f"2027-01-{day}T")
        apply_price(g, api(None, "", ""), "2027-01-25T")
        self.assertEqual((len(g["sales"]), g["on_sale"], g["sales"][0]["pct"]), (1, False, 50))

    def test_future_sale_ignored(self):
        g = {}
        apply_price(g, api(500, "2027-02-01T", "2027-02-20T"), "2027-01-05T")
        self.assertEqual((g["on_sale"], g["sales"]), (False, []))

    def test_verdicts(self):
        for prices, want in [((300,), "buy"), ((600,), "ok"), ((900,), "wait"), ((500, 400), "buy"),
                             ((500, 500), "buy"), ((500, 540), "ok"), ((500, 700), "wait"), ((900, 850), "ok")]:
            self.assertEqual(verdict(self.run_sales(*prices))[0], want, prices)

    def page(self, desc):
        ld = json.dumps({"name": "x", "genre": "派對 / 動作", "description": desc}, ensure_ascii=False)
        rsc = json.dumps({"playerNumber": {"offlineMax": 4, "onlineMax": None}}).replace(" ", "").replace('"', '\\"')
        return f'<script type="application/ld+json">{ld}</script><script>{rsc}</script>'

    def test_details(self):
        d = parse_details(self.page("揮動Joy-Con，來做運動！"))
        self.assertEqual(d, {"genres": ["動作", "派對"], "local": 4, "online": 0, "motion": True})
        self.assertFalse(parse_details(self.page("本遊戲不支援體感操作。使用Joy-Con遊玩。"))["motion"])
        self.assertFalse(parse_details(self.page("充滿立體感的關卡"))["motion"])
        modes = '"name":"TV_MODE" "name":"TABLETOP_MODE"'
        self.assertTrue(parse_details(self.page("跳舞") + modes)["motion"])
        self.assertFalse(parse_details(self.page("跳舞") + modes + '"name":"HANDHELD_MODE"')["motion"])
        self.assertIsNone(parse_details("<html></html>"))


unittest.main()
