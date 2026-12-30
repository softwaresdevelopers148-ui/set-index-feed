import json
import os
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from playwright.sync_api import sync_playwright

OUT_SET_PATH = "data/set.json"
OUT_HIS_PATH = "data/history.json"
URL = "https://www.set.or.th/en/home"

MY_DAYS = {
    "Monday": "တနင်္လာ",
    "Tuesday": "အင်္ဂါ",
    "Wednesday": "ဗုဒ္ဓဟူး",
    "Thursday": "ကြာသပတေး",
    "Friday": "သောကြာ",
    "Saturday": "စနေ",
    "Sunday": "တနင်္ဂနွေ",
}

MY_MONTHS = {
    1: "ဇန်နဝါရီ", 2: "ဖေဖော်ဝါရီ", 3: "မတ်", 4: "ဧပြီ",
    5: "မေ", 6: "ဇွန်", 7: "ဇူလိုင်", 8: "သြဂုတ်",
    9: "စက်တင်ဘာ", 10: "အောက်တိုဘာ", 11: "နိုဝင်ဘာ", 12: "ဒီဇင်ဘာ",
}

def to_my_digits(text: str) -> str:
    table = str.maketrans("0123456789", "၀၁၂၃၄၅၆၇၈၉")
    return str(text).translate(table)

def format_my_date_label(dt: datetime) -> str:
    day_my = MY_DAYS.get(dt.strftime("%A"), dt.strftime("%A"))
    month_my = MY_MONTHS.get(dt.month, str(dt.month))
    year_my = to_my_digits(dt.year)
    day_num_my = to_my_digits(dt.day)
    return f"{day_my} - {day_num_my} {month_my} {year_my}"

def compute_2d_code(last_str: str, value_str: str) -> str:
    """SET last & value decimals မှ 2-digit code (လိုအပ်သလို rule ပြင်ပါ)"""
    m_last = re.search(r"\.(\d+)", last_str or "")
    m_val = re.search(r"\.(\d+)", value_str or "")
    if not m_last or not m_val:
        return "--"
    d1 = m_last.group(1)[-1]
    d2 = m_val.group(1)[0]
    return f"{d1}{d2}"

def pick_slot(dt_bkk: datetime) -> str:
    minutes = dt_bkk.hour * 60 + dt_bkk.minute
    if minutes <= 13 * 60 + 30:
        return "12:01"
    return "16:30"

def read_json_safe(path: str, default: dict) -> dict:
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception as e:
            print(f"Read warning ({path}):", e)
    return default

def write_json_safe(path: str, data: dict) -> None:
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def prune_old_days(history: dict, keep_days: int = 30) -> dict:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=keep_days)).strftime("%Y-%m-%d")
    return {k: v for k, v in history.items() if k >= cutoff}

def fetch_from_set():
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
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
                page.wait_for_timeout(4000)

                rows = page.locator("table tbody tr")
                count = rows.count()
                headers = [
                    header.strip().lower()
                    for header in page.locator("table thead tr").first.locator("th").all_inner_texts()
                ]
                last_index = headers.index("last") if "last" in headers else 1
                value_index = headers.index("value") if "value" in headers else 4

                for i in range(count):
                    row = rows.nth(i)
                    cells = [c.strip() for c in row.locator("td").all_inner_texts()]
                    if len(cells) > max(last_index, value_index) and cells[0] == "SET":
                        last_val = re.sub(r"[^0-9.,]", "", cells[last_index])
                        value_val = re.sub(r"[^0-9.,]", "", cells[value_index])
                        if last_val and value_val:
                            return last_val, value_val
            finally:
                browser.close()
    except Exception as e:
        print("Playwright fetch error:", e)
    return None, None

def update_history(history: dict, last_val: str, value_val: str, now_utc: datetime) -> dict:
    tz_bkk = ZoneInfo("Asia/Bangkok")
    tz_mm = ZoneInfo("Asia/Yangon")

    dt_bkk = now_utc.astimezone(tz_bkk)
    dt_mm = now_utc.astimezone(tz_mm)

    date_key = dt_bkk.strftime("%Y-%m-%d")
    slot = pick_slot(dt_bkk)

    entry = history.get(date_key, {
        "label": format_my_date_label(dt_bkk),
        "12:01": {"code": "--", "set": "--", "value": "--"},
        "16:30": {"code": "--", "set": "--", "value": "--"},
        "modern_am": "--",
        "internet_am": "--",
        "tw_am": "--",
        "modern_pm": "--",
        "internet_pm": "--",
    })

    entry["label"] = format_my_date_label(dt_bkk)
    entry[slot] = {
        "code": compute_2d_code(last_val, value_val),
        "set": last_val,
        "value": value_val,
        "time_bkk": dt_bkk.strftime("%H:%M"),
        "time_mm": dt_mm.strftime("%H:%M"),
    }

    history[date_key] = entry
    history = prune_old_days(history, keep_days=30)
    return dict(sorted(history.items(), key=lambda item: item[0], reverse=True))

def main():
    now_utc = datetime.now(timezone.utc)

    set_data = read_json_safe(
        OUT_SET_PATH,
        {"symbol": "SET", "last": "--", "value": "--", "updated": "init"},
    )
    history_data = read_json_safe(OUT_HIS_PATH, {})

    last_val, value_val = fetch_from_set()

    if last_val and value_val:
        set_data = {
            "symbol": "SET",
            "last": str(last_val),
            "value": str(value_val),
            "updated": now_utc.strftime("%Y-%m-%d %H:%M UTC"),
        }
        history_data = update_history(history_data, set_data["last"], set_data["value"], now_utc)
        print("Live updated:", set_data)
    else:
        print("Live fetch failed/empty; keeping previous set.json and history.json.")

    write_json_safe(OUT_SET_PATH, set_data)
    write_json_safe(OUT_HIS_PATH, history_data)
    print("Saved set.json and history.json successfully.")

if __name__ == "__main__":
    main()
