import json
import os
import re
from datetime import datetime, timezone
from playwright.sync_api import sync_playwright

OUT_PATH = "data/set.json"
URL = "https://www.set.or.th/en/home"

def load_existing():
    if os.path.exists(OUT_PATH):
        try:
            with open(OUT_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"symbol": "SET", "last": "--", "value": "--", "updated": "init"}

def fetch_from_set():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            locale="en-US",
        )
        page = context.new_page()
        page.goto(URL, wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(4000)  # JS table render စောင့်ရန်

        # Table ထဲမှာ ပထမဆုံး cell က "SET" အတိအကျဖြစ်တဲ့ row ကို ရှာခြင်း
        rows = page.locator("table tbody tr")
        count = rows.count()
        for i in range(count):
            row = rows.nth(i)
            cells = [c.strip() for c in row.locator("td").all_inner_texts()]
            if len(cells) >= 5 and cells[0] == "SET":
                # ပုံထဲက column အစဉ်အလိုက်: Index | Last | Change | Volume | Value (M.Baht)
                last_val = re.sub(r"[^0-9.,]", "", cells[1])
                value_val = re.sub(r"[^0-9.,]", "", cells[4])
                browser.close()
                if last_val and value_val:
                    return last_val, value_val

        browser.close()
    return None, None

def main():
    current = load_existing()
    try:
        last_val, value_val = fetch_from_set()
        if last_val and value_val:
            current = {
                "symbol": "SET",
                "last": last_val,
                "value": value_val,
                "updated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            }
            print("Updated:", current)
        else:
            print("SET row not found, keeping previous data.")
    except Exception as e:
        print("Scrape failed, keeping previous data:", e)

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(current, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
