import logging
import os
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters
)
from variants import VARIANTS
from ai_checker import check_open_answer

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
ANTHROPIC_API_KEY = os.environ.get("GEMINI_API_KEY", "")

# ──────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────

def get_main_menu_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📝 Решать задачи", callback_data="solve")],
        [InlineKeyboardButton("💳 Подписка", callback_data="subscription")],
        [InlineKeyboardButton("ℹ️ Инфо о боте", callback_data="info")],
    ])

def get_variants_keyboard():
    buttons = []
    for v_id, v_data in VARIANTS.items():
        buttons.append([InlineKeyboardButton(
            f"📄 {v_data['title']}", callback_data=f"variant_{v_id}"
        )])
    buttons.append([InlineKeyboardButton("◀️ Назад", callback_data="back_main")])
    return InlineKeyboardMarkup(buttons)

def get_part1_nav_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("◀️ Главное меню", callback_data="back_main")]
    ])

def total_score_summary(scores: dict, variant_id: str) -> str:
    variant = VARIANTS[variant_id]
    tasks = variant["tasks"]
    total_earned = sum(scores.values())
    total_max = sum(t["max_score"] for t in tasks)
    lines = ["📊 *Итоги варианта:*\n"]
    for i, task in enumerate(tasks, 1):
        earned = scores.get(i, 0)
        max_s = task["max_score"]
        status = "✅" if earned == max_s else ("⚠️" if earned > 0 else "❌")
        lines.append(f"{status} Задание {i}: {earned}/{max_s}")
    lines.append(f"\n🏆 *Итого: {total_earned}/{total_max} баллов*")
    primary_score = convert_to_primary(total_earned)
    lines.append(f"📈 Первичный балл: *{primary_score}*")
    return "\n".join(lines)

def convert_to_primary(raw: int) -> int:
    """Very rough approximation of primary -> test score for social studies."""
    # EGE social studies 2026: max primary ~65, max test 100
    table = {
        0: 0, 1: 3, 2: 5, 3: 7, 4: 9, 5: 11, 6: 13, 7: 15, 8: 17,
        9: 19, 10: 21, 11: 23, 12: 25, 13: 27, 14: 29, 15: 31,
        16: 33, 17: 35, 18: 37, 19: 39, 20: 42, 21: 44, 22: 46,
        23: 49, 24: 52, 25: 55, 26: 57, 27: 59, 28: 62, 29: 65,
        30: 67, 31: 70, 32: 72, 33: 74, 34: 77, 35: 80, 36: 82,
        37: 85, 38: 88, 39: 90, 40: 93, 41: 96, 42: 98, 43: 100,
    }
    # max raw ≈ 65 in our variant
    idx = min(raw, 43)
    return table.get(idx, 100)

# ──────────────────────────────────────────────
# SEND TASK
# ──────────────────────────────────────────────

async def send_task(update: Update, context: ContextTypes.DEFAULT_TYPE):
    variant_id = context.user_data.get("variant_id")
    task_num = context.user_data.get("current_task", 1)
    variant = VARIANTS[variant_id]
    tasks = variant["tasks"]

    if task_num > len(tasks):
        # All done
        scores = context.user_data.get("scores", {})
        summary = total_score_summary(scores, variant_id)
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("◀️ Главное меню", callback_data="back_main")]
        ])
        msg = update.message or update.callback_query.message
        await msg.reply_text(
            summary + "\n\n_Отличная работа! Продолжай готовиться к ЕГЭ 💪_",
            parse_mode="Markdown",
            reply_markup=keyboard
        )
        return

    task = tasks[task_num - 1]
    context.user_data["awaiting_answer"] = True

    is_part2 = task.get("type") == "open"
    prefix = ""
    if task_num == 1:
        prefix = (
            "📌 *Внимание!* В заданиях 1–18 ответы вводятся *только цифрами* "
            "без пробелов, запятых и специальных знаков. Например: `123`\n\n"
        )
    if task_num == 17:
        prefix = (
            "✍️ *Начинается часть 2 — развёрнутые ответы.*\n"
            "Здесь нужно давать полные, обоснованные ответы. "
            "Они оцениваются по критериям.\n\n"
        )

    text = (
        f"{prefix}"
        f"*Задание {task_num}* (макс. {task['max_score']} балл(а/ов))\n\n"
        f"{task['question']}"
    )

    msg = update.message or update.callback_query.message
    await msg.reply_text(text, parse_mode="Markdown")

# ──────────────────────────────────────────────
# ANSWER HANDLER
# ──────────────────────────────────────────────

async def handle_answer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get("awaiting_answer"):
        return

    variant_id = context.user_data.get("variant_id")
    if not variant_id:
        return

    task_num = context.user_data.get("current_task", 1)
    variant = VARIANTS[variant_id]
    tasks = variant["tasks"]
    task = tasks[task_num - 1]

    user_answer = update.message.text.strip()
    context.user_data["awaiting_answer"] = False

    if task.get("type") == "open":
        # AI grading
        await update.message.reply_text("🤖 Проверяю ваш ответ с помощью ИИ...")
        result = await check_open_answer(
            question=task["question"],
            user_answer=user_answer,
            ideal_answer=task["answer"],
            criteria=task["criteria"],
            max_score=task["max_score"],
            api_key=ANTHROPIC_API_KEY
        )
        earned = result["score"]
        feedback = result["feedback"]
    else:
        correct = str(task["answer"]).strip()
        if user_answer == correct:
            earned = task["max_score"]
            feedback = f"✅ *Верно!* Правильный ответ: `{correct}`\n\n_{task.get('explanation', '')}_"
        else:
            earned = 0
            feedback = (
                f"❌ *Неверно.* Вы ответили: `{user_answer}`\n"
                f"✔️ Правильный ответ: `{correct}`\n\n"
                f"💡 *Пояснение:* {task.get('explanation', '')}"
            )

    if "scores" not in context.user_data:
        context.user_data["scores"] = {}
    context.user_data["scores"][task_num] = earned

    score_line = f"\n\n📊 *Балл за задание {task_num}: {earned}/{task['max_score']}*"
    await update.message.reply_text(feedback + score_line, parse_mode="Markdown")

    # Next task
    context.user_data["current_task"] = task_num + 1
    await send_task(update, context)

# ──────────────────────────────────────────────
# COMMAND & CALLBACK HANDLERS
# ──────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "👋 Привет! Я *ЕГЭ-бот по обществознанию* — помогу тебе подготовиться "
        "к экзамену прямо в Telegram!\n\n"
        "📚 Здесь ты найдёшь варианты ЕГЭ с автопроверкой, разбором ошибок "
        "и оценкой развёрнутых ответов с помощью ИИ.\n\n"
        "Выбери действие:",
        parse_mode="Markdown",
        reply_markup=get_main_menu_keyboard()
    )

async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "back_main":
        context.user_data.clear()
        await query.message.reply_text(
            "🏠 *Главное меню*\nВыбери действие:",
            parse_mode="Markdown",
            reply_markup=get_main_menu_keyboard()
        )

    elif data == "solve":
        await query.message.reply_text(
            "📂 *Выбери вариант:*",
            parse_mode="Markdown",
            reply_markup=get_variants_keyboard()
        )

    elif data.startswith("variant_"):
        variant_id = data.replace("variant_", "")
        if variant_id not in VARIANTS:
            await query.message.reply_text("❌ Вариант не найден.")
            return
        context.user_data["variant_id"] = variant_id
        context.user_data["current_task"] = 1
        context.user_data["scores"] = {}
        variant = VARIANTS[variant_id]
        await query.message.reply_text(
            f"🚀 *{variant['title']}*\n\n{variant.get('description', '')}\n\n"
            "Начинаем! Отвечай на каждое задание в чате.",
            parse_mode="Markdown"
        )
        await send_task(update, context)

    elif data == "subscription":
        await query.message.reply_text(
            "💳 *Подписка ЕГЭ-PRO*\n\n"
            "✅ Полный доступ ко всем вариантам\n"
            "✅ Неограниченное количество попыток\n"
            "✅ Статистика прогресса\n"
            "✅ ИИ-проверка развёрнутых ответов\n\n"
            "💰 *Стоимость: 290 ₽/месяц*\n\n"
            "_Подписка скоро будет доступна! Следи за обновлениями._",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("◀️ Назад", callback_data="back_main")]
            ])
        )

    elif data == "info":
        await query.message.reply_text(
            "ℹ️ *О боте*\n\n"
            "Этот бот создан командой студентов курса «Электронный Бизнес 2026» "
            "для подготовки к ЕГЭ по обществознанию.\n\n"
            "🎯 *Функции:*\n"
            "• Задания в формате реального ЕГЭ\n"
            "• Автопроверка части 1\n"
            "• ИИ-оценка части 2\n"
            "• Разбор ошибок с пояснениями\n\n"
            "👥 *Команда:* Чевтаев Д., Алборова В., Родионова К., Александров А.",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("◀️ Назад", callback_data="back_main")]
            ])
        )

def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(callback_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_answer))
    logger.info("Bot started.")
    app.run_polling()

if __name__ == "__main__":
    main()
