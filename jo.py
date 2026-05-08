import asyncio
import aiohttp
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

# ============================================================
# ✅ এখানে আপনার credentials বসান
TELEGRAM_BOT_TOKEN = "8679449121:AAG0yvXAMake_xwpum5YlAnK6l7fQhucUXE"   # ← এখানে বসান
NEXA_API_KEY = "nxa_51fb9b982add74c987521441c8a44853388c1e77"               # ← এখানে বসান
NEXA_BASE_URL = "http://185.190.142.81"
# ============================================================

# Header সঠিকভাবে X-API-Key দিয়ে
HEADERS = {
    "X-API-Key": NEXA_API_KEY,
    "Content-Type": "application/json"
}

# Available ranges
RANGES = [
    {"label": "🇨🇲 Cameroon +237548", "range": "237621473XXX"},
]

# ইউজারের নম্বর ট্র্যাক
user_numbers = {}


async def get_virtual_number(range_pattern):
    """POST /api/v1/numbers/get দিয়ে number নেওয়া"""
    async with aiohttp.ClientSession() as session:
        async with session.post(
            f"{NEXA_BASE_URL}/api/v1/numbers/get",
            headers=HEADERS,
            json={"range": range_pattern, "format": "national"}
        ) as resp:
            data = await resp.json()
            print(f"[numbers/get] Response: {data}")
            return data


async def get_sms(number_id):
    """GET /api/v1/numbers/{number_id}/sms দিয়ে OTP চেক"""
    async with aiohttp.ClientSession() as session:
        async with session.get(
            f"{NEXA_BASE_URL}/api/v1/numbers/{number_id}/sms",
            headers=HEADERS
        ) as resp:
            data = await resp.json()
            return data


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [[InlineKeyboardButton("📱 Get Number", callback_data="select_range")]]
    await update.message.reply_text(
        "👋 *স্বাগতম!*\n\n"
        "নিচের বাটনে ক্লিক করুন এবং একটি ভার্চুয়াল নম্বর পান।\n"
        "সেই নম্বরে OTP আসলে আমি আপনাকে জানাবো! ✅",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )


async def select_range_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Range সিলেক্ট মেনু"""
    query = update.callback_query
    await query.answer()

    keyboard = []
    for r in RANGES:
        keyboard.append([InlineKeyboardButton(
            f"{r['label']} — {r['range']}",
            callback_data=f"range_{r['range']}"
        )])
    keyboard.append([InlineKeyboardButton("❌ বাতিল", callback_data="cancel")])

    await query.edit_message_text(
        "📋 *একটি Range সিলেক্ট করুন:*\n\n"
        "নিচের range থেকে আপনার নম্বর জেনারেট হবে।",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )


async def get_number_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Range সিলেক্ট হলে number নেওয়া"""
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    range_pattern = query.data.replace("range_", "")
    range_label = next((r["label"] for r in RANGES if r["range"] == range_pattern), range_pattern)

    await query.edit_message_text(
        f"⏳ *{range_label}* থেকে নম্বর নেওয়া হচ্ছে...\nঅনুগ্রহ করে অপেক্ষা করুন।",
        parse_mode="Markdown"
    )

    try:
        result = await get_virtual_number(range_pattern)

        # সঠিক field নেওয়া
        number = result.get("number")
        number_id = result.get("number_id")
        success = result.get("success", False)

        if not success or not number:
            await query.edit_message_text(
                f"❌ *নম্বর পাওয়া যায়নি!*\n\n"
                f"📄 Response:\n`{result}`\n\n"
                f"আবার চেষ্টা করুন।",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔄 আবার চেষ্টা করুন", callback_data="select_range")]
                ]),
                parse_mode="Markdown"
            )
            return

        user_numbers[user_id] = {
            "number": number,
            "number_id": number_id,
        }

        keyboard = [
            [InlineKeyboardButton("🔄 নতুন নম্বর নিন", callback_data="select_range")],
            [InlineKeyboardButton("❌ বাতিল করুন", callback_data="cancel")]
        ]

        await query.edit_message_text(
            f"✅ *আপনার ভার্চুয়াল নম্বর:*\n\n"
            f"📞 `{number}`\n\n"
            f"এই নম্বরে OTP পাঠান।\n"
            f"আসলেই আমি আপনাকে জানাবো! ⏳\n\n"
            f"_২০ মিনিট পর্যন্ত অপেক্ষা করা হবে_",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )

        # OTP polling শুরু
        context.application.create_task(
            poll_for_otp(user_id, number_id, context, query.message.chat_id)
        )

    except Exception as e:
        await query.edit_message_text(
            f"❌ সমস্যা হয়েছে:\n`{str(e)}`",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔄 আবার চেষ্টা করুন", callback_data="select_range")]
            ]),
            parse_mode="Markdown"
        )


async def poll_for_otp(user_id, number_id, context, chat_id):
    """প্রতি ২ সেকেন্ডে OTP চেক করা — ২০ মিনিট"""
    max_attempts = 600  # 600 × 2s = 20 মিনিট
    seen_otps = set()

    for _ in range(max_attempts):
        await asyncio.sleep(2)

        if user_id not in user_numbers:
            break
        if user_numbers[user_id].get("number_id") != number_id:
            break

        try:
            result = await get_sms(number_id)
            otp = result.get("otp")
            message = result.get("message", "")
            status = result.get("status", "")

            if otp and otp not in seen_otps:
                seen_otps.add(otp)
                service = result.get("service", "অজানা")

                await context.bot.send_message(
                    chat_id=chat_id,
                    text=f"📩 *OTP এসেছে!*\n\n"
                         f"🔑 OTP: `{otp}`\n"
                         f"💬 মেসেজ: `{message}`\n"
                         f"📱 সার্ভিস: `{service}`",
                    parse_mode="Markdown"
                )

        except Exception as e:
            print(f"Polling error: {e}")

    # সময় শেষ
    if user_id in user_numbers and user_numbers[user_id].get("number_id") == number_id:
        await context.bot.send_message(
            chat_id=chat_id,
            text="⏰ সময় শেষ! নতুন নম্বর নিতে নিচের বাটনে ক্লিক করুন।",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📱 নতুন নম্বর নিন", callback_data="select_range")]
            ])
        )
        user_numbers.pop(user_id, None)


async def cancel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    user_numbers.pop(user_id, None)

    await query.edit_message_text(
        "❌ বাতিল করা হয়েছে।\n\nনতুন নম্বর নিতে আবার ক্লিক করুন।",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("📱 Get Number", callback_data="select_range")]
        ])
    )


def main():
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(select_range_callback, pattern="^select_range$"))
    app.add_handler(CallbackQueryHandler(get_number_callback, pattern="^range_"))
    app.add_handler(CallbackQueryHandler(cancel_callback, pattern="^cancel$"))
    print("✅ বট চালু হয়েছে...")
    app.run_polling()


if __name__ == "__main__":
    main()
