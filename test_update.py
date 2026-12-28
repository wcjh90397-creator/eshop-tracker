import unittest
from update import apply_price, verdict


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


unittest.main()
