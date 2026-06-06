import io
import matplotlib
matplotlib.use("Agg")          # серверный бэкенд без GUI — рисуем в память
import matplotlib.pyplot as plt

# Шрифт с поддержкой кириллицы
plt.rcParams["font.family"] = "DejaVu Sans"

_COLORS = ["#2f6db0", "#4f9d4f", "#d98b2b", "#a05195", "#c0392b", "#16a085"]


def _to_bytes(fig) -> bytes:
    """Сохранить фигуру в PNG-байты (для отправки через Telegram)."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf.read()


def bar_chart(data, month: str) -> bytes:
    """Столбчатая диаграмма расходов по категориям."""
    names = [d["category_name"] for d in data]
    totals = [d["total"] for d in data]
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.bar(names, totals, color=_COLORS[0])
    ax.set_title(f"Расходы по категориям за {month}")
    ax.set_ylabel("Сумма, руб.")
    ax.set_xlabel("Категория")
    plt.xticks(rotation=30, ha="right")
    return _to_bytes(fig)


def pie_chart(data, month: str) -> bytes:
    """Круговая диаграмма структуры расходов."""
    names = [d["category_name"] for d in data]
    totals = [d["total"] for d in data]
    fig, ax = plt.subplots(figsize=(5, 4.5))
    ax.pie(totals, labels=names, autopct="%1.1f%%", startangle=90,
           colors=_COLORS[:len(names)])
    ax.set_title(f"Структура расходов за {month}")
    return _to_bytes(fig)


def trend_chart(summary) -> bytes:
    """Линейный график динамики доходов и расходов по месяцам."""
    months = [s["month"] for s in summary]
    incomes = [s["income"] for s in summary]
    expenses = [s["expense"] for s in summary]
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.plot(months, incomes, marker="o", label="Доходы", color="#4f9d4f")
    ax.plot(months, expenses, marker="o", label="Расходы", color="#c0392b")
    ax.set_title("Динамика доходов и расходов")
    ax.set_ylabel("Сумма, руб.")
    ax.set_xlabel("Месяц")
    ax.legend()
    ax.grid(alpha=0.3)
    return _to_bytes(fig)
