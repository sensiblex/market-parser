import pandas as pd
import time
import random
from datetime import datetime
from curl_cffi import requests as cffi_requests
from wb_parser import parse_wb_search
from ozon_parser import parse_ozon_price
from ym_parser import parse_ym_price
import os

# ===== НАСТРОЙКИ =====
QUERY = "беспроводные наушники"
WB_PAGES = 3
MAX_ITEMS_TO_COMPARE = 50
# =====================

PROXY_LIST = [
    "http://kMUnKJ:DpNbjV@94.127.139.134:8000",
    "http://kMUnKJ:DpNbjV@94.127.138.227:8000",
    "http://kMUnKJ:DpNbjV@94.127.141.148:8000",
]

def check_proxy(proxy_url):
    try:
        session = cffi_requests.Session(impersonate="chrome120")
        session.proxies = {"http": proxy_url, "https": proxy_url}
        response = session.get("https://api.ipify.org?format=json", timeout=8)
        ip = response.json()["ip"]
        print(f"✅ {proxy_url} — IP: {ip}")
        return True
    except Exception as e:
        print(f"❌ {proxy_url} — не работает: {e}")
        return False

def check_wb_access(proxy_url):
    """Проверяет доступ к WB через конкретный прокси."""
    try:
        session = cffi_requests.Session(impersonate="chrome120")
        session.proxies = {"http": proxy_url, "https": proxy_url}
        session.get("https://www.wildberries.ru", timeout=10)
        
        # ✅ Пауза после захода на главную
        time.sleep(random.uniform(2, 4))

        url = (
            "https://search.wb.ru/exactmatch/ru/common/v18/search?"
            "appType=1&curr=rub&dest=-1257786&lang=ru&page=1"
            "&query=тест&resultset=catalog&sort=popular&spp=30"
        )
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://www.wildberries.ru/",
            "Origin": "https://www.wildberries.ru",
        }
        response = session.get(url, headers=headers, timeout=10)

        if response.status_code == 200:
            count = len(response.json().get("products", []))
            print(f"  ✅ WB доступен — товаров в тесте: {count}")
            return True
        else:
            print(f"  ❌ WB вернул {response.status_code}")
            return False

    except Exception as e:
        print(f"  ❌ Ошибка подключения к WB: {e}")
        return False


def validate_proxies(proxy_list):
    """Проверяет только живость прокси — без запросов к WB."""
    print("=== Проверка прокси ===")
    working = []

    for proxy in proxy_list:
        print(f"\n🔍 Проверяем: {proxy}")

        if not check_proxy(proxy):
            print(f"  ⏭️ Пропускаем — прокси недоступен")
            continue

        working.append(proxy)
        print(f"  ✅ Добавлен в рабочий список")

    print(f"\n{'='*40}")
    print(f"Итого рабочих прокси: {len(working)}/{len(proxy_list)}")

    if not working:
        print("❌ Нет рабочих прокси. Остановлено.")
        return []

    print("✅ Рабочие прокси:")
    for p in working:
        print(f"   + {p}")

    # Пауза перед стартом — даём WB "остыть" после любых прошлых запросов
    print(f"\n⏳ Ожидаем 10 секунд перед стартом...")
    time.sleep(10)
    print()
    return working



def save_to_excel(df, filename):
    os.makedirs("results", exist_ok=True)
    filepath = f"results/{filename}"

    with pd.ExcelWriter(filepath, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Сравнение цен")

        worksheet = writer.sheets["Сравнение цен"]

        from openpyxl.styles import PatternFill, Font
        green_fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
        red_fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
        bold_font = Font(bold=True)

        for cell in worksheet[1]:
            cell.font = bold_font

        price_cols = {"Цена_WB": 4, "Цена_OZON": 7, "Цена_YM": 10}

        for row_idx in range(2, len(df) + 2):
            prices = {}
            for col_name, col_idx in price_cols.items():
                cell = worksheet.cell(row=row_idx, column=col_idx)
                if cell.value and isinstance(cell.value, (int, float)) and cell.value > 0:
                    prices[col_idx] = cell.value

            if prices:
                min_col = min(prices, key=prices.get)
                for col_idx in prices:
                    cell = worksheet.cell(row=row_idx, column=col_idx)
                    cell.fill = green_fill if col_idx == min_col else red_fill

        for col in worksheet.columns:
            max_len = max((len(str(c.value)) for c in col if c.value), default=10)
            worksheet.column_dimensions[col[0].column_letter].width = min(max_len + 2, 50)

    print(f"📊 Excel сохранён: {filepath}")


# ===================== ГЛАВНЫЙ ЗАПУСК =====================

# Шаг 1: Фильтруем — оставляем только рабочие прокси
WORKING_PROXIES = validate_proxies(PROXY_LIST)

if not WORKING_PROXIES:
    exit(1)

# Шаг 2: Парсим WB только с рабочими прокси
print("=== [1/3] Парсинг Wildberries ===")
wb_items = parse_wb_search(QUERY, WORKING_PROXIES, max_pages=WB_PAGES)
print(f"Собрано с WB: {len(wb_items)} товаров\n")

if not wb_items:
    print("❌ WB не вернул товаров. Проверьте запрос или прокси.")
    exit(1)

items_to_compare = wb_items[:MAX_ITEMS_TO_COMPARE]

# Шаг 3: Ищем цены на Ozon и ЯМ (без прокси — работают напрямую)
print(f"=== [2/3] Поиск на Ozon и Яндекс Маркет ({len(items_to_compare)} товаров) ===")

for i, item in enumerate(items_to_compare):
    name = item["Название_WB"]
    print(f"[{i+1}/{len(items_to_compare)}] Ищем: {name[:50]}...")

    ozon_price, ozon_url = parse_ozon_price(name)
    item["Цена_OZON"] = ozon_price
    item["Ссылка_OZON"] = ozon_url

    ym_price, ym_url = parse_ym_price(name)
    item["Цена_YM"] = ym_price
    item["Ссылка_YM"] = ym_url

    prices = {"WB": item["Цена_WB"], "OZON": ozon_price, "YM": ym_price}
    valid = {k: v for k, v in prices.items() if v and v > 0}
    item["Лучшая_цена"] = min(valid.values()) if valid else None
    item["Лучший_маркетплейс"] = min(valid, key=valid.get) if valid else "—"

    time.sleep(random.uniform(1.5, 3))

# Шаг 4: Сохраняем
print("\n=== [3/3] Сохранение результатов ===")
df = pd.DataFrame(items_to_compare)

cols = [
    "Название_WB", "Бренд", "Артикул_WB",
    "Цена_WB", "Ссылка_WB",
    "Цена_OZON", "Ссылка_OZON",
    "Цена_YM", "Ссылка_YM",
    "Лучшая_цена", "Лучший_маркетплейс",
    "Рейтинг_WB", "Отзывы_WB",
]
df = df[[c for c in cols if c in df.columns]]

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
save_to_excel(df, f"comparison_{QUERY[:20]}_{timestamp}.xlsx")
print(f"\n✅ Готово! Сравнено {len(df)} товаров.")
