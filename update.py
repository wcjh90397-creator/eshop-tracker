"""追蹤台灣 eShop 價格（只用 Python 標準函式庫）。

python3 update.py            更新價格 data/games.json（GitHub 每天自動執行）
python3 update.py --catalog  更新遊戲目錄 data/catalog.json（要在自己的電腦執行，
                             商店網站對雲端伺服器會要求機器人驗證）

名稱、圖片：任天堂香港商店的公開目錄（與台灣區共用遊戲編號）
台幣價格、折扣期間：任天堂價格 API（country=TW）
"""
import html
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(__file__).parent / "data" / "games.json"
CATALOG_FILE = DATA.with_name("catalog.json")
CATALOG = "https://store.nintendo.com.hk/games/all-released-games?product_list_limit=48&p={}"
PRICE = "https://api.ec.nintendo.com/v1/price?country=TW&lang=zh&ids={}"


def get(url, tries=3):
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read().decode("utf-8")
        except OSError:
            if n == tries - 1:
                raise
            time.sleep(5 * (n + 1))


def parse_catalog(page):
    out = {}
    for block in page.split('<li class="item product product-item">')[1:]:
        link = re.search(r'class="product-item-link"\s+href="[^"]*/(70\d{12})[^"]*">(.*?)</a>', block, re.S)
        if not link:
            continue
        img = re.search(r'class="product-image-photo[^"]*"\s+src="(https://[^"]+)"', block)
        rel = re.search(r"發售日期</span>\s*(\d+)\.(\d+)\.(\d+)", block)
        out[link[1]] = {
            "title": html.unescape(re.sub(r"<[^>]+>", "", link[2])).strip(),
            "img": img[1] if img else "",
            "released": "20{:0>2}-{:0>2}-{:0>2}".format(*rel.groups()) if rel else "",
        }
    return out


def fetch_catalog():
    first = get(CATALOG.format(1))
    total = max(map(int, re.findall(r'toolbar-number">(\d+)', first)), default=0)
    games = parse_catalog(first)
    for p in range(2, (total + 47) // 48 + 1):
        time.sleep(0.7)
        games.update(parse_catalog(get(CATALOG.format(p))))
    if not total or len(games) < total * 0.9:
        raise RuntimeError(f"目錄只讀到 {len(games)} / {total} 款，網頁格式可能改了")
    return games


def fetch_prices(ids):
    out = {}
    for i in range(0, len(ids), 50):
        for p in json.loads(get(PRICE.format(",".join(ids[i:i + 50]))))["prices"]:
            out[str(p["title_id"])] = p
        time.sleep(0.3)
    return out


def pct(price, regular):
    return round((1 - price / regular) * 100) if regular else 0


def apply_price(game, p, now):
    """把今天的價格併入一款遊戲的紀錄。sales 依開始時間排序，每檔特價一筆。"""
    sales = game.setdefault("sales", [])
    game["regular"] = int(float(p["regular_price"]["raw_value"]))
    game["on_sale"] = False
    d = p.get("discount_price")
    if not d or not d["start_datetime"] <= now <= d["end_datetime"]:
        return
    price = int(float(d["raw_value"]))
    game["on_sale"] = True
    same = next((s for s in sales if s["start"] == d["start_datetime"] and s["price"] == price), None)
    if same:
        same["end"] = d["end_datetime"]
    else:
        sales.append({"price": price, "regular": game["regular"], "pct": pct(price, game["regular"]),
                      "start": d["start_datetime"], "end": d["end_datetime"]})
        sales.sort(key=lambda s: s["start"])


def verdict(game):
    """回傳 (等級, 說明)。等級：buy 值得買 / ok 可以買 / wait 建議等。"""
    cur, past = game["sales"][-1], game["sales"][:-1]
    price, off = cur["price"], cur["pct"]
    if not past:
        if off >= 60:
            return "buy", "折扣很深；還沒有過去紀錄可比"
        if off >= 30:
            return "ok", "折扣不錯；還沒有過去紀錄可比"
        return "wait", "折扣偏小；還沒有過去紀錄可比"
    low = min(s["price"] for s in past)
    if price <= low:
        text = "紀錄以來新低" if price < low else "平紀錄最低價"
        return ("buy", text) if off >= 30 else ("ok", text + "，但折扣不大")
    if price <= low * 1.1:
        return "ok", f"接近紀錄最低 NT${low:,}"
    return "wait", f"曾經賣過 NT${low:,}"


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=0, sort_keys=True), "utf-8")


def main():
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if "--catalog" in sys.argv:
        games = fetch_catalog()
        save(CATALOG_FILE, {"updated": now, "games": games})
        print(f"目錄 {len(games)} 款")
        return
    old = json.loads(DATA.read_text("utf-8")) if DATA.exists() else {"since": now, "games": {}}
    games = old["games"]
    saved = json.loads(CATALOG_FILE.read_text("utf-8"))
    catalog = saved["games"]
    prices = fetch_prices(sorted(set(catalog) | set(games)))
    live = {k: p for k, p in prices.items() if p["sales_status"] == "onsale" and "regular_price" in p}
    if len(live) < max(50, len(games) * 0.5):
        raise RuntimeError(f"只有 {len(live)} 款有價格，資料異常，保留舊資料不更新")
    for k, g in games.items():
        if k not in live:
            g["on_sale"] = False
    for k, p in live.items():
        g = games.setdefault(k, {})
        g.update(catalog.get(k, {}))
        apply_price(g, p, now)
    for g in games.values():
        g["verdict"] = verdict(g) if g["on_sale"] else None
    old["updated"] = now
    old["catalog_updated"] = saved["updated"]
    save(DATA, old)
    print(f"目錄 {len(catalog)}，台灣有售 {len(live)}，特價中 {sum(g['on_sale'] for g in games.values())}")


if __name__ == "__main__":
    sys.exit(main())
