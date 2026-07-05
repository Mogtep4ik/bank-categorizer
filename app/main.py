"""Демо-сервис: загрузка CSV-выписки -> категоризация -> таблица + сводка расходов и токенов."""
import csv, io, pathlib

from fastapi import FastAPI, UploadFile
from fastapi.responses import HTMLResponse

from . import categorizer

app = FastAPI(title="Bank statement categorizer")
DATA = pathlib.Path(__file__).resolve().parent.parent / "data"


@app.get("/", response_class=HTMLResponse)
def index():
    return (pathlib.Path(__file__).parent / "index.html").read_text(encoding="utf-8")


def _parse_csv(content: bytes) -> list[dict]:
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
    rows = []
    for i, r in enumerate(reader, 1):
        rows.append({
            "id": r.get("id") or str(i),
            "date": r.get("date", ""),
            "description": r.get("description") or r.get("Описание") or "",
            "amount": float(r.get("amount") or r.get("Сумма") or 0),
        })
    return rows


async def _run(rows):
    result, stats = await categorizer.categorize_all(rows)
    spend = {}
    for r in result:
        if r["amount"] < 0:
            spend[r["category"]] = round(spend.get(r["category"], 0) - r["amount"], 2)
    return {"transactions": result, "stats": stats,
            "spend_by_category": dict(sorted(spend.items(), key=lambda kv: -kv[1]))}


@app.post("/categorize")
async def categorize(file: UploadFile):
    """Принимает CSV c колонками id,date,description,amount."""
    return await _run(_parse_csv(await file.read()))


@app.get("/demo")
async def demo():
    """Категоризация встроенной синтетической выписки (data/statement.csv)."""
    return await _run(_parse_csv((DATA / "statement.csv").read_bytes()))


@app.get("/health")
def health():
    return {"ok": True, "mock_mode": categorizer.MOCK_MODE, "llm_model": categorizer.LLM_MODEL,
            "categories": categorizer.CATEGORIES}
