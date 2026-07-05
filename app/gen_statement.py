"""Генератор синтетической банковской выписки физлица (CSV) с эталонными категориями (ground truth)."""
import csv, random, pathlib, datetime as dt

random.seed(7)

# (описание транзакции как в выписке, категория)
MERCHANTS = [
    ("PYATEROCHKA 7645 MOSCOW RUS", "Продукты"),
    ("MAGNIT MM ANTARES", "Продукты"),
    ("VKUSVILL 312", "Продукты"),
    ("LENTA-177", "Продукты"),
    ("YANDEX.EDA MOSCOW", "Кафе и рестораны"),
    ("DODO PIZZA 1149", "Кафе и рестораны"),
    ("SHOKOLADNITSA 77", "Кафе и рестораны"),
    ("MCDONALDS 29104", "Кафе и рестораны"),
    ("YANDEX.TAXI", "Транспорт"),
    ("MOSGORTRANS AVTOBUS", "Транспорт"),
    ("METRO MOSCOW TROIKA", "Транспорт"),
    ("AZS GAZPROMNEFT 123", "Авто и АЗС"),
    ("LUKOIL AZS 77-085", "Авто и АЗС"),
    ("WILDBERRIES", "Маркетплейсы"),
    ("OZON.RU", "Маркетплейсы"),
    ("ALIEXPRESS", "Маркетплейсы"),
    ("APTEKA 36.6", "Здоровье и аптеки"),
    ("GORZDRAV 482", "Здоровье и аптеки"),
    ("INVITRO LAB", "Здоровье и аптеки"),
    ("MTS AVTOPLATEZH", "Связь и интернет"),
    ("BEELINE PAYMENT", "Связь и интернет"),
    ("ROSTELECOM INTERNET", "Связь и интернет"),
    ("NETFLIX.COM", "Подписки и развлечения"),
    ("YANDEX PLUS", "Подписки и развлечения"),
    ("KINOPOISK", "Подписки и развлечения"),
    ("STEAMGAMES.COM", "Подписки и развлечения"),
    ("SPORTMASTER 214", "Одежда и спорттовары"),
    ("ZARA RETAIL", "Одежда и спорттовары"),
    ("DNS RETAIL 77", "Техника"),
    ("MVIDEO 019", "Техника"),
    ("ZHKH EIRC PLATEZH", "ЖКХ и платежи"),
    ("MOSENERGOSBYT", "ЖКХ и платежи"),
    ("PEREVOD SBP IVANOV I.I.", "Переводы"),
    ("PEREVOD NA KARTU *4412", "Переводы"),
    ("BANKOMAT ATM 60012 VYDACHA", "Наличные"),
    ("FITNESS WORLDCLASS", "Спорт и фитнес"),
    ("SPORTLIFE CLUB", "Спорт и фитнес"),
    ("PETSHOP.RU", "Домашние животные"),
    ("VETAPTEKA ZOO", "Домашние животные"),
]

INCOME = [("ZARPLATA OOO ROMASHKA", "Зарплата"), ("PEREVOD SBP VHODYASHCHIY", "Переводы")]

# «Трудные» мерчанты: правил на них нет, категорию должна угадать LLM по смыслу названия
HARD = [
    ("IP PETROV KOFEYNYA U DOMA", "Кафе и рестораны"),
    ("OOO SUSHI MASTER 12", "Кафе и рестораны"),
    ("KHIMCHISTKA DIANA 4", "Прочее"),
    ("IP SIDOROVA PARIKMAKHERSKAYA", "Прочее"),
    ("OOO STOMATOLOGIYA DENTA LUX", "Здоровье и аптеки"),
    ("KNIZHNYY CHITAY-GOROD", "Прочее"),
    ("IP KUZNETSOV SHINOMONTAZH", "Авто и АЗС"),
    ("OOO PRODUKTY U ANNY", "Продукты"),
    ("BASSEYN CHAYKA ABONEMENT", "Спорт и фитнес"),
    ("OOO ZOOMIR KORM", "Домашние животные"),
]


def gen(n=250):
    rows, d = [], dt.date(2026, 4, 1)
    for i in range(n):
        d += dt.timedelta(days=random.random() < 0.7)
        if random.random() < 0.06:
            desc, cat = random.choice(INCOME)
            amount = round(random.uniform(5000, 120000), 2)
        elif random.random() < 0.12:
            desc, cat = random.choice(HARD)
            amount = -round(random.uniform(200, 6000), 2)
        else:
            desc, cat = random.choice(MERCHANTS)
            amount = -round(random.uniform(80, 12000), 2)
        rows.append({
            "id": i + 1,
            "date": d.isoformat(),
            "description": desc,
            "amount": amount,
            "currency": "RUB",
            "true_category": cat,   # эталон для оценки accuracy
        })
    return rows


if __name__ == "__main__":
    out_dir = pathlib.Path(__file__).resolve().parent.parent / "data"
    out_dir.mkdir(exist_ok=True)
    rows = gen()
    # полная версия с ground truth — для оценки
    with open(out_dir / "statement_labeled.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
    # «как из банка» — без категорий
    with open(out_dir / "statement.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "date", "description", "amount", "currency"])
        w.writeheader()
        w.writerows([{k: r[k] for k in w.fieldnames} for r in rows])
    print(f"Сгенерировано {len(rows)} транзакций -> {out_dir}")
