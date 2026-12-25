import os
import html
import asyncio
import logging
import requests
import yt_dlp
from aiohttp import web
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
)

logging.basicConfig(level=logging.INFO)

# --- CONFIG ---
TOKEN = "8860791223:AAE-w6-UOHwbOyEuK9XNF6tOPBSqca8MydU"
CHANNEL_ID = "@GMoviesXB"
LOG_CHANNEL = -1004420089406
ADMIN_USERNAME = "@YourAdminUsername"  # Apna Telegram username yahan daalein
HEADER_IMG = "https://graph.org/file/5ab741a9acc297d3df19e-48744a8755ad7e02b0.jpg"
PORT = int(os.environ.get("PORT", 8080))

# YouTube Downloader Config
YT_COOKIES_FILE = os.environ.get("YT_COOKIES_FILE", "cookies.txt")
MAX_TG_VIDEO_BYTES = 48 * 1024 * 1024

# Mobile Lookup API Config
MOBILE_API_URL = "https://developercybersameer-apis1.onrender.com/osint/num?key=GURJAR&num={number}"
MOBILE_API_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json, text/plain, */*",
}

# --- WEB SERVER (Render Health Check) ---
async def start_web_server():
    app = web.Application()
    app.router.add_get("/", lambda r: web.Response(text="Bot is Active"))
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()

# --- HELPERS ---
async def is_subscribed(user_id, context):
    try:
        member = await context.bot.get_chat_member(chat_id=CHANNEL_ID, user_id=user_id)
        return member.status in ["member", "administrator", "creator"]
    except Exception:
        return False

def get_menu():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("📮 Pincode", callback_data="pin"),
            InlineKeyboardButton("🏦 IFSC", callback_data="ifsc"),
        ],
        [
            InlineKeyboardButton("🎵 YT DL", callback_data="yt"),
            InlineKeyboardButton("📞 Mobile Info", callback_data="mob"),
        ],
        [InlineKeyboardButton("ℹ️ About Admin", callback_data="about")],
    ])

def back_keyboard():
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data="start")]])

async def send_main_menu(target, context, edit_query=None):
    markup = get_menu()
    caption = "✨ <b>Main Menu:</b>"
    if edit_query is not None:
        msg = edit_query.message
        if msg and msg.photo:
            await edit_query.edit_message_caption(caption=caption, parse_mode="HTML", reply_markup=markup)
            return
        try:
            await msg.delete()
        except Exception:
            pass
        await context.bot.send_photo(
            chat_id=edit_query.from_user.id,
            photo=HEADER_IMG,
            caption=caption,
            parse_mode="HTML",
            reply_markup=markup,
        )
        return

    await target.reply_photo(
        HEADER_IMG,
        caption=caption,
        parse_mode="HTML",
        reply_markup=markup,
    )

def fetch_json(url, headers=None, timeout=12):
    resp = requests.get(url, headers=headers or {}, timeout=timeout)
    text = resp.text.strip()
    try:
        return resp.json()
    except ValueError:
        if not resp.ok:
            raise RuntimeError(f"HTTP {resp.status_code}: {text[:150]}")
        return {"raw_text": text}

def _flatten_lines(obj, prefix=""):
    lines = []
    if isinstance(obj, dict):
        skip_keys = {"status", "message", "key", "key_revoked", "key_status", "last_response_code"}
        for k, v in obj.items():
            if k in skip_keys or v is None or v == "":
                continue
            label = f"{prefix} {str(k).replace('_', ' ').title()}".strip()
            lines.extend(_flatten_lines(v, label))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj[:10], start=1):
            lines.extend(_flatten_lines(item, f"{prefix} #{idx}".strip()))
    else:
        lines.append(f"• <b>{html.escape(prefix)}:</b> <code>{html.escape(str(obj))}</code>")
    return lines

def format_mobile_response(data, number):
    safe_num = html.escape(str(number))
    if isinstance(data, dict) and "raw_text" in data:
        safe_raw = html.escape(str(data["raw_text"])[:1500])
        return f"📞 <b>Mobile Info:</b> <code>{safe_num}</code>\n\n<pre>{safe_raw}</pre>"

    payload = data.get("data", data) if isinstance(data, dict) else data
    lines = _flatten_lines(payload)
    if not lines:
        return f"❌ No details found for <code>{safe_num}</code>."
    return f"📞 <b>Mobile Info:</b> <code>{safe_num}</code>\n" + "\n".join(lines[:40])

def _find_downloaded_video(base_prefix="vid_out"):
    for name in os.listdir("."):
        if name.startswith(base_prefix) and not name.endswith(".part") and not name.endswith(".ytdl"):
            return name
    return None

def download_yt_video(url, base_prefix="vid_out"):
    for name in list(os.listdir(".")):
        if name.startswith(base_prefix):
            try:
                os.remove(name)
            except OSError:
                pass

    ydl_opts = {
        "format": "best[ext=mp4][filesize<50M]/best[filesize<50M]/bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/best",
        "outtmpl": f"{base_prefix}.%(ext)s",
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "retries": 3,
        "socket_timeout": 20,
        "extractor_args": {"youtube": {"player_client": ["android", "web"]}},
    }
    if os.path.exists(YT_COOKIES_FILE):
        ydl_opts["cookiefile"] = YT_COOKIES_FILE

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])

    file_path = _find_downloaded_video(base_prefix)
    if not file_path or not os.path.exists(file_path):
        raise FileNotFoundError("Downloaded video file not found.")
    return file_path

# --- HANDLERS ---
async def start(update, context):
    user = update.effective_user
    if not await is_subscribed(user.id, context):
        join_btn = InlineKeyboardMarkup([
            [InlineKeyboardButton("📢 Join Channel", url=f"https://t.me/{CHANNEL_ID.lstrip('@')}")]
        ])
        return await update.message.reply_text(
            f"⚠️ Pehle {CHANNEL_ID} join karein, phir /start bhejein.",
            reply_markup=join_btn,
        )

    if not context.user_data.get("logged"):
        try:
            await context.bot.send_message(
                chat_id=LOG_CHANNEL,
                text=f"👤 <b>New User:</b> {html.escape(user.full_name)}\n🆔 <code>{user.id}</code>",
                parse_mode="HTML",
            )
            context.user_data["logged"] = True
        except Exception as e:
            logging.error(f"User log error: {e}")

    await send_main_menu(update.message, context)

async def button_handler(update, context):
    query = update.callback_query
    await query.answer()

    if query.data == "start":
        context.user_data["mode"] = None
        await send_main_menu(None, context, edit_query=query)

    elif query.data == "about":
        clean_admin = ADMIN_USERNAME.lstrip("@")
        about_text = (
            "👤 <b>About Bot</b>\n\n"
            f"Maintained by: @{clean_admin}\n"
            "Need help? Neeche diye gaye button se Admin ko DM karein."
        )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("💬 DM Admin", url=f"https://t.me/{clean_admin}")],
            [InlineKeyboardButton("🔙 Back", callback_data="start")],
        ])
        if query.message and query.message.photo:
            await query.edit_message_caption(caption=about_text, parse_mode="HTML", reply_markup=kb)
        else:
            await query.message.reply_text(about_text, parse_mode="HTML", reply_markup=kb)

    else:
        context.user_data["mode"] = query.data
        prompts = {
            "pin": "📮 6-digit Pincode bhejein:",
            "ifsc": "🏦 Bank IFSC code bhejein:",
            "yt": "🎵 YouTube video URL bhejein:",
            "mob": "📞 Mobile number bhejein:",
        }
        prompt_text = prompts.get(query.data, "Input bhejein:")
        if query.message and query.message.photo:
            await query.edit_message_caption(caption=prompt_text, parse_mode="HTML", reply_markup=back_keyboard())
        else:
            await query.message.reply_text(prompt_text, parse_mode="HTML", reply_markup=back_keyboard())

async def message_handler(update, context):
    mode = context.user_data.get("mode")
    if not mode or not update.message or not update.message.text:
        return

    user = update.effective_user
    text = update.message.text.strip()

    # 1. YT DOWNLOADER
    if mode == "yt":
        status = await update.message.reply_text("⏳ Downloading...")
        base_prefix = f"vid_{user.id}"
        file_path = None
        try:
            file_path = await asyncio.to_thread(download_yt_video, text, base_prefix)
            size = os.path.getsize(file_path)
            if size > MAX_TG_VIDEO_BYTES:
                await status.edit_text(
                    f"❌ Video {size // (1024 * 1024)} MB ka hai (Bot API limit ~50 MB). Chhota video bhejein.",
                    reply_markup=back_keyboard(),
                )
                return

            await status.edit_text("📤 Uploading...")
            with open(file_path, "rb") as vid:
                await update.message.reply_video(
                    video=vid,
                    supports_streaming=True,
                    reply_markup=back_keyboard(),
                )
            await status.delete()
        except Exception as e:
            logging.error(f"YT DL error: {e}")
            err = html.escape(str(e)[:220])
            await status.edit_text(
                f"❌ Download Failed: <code>{err}</code>",
                parse_mode="HTML",
                reply_markup=back_keyboard(),
            )
        finally:
            for name in list(os.listdir(".")):
                if name.startswith(base_prefix):
                    try:
                        os.remove(name)
                    except OSError:
                        pass
            context.user_data["mode"] = None
        return

    # 2. PINCODE
    elif mode == "pin":
        try:
            data = await asyncio.to_thread(fetch_json, f"https://api.postalpincode.in/pincode/{text}")
            if isinstance(data, list) and data and data[0].get("Status") == "Success":
                p = data[0]["PostOffice"][0]
                reply = (
                    f"📮 <b>Details:</b>\n"
                    f"🏢 Name: {html.escape(str(p['Name']))}\n"
                    f"📍 District: {html.escape(str(p['District']))}\n"
                    f"🌍 State: {html.escape(str(p['State']))}"
                )
                await update.message.reply_text(reply, parse_mode="HTML", reply_markup=back_keyboard())
            else:
                await update.message.reply_text("❌ Invalid Pincode.", reply_markup=back_keyboard())
        except Exception as e:
            logging.error(f"Pincode error: {e}")
            await update.message.reply_text("❌ API Error.", reply_markup=back_keyboard())

    # 3. IFSC
    elif mode == "ifsc":
        try:
            data = await asyncio.to_thread(fetch_json, f"https://ifsc.razorpay.com/{text}")
            if isinstance(data, dict) and "BANK" in data:
                reply = (
                    f"🏦 <b>Bank:</b> {html.escape(str(data['BANK']))}\n"
                    f"🏢 <b>Branch:</b> {html.escape(str(data['BRANCH']))}\n"
                    f"🏠 <b>Address:</b> {html.escape(str(data['ADDRESS']))}"
                )
                await update.message.reply_text(reply, parse_mode="HTML", reply_markup=back_keyboard())
            else:
                await update.message.reply_text("❌ Invalid IFSC.", reply_markup=back_keyboard())
        except Exception as e:
            logging.error(f"IFSC error: {e}")
            await update.message.reply_text("❌ API Error.", reply_markup=back_keyboard())

    # 4. MOBILE INFO (Logs to LOG_CHANNEL + API Lookup)
    elif mode == "mob":
        log_text = (
            "📞 <b>Mobile Lookup Request</b>\n\n"
            f"👤 <b>User:</b> {html.escape(user.full_name)}\n"
            f"🆔 <b>User ID:</b> <code>{user.id}</code>\n"
            f"📱 <b>Number:</b> <code>{html.escape(text)}</code>"
        )
        try:
            await context.bot.send_message(chat_id=LOG_CHANNEL, text=log_text, parse_mode="HTML")
        except Exception as e:
            logging.error(f"Mobile log error: {e}")

        msg = await update.message.reply_text("🔍 Searching...")
        cleaned_number = "".join(ch for ch in text if ch.isdigit())

        if not cleaned_number:
            await msg.edit_text("❌ Valid mobile number bhejein.", reply_markup=back_keyboard())
        else:
            try:
                api_url = MOBILE_API_URL.format(number=cleaned_number)
                api_data = await asyncio.to_thread(fetch_json, api_url, MOBILE_API_HEADERS, 30)

                if isinstance(api_data, dict) and api_data.get("status") == "error":
                    err_msg = html.escape(str(api_data.get("message", "API Error")))
                    await msg.edit_text(f"❌ {err_msg}", reply_markup=back_keyboard())
                else:
                    reply = format_mobile_response(api_data, cleaned_number)
                    await msg.edit_text(reply, parse_mode="HTML", reply_markup=back_keyboard())
            except Exception as e:
                logging.error(f"Mobile API error: {e}")
                err = html.escape(str(e)[:200])
                await msg.edit_text(f"❌ Mobile API Error: <code>{err}</code>", parse_mode="HTML", reply_markup=back_keyboard())

    context.user_data["mode"] = None

async def main():
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))

    await start_web_server()
    await app.initialize()
    await app.start()
    await app.updater.start_polling()
    await asyncio.Event().wait()

if __name__ == "__main__":
    asyncio.run(main())
    
