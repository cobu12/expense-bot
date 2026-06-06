import sqlite3
from datetime import datetime
from typing import List, Dict, Optional


class Database:
    """Слой доступа к данным бота учёта расходов.
    Инкапсулирует подключение к SQLite, создание схемы и все запросы."""

    def __init__(self, db_path: str = "finance.db"):
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.create_tables()

    # ------------------------------------------------------------------ #
    #  Схема БД
    # ------------------------------------------------------------------ #
    def create_tables(self):
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id     INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER UNIQUE NOT NULL,
            username    TEXT,
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS categories (
            category_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER REFERENCES users(user_id) ON DELETE CASCADE,
            name        TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS expenses (
            expense_id  INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER REFERENCES users(user_id) ON DELETE CASCADE,
            category_id INTEGER REFERENCES categories(category_id) ON DELETE SET NULL,
            amount      REAL NOT NULL,
            note        TEXT,
            spent_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS incomes (
            income_id   INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER REFERENCES users(user_id) ON DELETE CASCADE,
            amount      REAL NOT NULL,
            source      TEXT,
            received_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS budgets (
            budget_id    INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id      INTEGER REFERENCES users(user_id) ON DELETE CASCADE,
            category_id  INTEGER REFERENCES categories(category_id) ON DELETE CASCADE,
            month        TEXT NOT NULL,
            limit_amount REAL NOT NULL,
            UNIQUE(user_id, category_id, month)
        );

        CREATE TABLE IF NOT EXISTS recurring_payments (
            recurring_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id      INTEGER REFERENCES users(user_id) ON DELETE CASCADE,
            category_id  INTEGER REFERENCES categories(category_id) ON DELETE SET NULL,
            title        TEXT NOT NULL,
            amount       REAL NOT NULL,
            day_of_month INTEGER NOT NULL,
            is_active    BOOLEAN DEFAULT 1
        );
        """)
        self.conn.commit()

    # ------------------------------------------------------------------ #
    #  Пользователи
    # ------------------------------------------------------------------ #
    def get_or_create_user(self, telegram_id: int, username: str = "") -> Dict:
        """Вернуть пользователя по telegram_id, создав его при первом обращении.
        Новому пользователю назначается стартовый набор категорий."""
        user = self.get_user_by_tid(telegram_id)
        if user:
            return user
        cur = self.conn.cursor()
        cur.execute("INSERT INTO users (telegram_id, username, created_at) VALUES (?, ?, ?)",
                    (telegram_id, username, datetime.now().isoformat()))
        self.conn.commit()
        uid = cur.lastrowid
        for name in ("Продукты", "Транспорт", "Кафе", "Развлечения", "Жильё", "Прочее"):
            self.create_category(uid, name)
        return self.get_user_by_id(uid)

    def get_user_by_tid(self, telegram_id: int) -> Optional[Dict]:
        cur = self.conn.cursor()
        cur.execute("SELECT * FROM users WHERE telegram_id = ?", (telegram_id,))
        row = cur.fetchone()
        return dict(row) if row else None

    def get_user_by_id(self, user_id: int) -> Optional[Dict]:
        cur = self.conn.cursor()
        cur.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = cur.fetchone()
        return dict(row) if row else None

    # ------------------------------------------------------------------ #
    #  Категории
    # ------------------------------------------------------------------ #
    def create_category(self, user_id: int, name: str) -> int:
        cur = self.conn.cursor()
        cur.execute("INSERT INTO categories (user_id, name) VALUES (?, ?)", (user_id, name))
        self.conn.commit()
        return cur.lastrowid

    def list_categories(self, user_id: int) -> List[Dict]:
        cur = self.conn.cursor()
        cur.execute("SELECT * FROM categories WHERE user_id = ? ORDER BY name", (user_id,))
        return [dict(row) for row in cur.fetchall()]

    def get_category(self, category_id: int) -> Optional[Dict]:
        cur = self.conn.cursor()
        cur.execute("SELECT * FROM categories WHERE category_id = ?", (category_id,))
        row = cur.fetchone()
        return dict(row) if row else None

    def rename_category(self, category_id: int, name: str):
        self.conn.execute("UPDATE categories SET name = ? WHERE category_id = ?", (name, category_id))
        self.conn.commit()

    def delete_category(self, category_id: int):
        self.conn.execute("DELETE FROM categories WHERE category_id = ?", (category_id,))
        self.conn.commit()

    # ------------------------------------------------------------------ #
    #  Расходы
    # ------------------------------------------------------------------ #
    def add_expense(self, user_id: int, category_id: Optional[int], amount: float,
                    note: str = "", spent_at: str = None) -> int:
        when = spent_at or datetime.now().isoformat()
        cur = self.conn.cursor()
        cur.execute("""INSERT INTO expenses (user_id, category_id, amount, note, spent_at)
                       VALUES (?, ?, ?, ?, ?)""", (user_id, category_id, amount, note, when))
        self.conn.commit()
        return cur.lastrowid

    def list_expenses(self, user_id: int, month: str = None, limit: int = None) -> List[Dict]:
        sql = """
            SELECT e.expense_id, e.amount, e.note, e.spent_at, c.name AS category_name
            FROM expenses e
            LEFT JOIN categories c ON e.category_id = c.category_id
            WHERE e.user_id = ?
        """
        params = [user_id]
        if month:
            sql += " AND strftime('%Y-%m', e.spent_at) = ?"
            params.append(month)
        sql += " ORDER BY e.spent_at DESC"
        if limit:
            sql += f" LIMIT {int(limit)}"
        cur = self.conn.cursor()
        cur.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]

    def get_expense(self, expense_id: int) -> Optional[Dict]:
        cur = self.conn.cursor()
        cur.execute("SELECT * FROM expenses WHERE expense_id = ?", (expense_id,))
        row = cur.fetchone()
        return dict(row) if row else None

    def update_expense(self, expense_id: int, amount: float = None, note: str = None):
        updates, params = [], []
        if amount is not None:
            updates.append("amount = ?")
            params.append(amount)
        if note is not None:
            updates.append("note = ?")
            params.append(note)
        if not updates:
            return
        params.append(expense_id)
        self.conn.execute(f"UPDATE expenses SET {', '.join(updates)} WHERE expense_id = ?", params)
        self.conn.commit()

    def delete_expense(self, expense_id: int):
        self.conn.execute("DELETE FROM expenses WHERE expense_id = ?", (expense_id,))
        self.conn.commit()

    # ------------------------------------------------------------------ #
    #  Доходы
    # ------------------------------------------------------------------ #
    def add_income(self, user_id: int, amount: float, source: str = "",
                   received_at: str = None) -> int:
        when = received_at or datetime.now().isoformat()
        cur = self.conn.cursor()
        cur.execute("""INSERT INTO incomes (user_id, amount, source, received_at)
                       VALUES (?, ?, ?, ?)""", (user_id, amount, source, when))
        self.conn.commit()
        return cur.lastrowid

    def list_incomes(self, user_id: int, month: str = None) -> List[Dict]:
        sql = "SELECT * FROM incomes WHERE user_id = ?"
        params = [user_id]
        if month:
            sql += " AND strftime('%Y-%m', received_at) = ?"
            params.append(month)
        sql += " ORDER BY received_at DESC"
        cur = self.conn.cursor()
        cur.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]

    def delete_income(self, income_id: int):
        self.conn.execute("DELETE FROM incomes WHERE income_id = ?", (income_id,))
        self.conn.commit()

    # ------------------------------------------------------------------ #
    #  Бюджеты
    # ------------------------------------------------------------------ #
    def set_budget(self, user_id: int, category_id: int, month: str, limit_amount: float):
        """Установить/обновить месячный лимит по категории (UPSERT)."""
        self.conn.execute("""
            INSERT INTO budgets (user_id, category_id, month, limit_amount)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id, category_id, month)
            DO UPDATE SET limit_amount = excluded.limit_amount
        """, (user_id, category_id, month, limit_amount))
        self.conn.commit()

    def get_budget(self, user_id: int, category_id: int, month: str) -> Optional[Dict]:
        cur = self.conn.cursor()
        cur.execute("""SELECT * FROM budgets
                       WHERE user_id = ? AND category_id = ? AND month = ?""",
                    (user_id, category_id, month))
        row = cur.fetchone()
        return dict(row) if row else None

    def list_budgets(self, user_id: int, month: str) -> List[Dict]:
        cur = self.conn.cursor()
        cur.execute("""
            SELECT b.budget_id, b.limit_amount, c.name AS category_name, c.category_id
            FROM budgets b JOIN categories c ON b.category_id = c.category_id
            WHERE b.user_id = ? AND b.month = ? ORDER BY c.name
        """, (user_id, month))
        return [dict(row) for row in cur.fetchall()]

    def delete_budget(self, budget_id: int):
        self.conn.execute("DELETE FROM budgets WHERE budget_id = ?", (budget_id,))
        self.conn.commit()

    # ------------------------------------------------------------------ #
    #  Регулярные платежи
    # ------------------------------------------------------------------ #
    def add_recurring(self, user_id: int, category_id: Optional[int], title: str,
                      amount: float, day_of_month: int) -> int:
        cur = self.conn.cursor()
        cur.execute("""INSERT INTO recurring_payments
                       (user_id, category_id, title, amount, day_of_month, is_active)
                       VALUES (?, ?, ?, ?, ?, 1)""",
                    (user_id, category_id, title, amount, day_of_month))
        self.conn.commit()
        return cur.lastrowid

    def list_recurring(self, user_id: int, only_active: bool = True) -> List[Dict]:
        sql = """SELECT r.*, c.name AS category_name
                 FROM recurring_payments r
                 LEFT JOIN categories c ON r.category_id = c.category_id
                 WHERE r.user_id = ?"""
        if only_active:
            sql += " AND r.is_active = 1"
        sql += " ORDER BY r.day_of_month"
        cur = self.conn.cursor()
        cur.execute(sql, (user_id,))
        return [dict(row) for row in cur.fetchall()]

    def set_recurring_active(self, recurring_id: int, is_active: bool):
        self.conn.execute("UPDATE recurring_payments SET is_active = ? WHERE recurring_id = ?",
                          (1 if is_active else 0, recurring_id))
        self.conn.commit()

    def delete_recurring(self, recurring_id: int):
        self.conn.execute("DELETE FROM recurring_payments WHERE recurring_id = ?", (recurring_id,))
        self.conn.commit()

    # ------------------------------------------------------------------ #
    #  Аналитика
    # ------------------------------------------------------------------ #
    def spending_by_category(self, user_id: int, month: str) -> List[Dict]:
        cur = self.conn.cursor()
        cur.execute("""
            SELECT c.name AS category_name, SUM(e.amount) AS total
            FROM expenses e JOIN categories c ON e.category_id = c.category_id
            WHERE e.user_id = ? AND strftime('%Y-%m', e.spent_at) = ?
            GROUP BY c.category_id ORDER BY total DESC
        """, (user_id, month))
        return [dict(row) for row in cur.fetchall()]

    def total_spent(self, user_id: int, month: str) -> float:
        cur = self.conn.cursor()
        cur.execute("""SELECT COALESCE(SUM(amount), 0) AS total FROM expenses
                       WHERE user_id = ? AND strftime('%Y-%m', spent_at) = ?""",
                    (user_id, month))
        return cur.fetchone()['total']

    def total_income(self, user_id: int, month: str) -> float:
        cur = self.conn.cursor()
        cur.execute("""SELECT COALESCE(SUM(amount), 0) AS total FROM incomes
                       WHERE user_id = ? AND strftime('%Y-%m', received_at) = ?""",
                    (user_id, month))
        return cur.fetchone()['total']

    def monthly_summary(self, user_id: int) -> List[Dict]:
        """Помесячная сводка: доходы, расходы и сальдо."""
        cur = self.conn.cursor()
        cur.execute("""
            SELECT month,
                   SUM(income)  AS income,
                   SUM(expense) AS expense
            FROM (
                SELECT strftime('%Y-%m', received_at) AS month, amount AS income, 0 AS expense
                FROM incomes WHERE user_id = :uid
                UNION ALL
                SELECT strftime('%Y-%m', spent_at) AS month, 0 AS income, amount AS expense
                FROM expenses WHERE user_id = :uid
            )
            GROUP BY month ORDER BY month
        """, {"uid": user_id})
        result = []
        for row in cur.fetchall():
            d = dict(row)
            d['balance'] = (d['income'] or 0) - (d['expense'] or 0)
            result.append(d)
        return result

    def budget_status(self, user_id: int, month: str) -> List[Dict]:
        """Сопоставление лимитов и фактических расходов по категориям за месяц."""
        cur = self.conn.cursor()
        cur.execute("""
            SELECT c.name AS category_name, b.limit_amount,
                   COALESCE((
                       SELECT SUM(e.amount) FROM expenses e
                       WHERE e.category_id = b.category_id
                             AND strftime('%Y-%m', e.spent_at) = b.month
                   ), 0) AS spent
            FROM budgets b JOIN categories c ON b.category_id = c.category_id
            WHERE b.user_id = ? AND b.month = ? ORDER BY c.name
        """, (user_id, month))
        rows = []
        for row in cur.fetchall():
            d = dict(row)
            d['remaining'] = d['limit_amount'] - d['spent']
            d['percent'] = (d['spent'] / d['limit_amount'] * 100) if d['limit_amount'] else 0
            rows.append(d)
        return rows

    def close(self):
        self.conn.close()
