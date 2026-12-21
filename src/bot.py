import logging
import os
from datetime import time
from decimal import Decimal

import psycopg2
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("cbar-bot")


def get_allowed_ids() -> set[int]:
    raw = os.getenv("ALLOWED_CHAT_IDS", "")
    ids: set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if part:
            try:
                ids.add(int(part))
            except ValueError:
                logger.warning("Yanlış ALLOWED_CHAT_IDS dəyəri: %s", part)
    return ids


def is_authorized(update: Update) -> bool:
    allowed = get_allowed_ids()
    if not allowed:
        return False
    chat_id = update.effective_chat.id if update.effective_chat else None
    user_id = update.effective_user.id if update.effective_user else None
    return (chat_id in allowed) or (user_id in allowed)


def get_db_connection():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "db"),
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.getenv("DB_NAME", "fx_pipeline"),
        user=os.getenv("DB_USER", "fx_user"),
        password=os.getenv("DB_PASSWORD", ""),
    )


def fetch_latest_rates(codes: tuple[str, ...] = ("USD", "EUR", "GBP", "TRY", "RUB")):
    query = """
        WITH latest_date AS (
            SELECT MAX(rate_date) AS max_d FROM exchange_rates
        )
        SELECT r.rate_date, r.currency_code, r.currency_name, r.unit_rate
        FROM exchange_rates r
        JOIN latest_date ld ON r.rate_date = ld.max_d
        WHERE r.currency_code = ANY(%s)
        ORDER BY r.currency_code;
    """
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (list(codes),))
            return cur.fetchall()


def fetch_single_latest_rate(code: str):
    query = """
        SELECT rate_date, currency_code, currency_name, unit_rate
        FROM exchange_rates
        WHERE currency_code = %s
        ORDER BY rate_date DESC
        LIMIT 1;
    """
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (code.upper(),))
            return cur.fetchone()


def fetch_last_7_days(code: str):
    query = """
        SELECT rate_date, unit_rate
        FROM exchange_rates
        WHERE currency_code = %s
        ORDER BY rate_date DESC
        LIMIT 7;
    """
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (code.upper(),))
            rows = cur.fetchall()
    return list(reversed(rows))


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return
    msg = (
        "Salam! Mərkəzi Bank məzənnə botu aktivdir.\n\n"
        "Əmrlər:\n"
        "• /rates — Son gündəki əsas məzənnələr\n"
        "• /convert 100 USD — Valyutanı AZN-ə çevir (məs: /convert 100 USD)\n"
        "• /history USD — Seçilmiş valyutanın son 7 qeydinin dəyişimi"
    )
    await update.message.reply_text(msg)


async def rates_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return
    try:
        rows = fetch_latest_rates()
        if not rows:
            await update.message.reply_text("Bazada hələ məzənnə məlumatı yoxdur.")
            return
        rate_date = rows[0][0]
        lines = [f"📊 *CBAR Məzənnələri ({rate_date})*"]
        for _, code, name, unit_rate in rows:
            lines.append(f"• *{code}* ({name}): `{Decimal(unit_rate):.4f}` AZN")
        await update.message.reply_text("\n".join(lines), parse_mode="Markdown")
    except Exception as e:
        logger.exception("/rates xətası: %s", e)
        await update.message.reply_text("Məzənnələr oxunarkən xəta baş verdi, amma bot işləyir.")


async def convert_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return
    try:
        if len(context.args) < 2:
            await update.message.reply_text("İstifadə qaydası: `/convert 100 USD`", parse_mode="Markdown")
            return
        amount_raw = context.args[0].replace(",", ".")
        code = context.args[1].upper().strip()
        amount = Decimal(amount_raw)
        if amount <= 0:
            await update.message.reply_text("Məbləğ 0-dan böyük olmalıdır.")
            return

        row = fetch_single_latest_rate(code)
        if not row:
            await update.message.reply_text(f"`{code}` valyutası bazada tapılmadı.", parse_mode="Markdown")
            return

        rate_date, _, name, unit_rate = row
        result = (amount * Decimal(unit_rate)).quantize(Decimal("0.01"))
        await update.message.reply_text(
            f"💱 *{amount} {code}* ({name}) = *{result} AZN*\n"
            f"Məzənnə (`{rate_date}`): 1 {code} = `{Decimal(unit_rate):.4f}` AZN",
            parse_mode="Markdown",
        )
    except Exception as e:
        logger.exception("/convert xətası: %s", e)
        await update.message.reply_text("Hesablama zamanı xəta baş verdi. Nümunə: `/convert 100 USD`", parse_mode="Markdown")


async def history_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return
    try:
        code = context.args[0].upper().strip() if context.args else "USD"
        rows = fetch_last_7_days(code)
        if not rows:
            await update.message.reply_text(f"`{code}` üçün tarixçə tapılmadı.", parse_mode="Markdown")
            return

        lines = [f"📈 *{code} — Son {len(rows)} qeydin dəyişimi*"]
        prev_val = None
        for r_date, u_rate in rows:
            cur_val = Decimal(u_rate)
            if prev_val is None:
                diff_str = ""
            else:
                diff = cur_val - prev_val
                sign = "+" if diff > 0 else ""
                diff_str = f" ({sign}{diff:.4f})"
            lines.append(f"• `{r_date}`: `{cur_val:.4f}` AZN{diff_str}")
            prev_val = cur_val

        first_val = Decimal(rows[0][1])
        last_val = Decimal(rows[-1][1])
        total_diff = last_val - first_val
        pct = ((total_diff / first_val) * Decimal("100")).quantize(Decimal("0.01")) if first_val else Decimal("0.00")
        sign = "+" if total_diff > 0 else ""
        lines.append(f"\nÜmumi fərq: *{sign}{total_diff:.4f} AZN* ({sign}{pct}%)")
        await update.message.reply_text("\n".join(lines), parse_mode="Markdown")
    except Exception as e:
        logger.exception("/history xətası: %s", e)
        await update.message.reply_text("Tarixçə oxunarkən xəta baş verdi. Nümunə: `/history USD`", parse_mode="Markdown")


async def morning_digest_job(context: ContextTypes.DEFAULT_TYPE):
    try:
        rows = fetch_latest_rates()
        if not rows:
            return
        rate_date = rows[0][0]
        lines = [f"🌅 *Səhər Məzənnə Bülleteni ({rate_date})*"]
        for _, code, name, unit_rate in rows:
            lines.append(f"• *{code}* ({name}): `{Decimal(unit_rate):.4f}` AZN")
        text = "\n".join(lines)

        for chat_id in get_allowed_ids():
            try:
                await context.bot.send_message(chat_id=chat_id, text=text, parse_mode="Markdown")
            except Exception as send_err:
                logger.warning("Mesaj göndərilmədi (%s): %s", chat_id, send_err)
    except Exception as e:
        logger.exception("Səhər bülleteni xətası: %s", e)


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    logger.exception("Gözlənilməz bot xətası: %s", context.error)


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN təyin edilməyib.")

    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("rates", rates_cmd))
    app.add_handler(CommandHandler("convert", convert_cmd))
    app.add_handler(CommandHandler("history", history_cmd))
    app.add_error_handler(error_handler)

    fetch_time_raw = os.getenv("FETCH_TIME", "09:00").strip()
    try:
        hour_str, min_str = fetch_time_raw.split(":", 1)
        run_t = time(hour=int(hour_str), minute=int(min_str))
        if app.job_queue:
            app.job_queue.run_daily(morning_digest_job, time=run_t)
    except Exception as e:
        logger.warning("FETCH_TIME parse olunmadı (%s): %s", fetch_time_raw, e)

    logger.info("Bot işə düşdü...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
