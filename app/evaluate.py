"""Оценка: accuracy категоризации против эталона + затраты на токены.

Запуск:  python -m app.evaluate
Читает data/statement_labeled.csv, прогоняет пайплайн, печатает отчёт и пишет data/report.json.
"""
import asyncio, csv, json, pathlib, collections

from . import categorizer

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"


async def main():
    with open(DATA / "statement_labeled.csv", encoding="utf-8") as f:
        rows = [dict(r) for r in csv.DictReader(f)]
    truth = {r["id"]: r["true_category"] for r in rows}
    work = [{"id": r["id"], "date": r["date"], "description": r["description"],
             "amount": float(r["amount"])} for r in rows]

    result, stats = await categorizer.categorize_all(work)

    correct = sum(1 for r in result if r["category"] == truth[r["id"]])
    acc = correct / len(result)
    per_method = collections.Counter()
    per_method_correct = collections.Counter()
    errors = []
    for r in result:
        per_method[r["method"]] += 1
        if r["category"] == truth[r["id"]]:
            per_method_correct[r["method"]] += 1
        else:
            errors.append({"id": r["id"], "description": r["description"],
                           "predicted": r["category"], "true": truth[r["id"]]})

    report = {
        "accuracy": round(acc, 4),
        "target": 0.95,
        "target_met": acc >= 0.95,
        "n": len(result),
        "accuracy_by_method": {m: round(per_method_correct[m] / per_method[m], 4) for m in per_method},
        "coverage": {m: per_method[m] for m in per_method},
        "tokens_and_cost": {k: stats[k] for k in
                            ("prompt_tokens", "completion_tokens", "total_tokens", "llm_calls", "est_cost_usd")},
        "errors_sample": errors[:15],
    }
    (DATA / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Accuracy: {acc:.1%}  (цель 95%: {'ДОСТИГНУТА' if acc >= 0.95 else 'НЕТ'})")
    print(f"Покрытие: правила {per_method['rules']}, LLM {per_method.get('llm', 0)}")
    print(f"Токены: prompt={stats['prompt_tokens']}, completion={stats['completion_tokens']}, "
          f"вызовов LLM={stats['llm_calls']}, оценка стоимости≈${stats['est_cost_usd']}")
    print(f"Отчёт: {DATA / 'report.json'}")


if __name__ == "__main__":
    asyncio.run(main())
