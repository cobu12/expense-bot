import asyncio
import datetime
import logging

from aiogram import Bot, Dispatcher, Router, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message, CallbackQuery, BufferedInputFile,
    ReplyKeyboardMarkup, KeyboardButton,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

import charts
from config import BOT_TOKEN, DB_PATH
from db import Database

logging.basicConfig(level=logging.INFO)
router = Router()
db = Database(DB_PATH)


def current_month() -> str:
    return datetime.date.today().strftime("%Y-%m")


# ---------------------------------------------------------------------- #
#  Состояния FSM
# ---------------------------------------------------------------------- #
class AddExpense(StatesGroup):
    category = State()
    amount = State()
    note = State()


class AddIncome(StatesGroup):
    amount = State()
    source = State()


class SetBudget(StatesGroup):
    category = State()
    limit = State()


class AddCategory(StatesGroup):
    name = State()


# ---------------------------------------------------------------------- #
#  Клавиатуры
# ---------------------------------------------------------------------- #
def main_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Добавить расход"), KeyboardButton(text="Добавить доход")],
            [KeyboardButton(text="Мои расходы"), KeyboardButton(text="Статистика")],
            [KeyboardButton(text="Графики"), KeyboardButton(text="Бюджет")],
            [KeyboardButton(text="Категории"), KeyboardButton(text="Помощь")],
        ],
        resize_keyboard=True,
    )


def categories_kb(user_id: int, prefix: str):
    """Инлайн-клавиатура со списком категорий пользователя."""
    builder = InlineKeyboardBuilder()
    for cat in db.list_categories(user_id):
        builder.button(text=cat["name"], callback_data=f"{prefix}:{cat['category_id']}")
    builder.adjust(2)
    return builder.as_markup()


# ---------------------------------------------------------------------- #
#  Старт и помощь
# ---------------------------------------------------------------------- #
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    db.get_or_create_user(message.from_user.id, message.from_user.username or "")
    await message.answer(
        "Привет! Я помогу вести учёт расходов за месяц.\n"
        "Добавляйте траты, ставьте лимиты и смотрите статистику и графики.\n\n"
        "Выберите действие на клавиатуре ниже.",
        reply_markup=main_kb(),
    )


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Действие отменено.", reply_markup=main_kb())


@router.message(F.text == "Помощь")
@router.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "Возможности бота:\n"
        "• Добавить расход / доход — записать операцию.\n"
        "• Мои расходы — список трат за текущий месяц.\n"
        "• Статистика — суммы по категориям и сальдо.\n"
        "• Графики — диаграммы расходов.\n"
        "• Бюджет — лимиты по категориям и контроль их исполнения.\n"
        "• Категории — управление списком категорий.\n"
        "Команда /cancel прерывает текущий ввод.",
        reply_markup=main_kb(),
    )


# ---------------------------------------------------------------------- #
#  Добавление расхода (FSM)
# ---------------------------------------------------------------------- #
@router.message(F.text == "Добавить расход")
async def expense_start(message: Message, state: FSMContext):
    user = db.get_or_create_user(message.from_user.id)
    await state.set_state(AddExpense.category)
    await message.answer("Выберите категорию расхода:",
                         reply_markup=categories_kb(user["user_id"], "exp"))


@router.callback_query(AddExpense.category, F.data.startswith("exp:"))
async def expense_category(call: CallbackQuery, state: FSMContext):
    category_id = int(call.data.split(":")[1])
    await state.update_data(category_id=category_id)
    await state.set_state(AddExpense.amount)
    cat = db.get_category(category_id)
    await call.message.edit_text(f"Категория: {cat['name']}\nВведите сумму расхода:")
    await call.answer()


@router.message(AddExpense.amount)
async def expense_amount(message: Message, state: FSMContext):
    try:
        amount = float(message.text.replace(",", "."))
        if amount <= 0:
            raise ValueError
    except ValueError:
        await message.answer("Введите положительное число, например 350")
        return
    await state.update_data(amount=amount)
    await state.set_state(AddExpense.note)
    await message.answer("Добавьте комментарий или отправьте «-», чтобы пропустить:")


@router.message(AddExpense.note)
async def expense_note(message: Message, state: FSMContext):
    data = await state.get_data()
    note = "" if message.text.strip() == "-" else message.text.strip()
    user = db.get_or_create_user(message.from_user.id)
    db.add_expense(user["user_id"], data["category_id"], data["amount"], note)
    spent = db.total_spent(user["user_id"], current_month())
    await state.clear()
    cat = db.get_category(data["category_id"])
    await message.answer(
        f"Расход добавлен: {data['amount']:.2f} руб. ({cat['name']}).\n"
        f"Всего за {current_month()}: {spent:.2f} руб.",
        reply_markup=main_kb(),
    )


# ---------------------------------------------------------------------- #
#  Добавление дохода (FSM)
# ---------------------------------------------------------------------- #
@router.message(F.text == "Добавить доход")
async def income_start(message: Message, state: FSMContext):
    db.get_or_create_user(message.from_user.id)
    await state.set_state(AddIncome.amount)
    await message.answer("Введите сумму дохода:")


@router.message(AddIncome.amount)
async def income_amount(message: Message, state: FSMContext):
    try:
        amount = float(message.text.replace(",", "."))
        if amount <= 0:
            raise ValueError
    except ValueError:
        await message.answer("Введите положительное число.")
        return
    await state.update_data(amount=amount)
    await state.set_state(AddIncome.source)
    await message.answer("Укажите источник дохода (или «-»):")


@router.message(AddIncome.source)
async def income_source(message: Message, state: FSMContext):
    data = await state.get_data()
    source = "" if message.text.strip() == "-" else message.text.strip()
    user = db.get_or_create_user(message.from_user.id)
    db.add_income(user["user_id"], data["amount"], source)
    await state.clear()
    await message.answer(f"Доход {data['amount']:.2f} руб. добавлен.", reply_markup=main_kb())


# ---------------------------------------------------------------------- #
#  Список расходов
# ---------------------------------------------------------------------- #
@router.message(F.text == "Мои расходы")
async def my_expenses(message: Message):
    user = db.get_or_create_user(message.from_user.id)
    rows = db.list_expenses(user["user_id"], month=current_month())
    if not rows:
        await message.answer("За текущий месяц расходов нет.", reply_markup=main_kb())
        return
    lines = [f"Расходы за {current_month()}:\n"]
    for r in rows:
        date = r["spent_at"][:10]
        note = f" — {r['note']}" if r["note"] else ""
        lines.append(f"{date}  {r['category_name']}  {r['amount']:.0f} руб.{note}")
    await message.answer("\n".join(lines), reply_markup=main_kb())


# ---------------------------------------------------------------------- #
#  Статистика
# ---------------------------------------------------------------------- #
@router.message(F.text == "Статистика")
async def statistics(message: Message):
    user = db.get_or_create_user(message.from_user.id)
    month = current_month()
    spent = db.total_spent(user["user_id"], month)
    income = db.total_income(user["user_id"], month)
    by_cat = db.spending_by_category(user["user_id"], month)
    lines = [f"Статистика за {month}",
             f"Доходы: {income:.0f} руб.",
             f"Расходы: {spent:.0f} руб.",
             f"Сальдо: {income - spent:.0f} руб.", ""]
    if by_cat:
        lines.append("По категориям:")
        for c in by_cat:
            share = (c["total"] / spent * 100) if spent else 0
            lines.append(f"  {c['category_name']}: {c['total']:.0f} руб. ({share:.0f}%)")
    await message.answer("\n".join(lines), reply_markup=main_kb())


# ---------------------------------------------------------------------- #
#  Графики
# ---------------------------------------------------------------------- #
@router.message(F.text == "Графики")
async def graphs(message: Message):
    user = db.get_or_create_user(message.from_user.id)
    month = current_month()
    data = db.spending_by_category(user["user_id"], month)
    if not data:
        await message.answer("Недостаточно данных для графиков.", reply_markup=main_kb())
        return
    await message.answer_photo(
        BufferedInputFile(charts.bar_chart(data, month), filename="bar.png"),
        caption="Расходы по категориям")
    await message.answer_photo(
        BufferedInputFile(charts.pie_chart(data, month), filename="pie.png"),
        caption="Структура расходов")
    summary = db.monthly_summary(user["user_id"])
    if len(summary) >= 2:
        await message.answer_photo(
            BufferedInputFile(charts.trend_chart(summary), filename="trend.png"),
            caption="Динамика по месяцам", reply_markup=main_kb())


# ---------------------------------------------------------------------- #
#  Бюджет
# ---------------------------------------------------------------------- #
@router.message(F.text == "Бюджет")
async def budget_menu(message: Message):
    builder = InlineKeyboardBuilder()
    builder.button(text="Установить лимит", callback_data="bud:set")
    builder.button(text="Состояние бюджета", callback_data="bud:status")
    builder.adjust(1)
    await message.answer("Бюджет на месяц:", reply_markup=builder.as_markup())


@router.callback_query(F.data == "bud:status")
async def budget_status(call: CallbackQuery):
    user = db.get_or_create_user(call.from_user.id)
    rows = db.budget_status(user["user_id"], current_month())
    if not rows:
        await call.message.edit_text("Лимиты ещё не заданы.")
        await call.answer()
        return
    lines = [f"Бюджет за {current_month()}:\n"]
    for r in rows:
        mark = "превышен!" if r["remaining"] < 0 else "ок"
        lines.append(f"{r['category_name']}: {r['spent']:.0f}/{r['limit_amount']:.0f} руб. "
                     f"({r['percent']:.0f}%) — {mark}")
    await call.message.edit_text("\n".join(lines))
    await call.answer()


@router.callback_query(F.data == "bud:set")
async def budget_set_start(call: CallbackQuery, state: FSMContext):
    user = db.get_or_create_user(call.from_user.id)
    await state.set_state(SetBudget.category)
    await call.message.edit_text("Выберите категорию для лимита:",
                                 reply_markup=categories_kb(user["user_id"], "bud"))
    await call.answer()


@router.callback_query(SetBudget.category, F.data.startswith("bud:"))
async def budget_set_category(call: CallbackQuery, state: FSMContext):
    category_id = int(call.data.split(":")[1])
    await state.update_data(category_id=category_id)
    await state.set_state(SetBudget.limit)
    cat = db.get_category(category_id)
    await call.message.edit_text(f"Категория: {cat['name']}\nВведите месячный лимит:")
    await call.answer()


@router.message(SetBudget.limit)
async def budget_set_limit(message: Message, state: FSMContext):
    try:
        limit = float(message.text.replace(",", "."))
    except ValueError:
        await message.answer("Введите число.")
        return
    data = await state.get_data()
    user = db.get_or_create_user(message.from_user.id)
    db.set_budget(user["user_id"], data["category_id"], current_month(), limit)
    await state.clear()
    await message.answer(f"Лимит {limit:.0f} руб. установлен.", reply_markup=main_kb())


# ---------------------------------------------------------------------- #
#  Категории
# ---------------------------------------------------------------------- #
@router.message(F.text == "Категории")
async def categories_view(message: Message):
    user = db.get_or_create_user(message.from_user.id)
    cats = db.list_categories(user["user_id"])
    text = "Ваши категории:\n" + "\n".join(f"• {c['name']}" for c in cats)
    builder = InlineKeyboardBuilder()
    builder.button(text="Добавить категорию", callback_data="cat:add")
    await message.answer(text, reply_markup=builder.as_markup())


@router.callback_query(F.data == "cat:add")
async def category_add_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(AddCategory.name)
    await call.message.edit_text("Введите название новой категории:")
    await call.answer()


@router.message(AddCategory.name)
async def category_add_name(message: Message, state: FSMContext):
    user = db.get_or_create_user(message.from_user.id)
    db.create_category(user["user_id"], message.text.strip())
    await state.clear()
    await message.answer(f"Категория «{message.text.strip()}» добавлена.", reply_markup=main_kb())


# ---------------------------------------------------------------------- #
#  Точка входа
# ---------------------------------------------------------------------- #
async def main():
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
