from rapidfuzz import fuzz
import re

KNOWN_BRANDS = [
    "sony", "samsung", "apple", "xiaomi", "jbl", "marshall", "bose",
    "sennheiser", "jabra", "anker", "soundpeats", "edifier", "haylou",
    "realme", "oneplus", "huawei", "honor", "oppo", "nothing", "beats",
    "skullcandy", "plantronics", "poly", "audio-technica", "beyerdynamic",
    "akg", "shure", "denon", "pioneer", "technics", "panasonic", "lg",
    "philips", "lenovo", "asus", "razer", "steelseries", "hyperx", "logitech",
    "corsair", "creative", "harman", "kardon", "yamaha", "bang", "olufsen",
    "airpods", "galaxy", "buds", "redmi", "poco", "realme", "iqoo",
]

STOP_WORDS = {
    "наушники", "беспроводные", "bluetooth", "для", "iphone", "android",
    "с", "без", "шумоподавлением", "микрофоном", "вкладыши", "накладные",
    "игровые", "спортивные", "детские", "true", "wireless", "tws", "и",
    "в", "на", "по", "из", "или", "черные", "белые", "синие", "красные",
    "черный", "белый", "синий", "красный", "цвет", "цвета", "new", "pro",
    "plus", "max", "mini", "lite", "se", "edition", "version", "ver",
}

def normalize(name):
    """Приводит название к нижнему регистру, убирает лишние символы."""
    name = name.lower()
    name = re.sub(r'[^\w\s\-\.]', ' ', name)
    name = re.sub(r'\s+', ' ', name).strip()
    return name

def extract_brand(name):
    name_lower = normalize(name)
    for brand in KNOWN_BRANDS:
        # Проверяем как отдельное слово
        if re.search(rf'\b{re.escape(brand)}\b', name_lower):
            return brand
    return None

def extract_model_numbers(name):
    """
    Извлекает буквенно-цифровые модели:
    WF-1000XM5, A50s, GT1Pro, TWS-X9 и т.д.
    """
    name_normalized = normalize(name)
    # Паттерн: минимум одна буква + цифра или цифра + буква, через дефис
    models = re.findall(r'\b[a-zа-я]*\d+[a-zа-я0-9\-\.]*\b', name_normalized)
    # Фильтруем одиночные числа и слишком короткие
    return {m for m in models if len(m) >= 2 and not m.isdigit()}

def extract_key_words(name):
    """Убирает стоп-слова, оставляет значимые слова."""
    words = normalize(name).split()
    return {w for w in words if w not in STOP_WORDS and len(w) > 1}

def extract_numbers(name):
    """Все числа из названия."""
    return set(re.findall(r'\d+', name))

def jaccard_similarity(set1, set2):
    if not set1 or not set2:
        return 0
    return len(set1 & set2) / len(set1 | set2)

def is_same_product(name1, name2, threshold=55, verbose=False):
    """
    Комбинированная проверка схожести двух товаров.
    
    Возвращает: (bool, score, details_dict)
    """
    details = {}

    n1 = normalize(name1)
    n2 = normalize(name2)

    # ── Шаг 1: Проверка брендов ──────────────────────────────────────
    b1 = extract_brand(name1)
    b2 = extract_brand(name2)
    details["brand1"] = b1
    details["brand2"] = b2

    if b1 and b2 and b1 != b2:
        if verbose:
            print(f"    [matcher] ❌ Разные бренды: {b1} ≠ {b2}")
        return False, 0, details

    brand_bonus = 10 if b1 and b2 and b1 == b2 else 0
    details["brand_bonus"] = brand_bonus

    # ── Шаг 2: Номера моделей ─────────────────────────────────────────
    models1 = extract_model_numbers(name1)
    models2 = extract_model_numbers(name2)
    common_models = models1 & models2
    details["models1"] = models1
    details["models2"] = models2
    details["common_models"] = common_models

    # Если оба имеют модели но нет пересечения — скорее разные товары
    model_penalty = -20 if models1 and models2 and not common_models else 0
    model_bonus = 25 if common_models else 0
    details["model_bonus"] = model_bonus
    details["model_penalty"] = model_penalty

    # ── Шаг 3: Числа в названии ───────────────────────────────────────
    nums1 = extract_numbers(name1)
    nums2 = extract_numbers(name2)
    common_nums = nums1 & nums2
    details["numbers1"] = nums1
    details["numbers2"] = nums2

    # Если числа есть у обоих но нет пересечения — штраф
    number_penalty = -10 if nums1 and nums2 and not common_nums else 0
    number_bonus = 5 if common_nums else 0
    details["number_penalty"] = number_penalty
    details["number_bonus"] = number_bonus

    # ── Шаг 4: rapidfuzz ──────────────────────────────────────────────
    fuzzy_token = fuzz.token_sort_ratio(n1, n2)
    fuzzy_partial = fuzz.partial_ratio(n1, n2)
    fuzzy_set = fuzz.token_set_ratio(n1, n2)
    # Берём лучший из трёх вариантов rapidfuzz
    fuzzy_best = max(fuzzy_token, fuzzy_partial, fuzzy_set)
    details["fuzzy_token"] = fuzzy_token
    details["fuzzy_partial"] = fuzzy_partial
    details["fuzzy_set"] = fuzzy_set

    # ── Шаг 5: Jaccard по значимым словам ────────────────────────────
    kw1 = extract_key_words(name1)
    kw2 = extract_key_words(name2)
    jaccard = jaccard_similarity(kw1, kw2)
    jaccard_score = round(jaccard * 100)
    details["jaccard"] = jaccard_score
    details["keywords1"] = kw1
    details["keywords2"] = kw2

    # ── Итоговый score ────────────────────────────────────────────────
    final_score = (
        fuzzy_best  * 0.45 +
        jaccard_score * 0.25 +
        brand_bonus +
        model_bonus +
        model_penalty +
        number_bonus +
        number_penalty
    )
    final_score = round(final_score)
    details["fuzzy_best"] = fuzzy_best
    details["final_score"] = final_score

    passed = final_score >= threshold

    if verbose:
        status = "✅" if passed else "❌"
        print(f"    [matcher] {status} score={final_score} | "
              f"fuzzy={fuzzy_best} jaccard={jaccard_score} "
              f"brand={brand_bonus} model={model_bonus}{model_penalty} "
              f"nums={number_bonus}{number_penalty}")

    return passed, final_score, details
