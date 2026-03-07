from curl_cffi import requests as cffi_requests
from urllib.parse import quote
from matcher import is_same_product
import re
import json

def parse_ym_price(product_name, proxy_list=None):
    session = cffi_requests.Session(impersonate="chrome120")

    query = product_name[:60].strip()
    encoded_query = quote(query, safe="")
    url = f"https://market.yandex.ru/search?text={encoded_query}&how=dprice"

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "ru-RU,ru;q=0.9",
        "Referer": "https://market.yandex.ru/",
    }

    try:
        response = session.get(url, headers=headers, timeout=15)

        if response.status_code != 200:
            print(f"[YM] Статус {response.status_code} для '{query[:30]}'")
            return None, None

        raw = response.text
        candidates = []

        next_data_match = re.search(
            r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
            raw, re.DOTALL
        )

        if next_data_match:
            try:
                data = json.loads(next_data_match.group(1))

                def find_products(obj, depth=0):
                    if depth > 10:
                        return
                    if isinstance(obj, dict):
                        title = obj.get("title") or obj.get("name")
                        price_obj = obj.get("price") or obj.get("prices")
                        slug = obj.get("slug") or obj.get("id")

                        if title and price_obj and isinstance(price_obj, dict):
                            value = price_obj.get("value")
                            if not value and isinstance(price_obj.get("min"), dict):
                                value = price_obj["min"].get("value")
                            if value and str(value).isdigit() and int(value) >= 100:
                                product_url = (
                                    f"https://market.yandex.ru/product/{slug}"
                                    if slug else
                                    f"https://market.yandex.ru/search?text={encoded_query}"
                                )
                                candidates.append({
                                    "title": str(title),
                                    "price": int(value),
                                    "url": product_url
                                })

                        for v in obj.values():
                            find_products(v, depth + 1)
                    elif isinstance(obj, list):
                        for item in obj:
                            find_products(item, depth + 1)

                find_products(data)

            except Exception as e:
                print(f"[YM] Ошибка парсинга JSON: {e}")

        # Фолбек
        if not candidates:
            prices = [int(p) for p in re.findall(
                r'"value"\s*:\s*(\d{3,8})\s*,\s*"currency"\s*:\s*"RUR"', raw
            ) if int(p) >= 100]
            titles = re.findall(r'"title"\s*:\s*"([^"]{5,150})"', raw)
            for i, title in enumerate(titles[:15]):
                price = prices[i] if i < len(prices) else (min(prices) if prices else None)
                if price:
                    candidates.append({
                        "title": title,
                        "price": price,
                        "url": f"https://market.yandex.ru/search?text={encoded_query}"
                    })

        if not candidates:
            print(f"[YM] ⚠️ Товары не найдены для '{query[:30]}'")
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
            print(f"[YM] ✅ '{query[:30]}' → '{best['title'][:40]}' — {best['price']} руб. (score: {best_score})")
            return best["price"], best["url"]
        else:
            print(f"[YM] ⚠️ Нет похожих товаров для '{query[:30]}'")
            return None, None

    except Exception as e:
        print(f"[YM] ❌ '{query[:30]}': {e}")
        return None, None
