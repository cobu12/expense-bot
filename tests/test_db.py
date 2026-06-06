import pytest
from db import Database


@pytest.fixture
def db():
    """Временная БД в памяти — полная изоляция тестов."""
    database = Database(":memory:")
    yield database
    database.close()


def test_get_or_create_user(db):
    user = db.get_or_create_user(111, "anna")
    assert user["telegram_id"] == 111
    # повторный вызов не создаёт дубликат
    same = db.get_or_create_user(111, "anna")
    assert same["user_id"] == user["user_id"]
    # новому пользователю создан стартовый набор категорий
    assert len(db.list_categories(user["user_id"])) == 6


def test_category_crud(db):
    u = db.get_or_create_user(1)["user_id"]
    cid = db.create_category(u, "Спорт")
    assert db.get_category(cid)["name"] == "Спорт"
    db.rename_category(cid, "Фитнес")
    assert db.get_category(cid)["name"] == "Фитнес"
    db.delete_category(cid)
    assert db.get_category(cid) is None


def test_add_and_list_expenses(db):
    u = db.get_or_create_user(2)["user_id"]
    cid = db.create_category(u, "Продукты")
    db.add_expense(u, cid, 350.0, "магазин", "2026-05-10T10:00:00")
    db.add_expense(u, cid, 150.0, "", "2026-05-12T10:00:00")
    rows = db.list_expenses(u, month="2026-05")
    assert len(rows) == 2
    assert db.total_spent(u, "2026-05") == 500.0


def test_update_and_delete_expense(db):
    u = db.get_or_create_user(3)["user_id"]
    cid = db.create_category(u, "Кафе")
    eid = db.add_expense(u, cid, 200.0, spent_at="2026-05-01T10:00:00")
    db.update_expense(eid, amount=250.0)
    assert db.get_expense(eid)["amount"] == 250.0
    db.delete_expense(eid)
    assert db.get_expense(eid) is None


def test_spending_by_category(db):
    u = db.get_or_create_user(4)["user_id"]
    food = db.create_category(u, "Продукты")
    taxi = db.create_category(u, "Транспорт")
    db.add_expense(u, food, 100.0, spent_at="2026-05-10T10:00:00")
    db.add_expense(u, food, 50.0, spent_at="2026-05-12T10:00:00")
    db.add_expense(u, taxi, 80.0, spent_at="2026-05-15T10:00:00")
    stats = {s["category_name"]: s["total"] for s in db.spending_by_category(u, "2026-05")}
    assert stats["Продукты"] == 150.0
    assert stats["Транспорт"] == 80.0


def test_income_and_summary(db):
    u = db.get_or_create_user(5)["user_id"]
    cid = db.create_category(u, "Жильё")
    db.add_income(u, 5000.0, "Зарплата", "2026-05-01T09:00:00")
    db.add_expense(u, cid, 2000.0, spent_at="2026-05-05T09:00:00")
    assert db.total_income(u, "2026-05") == 5000.0
    may = [s for s in db.monthly_summary(u) if s["month"] == "2026-05"][0]
    assert may["income"] == 5000.0
    assert may["expense"] == 2000.0
    assert may["balance"] == 3000.0


def test_budget_upsert_and_status(db):
    u = db.get_or_create_user(6)["user_id"]
    cid = db.create_category(u, "Развлечения")
    db.set_budget(u, cid, "2026-05", 1000.0)
    db.set_budget(u, cid, "2026-05", 1500.0)   # UPSERT — перезапись
    assert db.get_budget(u, cid, "2026-05")["limit_amount"] == 1500.0
    db.add_expense(u, cid, 600.0, spent_at="2026-05-20T10:00:00")
    st = db.budget_status(u, "2026-05")[0]
    assert st["spent"] == 600.0
    assert st["remaining"] == 900.0


def test_recurring_payments(db):
    u = db.get_or_create_user(7)["user_id"]
    cid = db.create_category(u, "Жильё")
    rid = db.add_recurring(u, cid, "Аренда", 25000.0, 5)
    assert len(db.list_recurring(u)) == 1
    db.set_recurring_active(rid, False)
    assert len(db.list_recurring(u, only_active=True)) == 0
    db.delete_recurring(rid)
    assert len(db.list_recurring(u, only_active=False)) == 0
