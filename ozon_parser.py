from curl_cffi import requests as cffi_requests
from urllib.parse import quote
from matcher import is_same_product
import re
import json

def parse_ozon_price(product_name, proxy_list=None):
    session = cffi_requests.Session(impersonate="safari_ios")

    query = product_name[:60].strip()
    encoded_query = quote(query, safe="")

    url = f"https://api.ozon.ru/composer-api.bx/page/json/v2?url=/search/?text={encoded_query}&layout_page_index=1"
    headers = {
        "User-Agent": "OZON/17.1 (iPhone; iOS 16.0; Scale/3.00)",
        "Accept": "application/json",
        "x-o3-app-name": "ru.ozon.app.ios",
        "x-o3-app-version": "17.1",
        "x-o3-device-type": "mobile",
    }

    try:
        response = session.get(url, headers=headers, timeout=15)

        if response.status_code != 200:
            print(f"[OZON] Статус {response.status_code} для '{query[:30]}'")
            return None, None

        raw = response.text

        try:
            data = json.loads(raw)
            inner = json.dumps(data, ensure_ascii=False)
        except Exception:
            inner = raw

        # Извлекаем товары
        titles_raw = re.findall(r'"title"\s*:\s*"([^"]{5,150})"', inner)
        product_urls = re.findall(r'(/product/[a-z0-9\-]+-(\d+)/)', inner)

        prices_raw = re.findall(r'\\"text\\":\\"([\d\s\u00a0]+)\s*₽\\"', inner)
        clean_prices = []
        for rp in prices_raw:
            cleaned = re.sub(r'\s|\u00a0', '', rp)
            if cleaned.isdigit() and 100 <= int(cleaned) <= 1_000_000:
                clean_prices.append(int(cleaned))

        clean_prices += [int(p) for p in re.findall(r'"finalPrice"\s*:\s*"(\d{3,7})"', inner)
                         if 100 <= int(p) <= 1_000_000]
        clean_prices += [int(p) for p in re.findall(r'"cardPrice"\s*:\s*"(\d{3,7})"', inner)
                         if 100 <= int(p) <= 1_000_000]

        # Собираем кандидатов
        candidates = []
        for i, title in enumerate(titles_raw[:20]):
            price = clean_prices[i] if i < len(clean_prices) else (min(clean_prices) if clean_prices else None)
            url_path = product_urls[i][0] if i < len(product_urls) else None
            full_url = f"https://www.ozon.ru{url_path}" if url_path else f"https://www.ozon.ru/search/?text={encoded_query}"
            if price:
                candidates.append({"title": title, "price": price, "url": full_url})

        if not candidates and clean_prices:
            candidates.append({
                "title": product_name,
                "price": min(clean_prices),
                "url": f"https://www.ozon.ru/search/?text={encoded_query}"
            })

        if not candidates:
            print(f"[OZON] ⚠️ Товары не найдены для '{query[:30]}'")
            return None, None

        # Выбираем лучшее совпадение через комбинированный matcher
        best = None
        best_score = 0

        for c in candidates:
            passed, score, details = is_same_product(product_name, c["title"], threshold=55)
            if passed and score > best_score:
                best_score = score
                best = c

        if best:
            print(f"[OZON] ✅ '{query[:30]}' → '{best['title'][:40]}' — {best['price']} руб. (score: {best_score})")
            return best["price"], best["url"]
        else:
            print(f"[OZON] ⚠️ Нет похожих товаров для '{query[:30]}'")
            return None, None

    except Exception as e:
        print(f"[OZON] ❌ '{query[:30]}': {e}")
        return None, None
