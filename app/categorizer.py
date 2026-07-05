"""Гибридная категоризация транзакций: правила (быстро, бесплатно) + LLM для остатка.

Идея: словарь ключевых слов покрывает типовые мерчанты с высокой точностью и нулевой ценой,
LLM (Ollama) дозакрывает «хвост» непонятных описаний. Ведём учёт токенов, чтобы оценить
затраты, как если бы это был платный API.
"""
import os, json, re, httpx

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
LLM_MODEL = os.getenv("LLM_MODEL", "llama3.1")
MOCK_MODE = os.getenv("MOCK_MODE", "false").lower() == "true"

CATEGORIES = [
    "Продукты", "Кафе и рестораны", "Транспорт", "Авто и АЗС", "Маркетплейсы",
    "Здоровье и аптеки", "Связь и интернет", "Подписки и развлечения",
    "Одежда и спорттовары", "Техника", "ЖКХ и платежи", "Переводы", "Наличные",
    "Спорт и фитнес", "Домашние животные", "Зарплата", "Прочее",
]

# Правила: ключевое слово в описании -> категория
RULES = {
    "Продукты": ["pyaterochka", "magnit", "vkusvill", "lenta", "perekrestok", "auchan", "diksi"],
    "Кафе и рестораны": ["eda", "pizza", "shokoladnitsa", "mcdonalds", "kfc", "burger", "cafe", "restoran", "coffee"],
    "Транспорт": ["taxi", "mosgortrans", "metro", "troika", "aeroexpress", "rzd"],
    "Авто и АЗС": ["azs", "gazpromneft", "lukoil", "rosneft", "shell"],
    "Маркетплейсы": ["wildberries", "ozon", "aliexpress", "yandex.market"],
    "Здоровье и аптеки": ["apteka", "gorzdrav", "invitro", "stomatolog", "clinic"],
    "Связь и интернет": ["mts", "beeline", "megafon", "tele2", "rostelecom"],
    "Подписки и развлечения": ["netflix", "yandex plus", "kinopoisk", "steam", "spotify", "ivi"],
    "Одежда и спорттовары": ["sportmaster", "zara", "hm ", "ostin", "gloria"],
    "Техника": ["dns", "mvideo", "eldorado", "citilink"],
    "ЖКХ и платежи": ["zhkh", "eirc", "mosenergosbyt", "vodokanal"],
    "Наличные": ["bankomat", "atm", "vydacha"],
    "Зарплата": ["zarplata"],
    "Переводы": ["perevod", "sbp"],
    "Спорт и фитнес": ["fitness", "worldclass", "sportlife"],
    "Домашние животные": ["petshop", "vetapteka", "zoo"],
}


def categorize_by_rules(description: str) -> str | None:
    """Ключ должен начинаться на границе слова ('rzd' не ловится внутри 'gorzdrav'),
    но может быть префиксом более длинного слова ('steam' ловит 'steamgames')."""
    d = description.lower()
    for cat, keys in RULES.items():
        for k in keys:
            if re.search(r"(?<![a-z0-9])" + re.escape(k.strip()), d):
                return cat
    return None


def _approx_tokens(text: str) -> int:
    """Грубая оценка токенов (~4 символа на токен) — для подсчёта стоимости."""
    return max(1, len(text) // 4)


PROMPT_TMPL = (
    "Определи категорию банковской транзакции по названию мерчанта. "
    "Ответь строго значениями из списка категорий, без пояснений.\n"
    "Категории: {cats}\n"
    "Примеры:\n"
    "IP IVANOV SHINOMONTAZH -> Авто и АЗС (шиномонтаж — автоуслуги)\n"
    "OOO KOFEYNYA ZERNO -> Кафе и рестораны\n"
    "IP PETROVA PARIKMAKHERSKAYA -> Прочее (бытовые услуги, отдельной категории нет)\n"
    "KNIZHNYY MAGAZIN -> Прочее (книжный магазин)\n"
    "MYASNAYA LAVKA -> Продукты\n"
    "Транзакции (по одной на строку, формат id|описание|сумма):\n{batch}\n"
    "Ответ верни в формате JSON: {{\"id\": \"категория\", ...}}"
)


async def categorize_by_llm(items: list[dict]) -> tuple[dict[int, str], dict]:
    """Батч непонятных транзакций -> LLM. Возвращает (id->категория, статистика токенов)."""
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "llm_calls": 0}
    if not items:
        return {}, usage
    batch = "\n".join(f"{it['id']}|{it['description']}|{it['amount']}" for it in items)
    prompt = PROMPT_TMPL.format(cats=", ".join(CATEGORIES), batch=batch)
    usage["prompt_tokens"] = _approx_tokens(prompt)
    usage["llm_calls"] = 1

    if MOCK_MODE:
        result = {it["id"]: "Прочее" for it in items}
        usage["completion_tokens"] = _approx_tokens(json.dumps(result))
        return result, usage

    async with httpx.AsyncClient(timeout=600) as c:
        r = await c.post(f"{OLLAMA_URL}/api/generate",
                         json={"model": LLM_MODEL, "prompt": prompt, "stream": False,
                               "options": {"temperature": 0}})
        r.raise_for_status()
        data = r.json()
    text = data["response"]
    # Ollama отдаёт реальные счётчики токенов
    usage["prompt_tokens"] = data.get("prompt_eval_count", usage["prompt_tokens"])
    usage["completion_tokens"] = data.get("eval_count", _approx_tokens(text))

    m = re.search(r"\{.*\}", text, re.S)
    parsed = json.loads(m.group(0)) if m else {}
    out = {}
    for it in items:
        cat = parsed.get(str(it["id"])) or parsed.get(it["id"]) or "Прочее"
        out[it["id"]] = cat if cat in CATEGORIES else "Прочее"
    return out, usage


async def categorize_all(rows: list[dict], batch_size: int = 25) -> tuple[list[dict], dict]:
    """Полный пайплайн: правила -> LLM батчами для остатка. Возвращает (строки+категории, статистика)."""
    stats = {"total": len(rows), "by_rules": 0, "by_llm": 0,
             "prompt_tokens": 0, "completion_tokens": 0, "llm_calls": 0}
    unresolved = []
    for r in rows:
        cat = categorize_by_rules(r["description"])
        if cat:
            r["category"], r["method"] = cat, "rules"
            stats["by_rules"] += 1
        else:
            unresolved.append(r)

    for i in range(0, len(unresolved), batch_size):
        chunk = unresolved[i:i + batch_size]
        mapping, usage = await categorize_by_llm(chunk)
        for k in ("prompt_tokens", "completion_tokens", "llm_calls"):
            stats[k] += usage[k]
        for r in chunk:
            r["category"], r["method"] = mapping.get(r["id"], "Прочее"), "llm"
            stats["by_llm"] += 1

    stats["total_tokens"] = stats["prompt_tokens"] + stats["completion_tokens"]
    # Оценка стоимости, как если бы это был облачный API (Ollama локально — бесплатно):
    # ориентир: $0.25 / 1M входных и $1.25 / 1M выходных токенов (класс gpt-4o-mini/haiku)
    stats["est_cost_usd"] = round(stats["prompt_tokens"] * 0.25e-6
                                  + stats["completion_tokens"] * 1.25e-6, 5)
    return rows, stats
