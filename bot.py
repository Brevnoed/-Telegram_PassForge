import logging
import html
import traceback
import re

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler, filters,
    ConversationHandler, ContextTypes, CallbackQueryHandler
)

import config
import db
from passgen import generator, check_password_safety

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

SETINFO_NAME, SETINFO_BIRTH = range(2)


def admin_only(func):
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user.id not in config.ADMIN_IDS:
            await update.message.reply_text("⛔ Доступ запрещён.")
            return
        return await func(update, context)
    return wrapper


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    db.register_user(user.id, user.username or "", user.first_name or "", user.last_name or "")
    welcome = (
        "👋 Привет! Я бот для генерации криптографически надёжных паролей.\n\n"
        "🔹 Отправь /generate и введи ключевое слово.\n"
        "🔹 Я превращу его в сложный пароль, перемешав символы, изменив регистр и добавив цифры и спецсимволы.\n"
        "🔹 Все сгенерированные пароли сохраняются в твоей личной истории — /history.\n"
        "🔹 Если хотите отчистить историю паролей, воспользуйтесь — /clearhistory.\n"
        "🔹 Чтобы я проверял пароли на твои личные данные, выполни /setinfo.\n\n"
        "💡 *Важно*: если слово состоит только из русских букв — будут добавляться только русские; "
        "если из английских — только английские. Смешанные слова обогащаются символами обоих алфавитов."
    )
    await update.message.reply_text(welcome, parse_mode="Markdown")

async def generate_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🔑 Введи ключевое слово:")

async def handle_keyword(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return
    text = update.message.text.strip()
    if not text:
        await update.message.reply_text("❌ Пустое слово не подойдёт. /generate")
        return

    user = update.effective_user
    db.register_user(user.id, user.username or "", user.first_name or "", user.last_name or "")

    try:
        password = generator.generate(text)
        user_info = db.get_user_info(user.id)
        blacklist = db.get_blacklist()
        warnings = check_password_safety(password, text, user_info, blacklist)

        db.save_password(user.id, text, password)

        msg = f"✅ *Исходное слово*: `{html.escape(text)}`\n🔐 *Пароль*: `{html.escape(password)}`"
        if warnings:
            msg += "\n\n" + "\n".join(warnings)

        keyboard = [[InlineKeyboardButton("🔐 Скопировать пароль", callback_data="noop")]]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=reply_markup)
    except Exception as e:
        db.log_error(user.id, "/generate", str(e))
        logger.error(f"Generate error: {e}\n{traceback.format_exc()}")
        await update.message.reply_text("⚠️ Ошибка генерации. Попробуйте позже.")

async def history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    rows = db.get_user_history(user_id, limit=10)
    if not rows:
        await update.message.reply_text("📭 Твоя история паролей пока пуста. Используй /generate.")
        return
    lines = ["📋 *Твои последние пароли:*\n"]
    for kw, pwd, dt in rows:
        lines.append(f"• `{html.escape(kw)}` → `{html.escape(pwd)}` ({dt})")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    help_text = (
        "📚 *Справка по командам*\n\n"
        "/start — Начало работы и регистрация\n"
        "/generate — Сгенерировать пароль по ключевому слову\n"
        "/history — Посмотреть последние 10 паролей\n"
        "/clearhistory — Очистить всю историю паролей\n"
        "/setinfo — Указать личные данные (имя, дату рождения) для проверки безопасности\n"
        "/help — Показать эту справку\n\n")
    await update.message.reply_text(help_text, parse_mode="Markdown")


async def setinfo_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Введите ваше имя и фамилию (например, Иван Петров):")
    return SETINFO_NAME

async def setinfo_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    if not text:
        await update.message.reply_text("Имя не может быть пустым. Попробуйте снова:")
        return SETINFO_NAME
    parts = text.split(maxsplit=1)
    first_name = parts[0]
    last_name = parts[1] if len(parts) > 1 else ""
    context.user_data['first_name'] = first_name
    context.user_data['last_name'] = last_name
    await update.message.reply_text("Введите дату рождения в формате ДД.ММ.ГГГГ:")
    return SETINFO_BIRTH

async def setinfo_birth(update: Update, context: ContextTypes.DEFAULT_TYPE):
    birth_date = update.message.text.strip()
    if not re.match(r'\d{2}[.\-]\d{2}[.\-]\d{4}', birth_date):
        await update.message.reply_text("Неверный формат. Используйте ДД.ММ.ГГГГ. Попробуйте снова:")
        return SETINFO_BIRTH
    user_id = update.effective_user.id
    first_name = context.user_data.get('first_name', '')
    last_name = context.user_data.get('last_name', '')
    db.save_user_info(user_id, first_name, last_name, birth_date)
    await update.message.reply_text("✅ Личные данные сохранены. Теперь бот будет проверять пароли на их наличие.")
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Операция отменена.")
    return ConversationHandler.END


async def clear_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Запрос подтверждения на удаление всей истории."""
    keyboard = [
        [
            InlineKeyboardButton("✅ Да, удалить всё", callback_data="clear_history_confirm"),
            InlineKeyboardButton("❌ Отмена", callback_data="clear_history_cancel"),
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "⚠️ *Вы уверены, что хотите удалить ВСЮ историю ваших паролей?*\n"
        "Это действие нельзя отменить.",
        parse_mode="Markdown",
        reply_markup=reply_markup
    )


async def clear_history_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка нажатий на кнопки подтверждения очистки истории."""
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    data = query.data

    if data == "clear_history_confirm":
        import sqlite3
        with sqlite3.connect(db.DB_NAME) as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM passwords WHERE user_id = ?", (user_id,))
        await query.edit_message_text("✅ Ваша история паролей полностью очищена.")
    elif data == "clear_history_cancel":
        await query.edit_message_text("❌ Очистка истории отменена.")


@admin_only
async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    stats = db.get_statistics()
    msg = (
        "🛠 *Админ‑панель*\n\n"
        f"👥 Пользователей: {stats['total_users']}\n"
        f"🔐 Всего паролей: {stats['total_passwords']}\n"
        f"📈 Паролей за 24ч: {stats['passwords_24h']}\n"
        f"⚠️ Ошибок за 24ч: {stats['errors_24h']}\n\n"
        "Доступные команды:\n"
        "`/stats` — подробная статистика\n"
        "`/errors` — последние ошибки\n"
        "`/broadcast ТЕКСТ` — рассылка всем\n"
        "`/blacklist` — показать чёрный список\n"
        "`/addblacklist слово` — добавить в ЧС\n"
        "`/delblacklist слово` — удалить из ЧС"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")

@admin_only
async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = db.get_statistics()
    msg = (
        "📊 *Статистика бота*\n\n"
        f"👥 Всего пользователей: {s['total_users']}\n"
        f"🔐 Сгенерировано паролей: {s['total_passwords']}\n"
        f"⏱️ Паролей за 24 часа: {s['passwords_24h']}\n"
        f"⚠️ Ошибок за 24 часа: {s['errors_24h']}"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")

@admin_only
async def errors(update: Update, context: ContextTypes.DEFAULT_TYPE):
    import sqlite3
    with sqlite3.connect(db.DB_NAME) as conn:
        cur = conn.cursor()
        cur.execute('''
            SELECT user_id, command, error_message, created_at
            FROM errors
            ORDER BY created_at DESC
            LIMIT 10
        ''')
        rows = cur.fetchall()
    if not rows:
        await update.message.reply_text("✅ Ошибок не зафиксировано.")
        return
    lines = ["⚠️ *Последние ошибки:*\n"]
    for uid, cmd, err, dt in rows:
        lines.append(f"• `{uid}` | {cmd} | `{html.escape(err[:50])}` | {dt}")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

@admin_only
async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = ' '.join(context.args)
    if not text:
        await update.message.reply_text("❌ Укажи текст рассылки: `/broadcast Привет всем!`")
        return
    import sqlite3
    with sqlite3.connect(db.DB_NAME) as conn:
        cur = conn.cursor()
        cur.execute('SELECT user_id FROM users')
        users = [row[0] for row in cur.fetchall()]
    success = 0
    failed = 0
    for uid in users:
        try:
            await context.bot.send_message(chat_id=uid, text=f"📢 {text}")
            success += 1
        except Exception:
            failed += 1
    await update.message.reply_text(
        f"✅ Рассылка завершена.\n"
        f"• Успешно: {success}\n"
        f"• Ошибок: {failed}"
    )

@admin_only
async def add_blacklist(update: Update, context: ContextTypes.DEFAULT_TYPE):
    word = ' '.join(context.args).strip()
    if not word:
        await update.message.reply_text("❌ Укажите слово: /addblacklist qwerty")
        return
    if db.add_blacklist_word(word):
        await update.message.reply_text(f"✅ Слово '{word}' добавлено в чёрный список.")
    else:
        await update.message.reply_text(f"⚠️ Слово '{word}' уже есть в чёрном списке.")

@admin_only
async def del_blacklist(update: Update, context: ContextTypes.DEFAULT_TYPE):
    word = ' '.join(context.args).strip()
    if not word:
        await update.message.reply_text("❌ Укажите слово: /delblacklist qwerty")
        return
    db.remove_blacklist_word(word)
    await update.message.reply_text(f"✅ Слово '{word}' удалено из чёрного списка.")

@admin_only
async def show_blacklist(update: Update, context: ContextTypes.DEFAULT_TYPE):
    words = db.get_blacklist()
    if not words:
        await update.message.reply_text("📭 Чёрный список пуст.")
    else:
        text = "📋 *Чёрный список слов:*\n" + "\n".join(f"• `{w}`" for w in words)
        await update.message.reply_text(text, parse_mode="Markdown")


def main():
    db.init_db()
    app = Application.builder().token(config.BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("generate", generate_cmd))
    app.add_handler(CommandHandler("history", history))
    app.add_handler(CommandHandler("admin", admin))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CommandHandler("errors", errors))
    app.add_handler(CommandHandler("broadcast", broadcast))
    app.add_handler(CommandHandler("addblacklist", add_blacklist))
    app.add_handler(CommandHandler("delblacklist", del_blacklist))
    app.add_handler(CommandHandler("blacklist", show_blacklist))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("clearhistory", clear_history))
    app.add_handler(CallbackQueryHandler(clear_history_callback, pattern="^clear_history_"))

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler('setinfo', setinfo_start)],
        states={
            SETINFO_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, setinfo_name)],
            SETINFO_BIRTH: [MessageHandler(filters.TEXT & ~filters.COMMAND, setinfo_birth)],
        },
        fallbacks=[CommandHandler('cancel', cancel)],
    )
    app.add_handler(conv_handler)

    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_keyword))

    logger.info("Бот запущен...")
    app.run_polling()

main()
