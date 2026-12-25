import os
import json
import html
import secrets
import asyncio
import logging
from datetime import datetime, timedelta, timezone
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
ADMIN_USERNAME = "@UmeshGurjar1390"  # Apna Telegram username yahan daalein
ADMIN_IDS = {6267863649}  # Apni numeric Telegram User ID yahan daalein
HEADER_IMG = "https://graph.org/file/5ab741a9acc297d3df19e-48744a8755ad7e02b0.jpg"
PORT = int(os.environ.get("PORT", 8080))
DATA_FILE = "bot_data.json"
DAILY_FREE_SEARCH_LIMIT = 1

# Mobile Lookup API Config
MOBILE_API_URL = "https://developercybersameer-apis1.onrender.com/osint/num?key=GURJAR&num={number}"
MOBILE_API_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json, text/plain, */*",
}

IST = timezone(timedelta(hours=5, minutes=30))
DATA_LOCK = asyncio.Lock()

# --- STORAGE HELPERS ---
def _default_data():
    return {
        "users": {},        # str(user_id): {"premium_until": iso_str | None, "usage": {"YYYY-MM-DD": count}}
        "codes": {},        # code: {"days": int, "created_by": int, "used_by": int | None, "used_at": str | None}
    }

def load_data():
    if not os.path.exists(DATA_FILE):
        return _default_data()
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        data.setdefault("users", {})
        data.setdefault("codes", {})
        return data
    except Exception as e:
        logging.error(f"Data load error: {e}")
        return _default_data()

def save_data(data):
    tmp_file = f"{DATA_FILE}.tmp"
    with open(tmp_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp_file, DATA_FILE)

def today_ist():
    return datetime.now(IST).strftime("%Y-%m-%d")

def parse_iso(dt_str):
    if not dt_str:
        return None
    try:
        dt = datetime.fromisoformat(dt_str)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None

def is_premium_user(data, user_id):
    user_rec = data["users"].get(str(user_id), {})
    exp = parse_iso(user_rec.get("premium_until"))
    return bool(exp and exp > datetime.now(timezone.utc)), exp

def generate_code_str():
    return f"PREM-{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}"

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
        [
            InlineKeyboardButton("💎 My Plan", callback_data="myplan"),
            InlineKeyboardButton("ℹ️ About Admin", callback_data="about"),
        ],
    ])

def back_keyboard():
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data="start")]])

def premium_keyboard():
    clean_admin = ADMIN_USERNAME.lstrip("@")
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💬 Buy Premium (DM Admin)", url=f"https://t.me/{clean_admin}")],
        [InlineKeyboardButton("🔙 Back", callback_data="start")],
    ])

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

def download_yt_video(url, filename="vid.mp4"):
    if os.path.exists(filename):
        os.remove(filename)
    ydl_opts = {"format": "best", "outtmpl": filename}
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])
    return filename

# --- COMMAND HANDLERS ---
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

    async with DATA_LOCK:
        data = load_data()
        uid = str(user.id)
        data["users"].setdefault(uid, {"premium_until": None, "usage": {}})
        save_data(data)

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

async def gen_code_cmd(update, context):
    user = update.effective_user
    if user.id not in ADMIN_IDS:
        return await update.message.reply_text("❌ Yeh command sirf Admin ke liye hai.")

    if not context.args:
        return await update.message.reply_text("Usage: <code>/gen &lt;days&gt; [count]</code>\nExample: <code>/gen 30 2</code>", parse_mode="HTML")

    try:
        days = int(context.args[0])
        count = int(context.args[1]) if len(context.args) > 1 else 1
        if days <= 0 or count <= 0 or count > 25:
            raise ValueError()
    except ValueError:
        return await update.message.reply_text("❌ Valid days (>0) aur count (1-25) dein.")

    created = []
    async with DATA_LOCK:
        data = load_data()
        for _ in range(count):
            code = generate_code_str()
            while code in data["codes"]:
                code = generate_code_str()
            data["codes"][code] = {
                "days": days,
                "created_by": user.id,
                "used_by": None,
                "used_at": None,
            }
            created.append(code)
        save_data(data)

    lines = [f"🎟️ <b>Generated {len(created)} Code(s) ({days} days):</b>"]
    lines.extend(f"• <code>{c}</code>" for c in created)
    lines.append("\nUser ko redeem karne ke liye bolein: <code>/redeem CODE</code>")
    await update.message.reply_text("\n".join(lines), parse_mode="HTML")

async def codes_cmd(update, context):
    user = update.effective_user
    if user.id not in ADMIN_IDS:
        return await update.message.reply_text("❌ Yeh command sirf Admin ke liye hai.")

    data = load_data()
    unused = [(c, info["days"]) for c, info in data["codes"].items() if info.get("used_by") is None]
    if not unused:
        return await update.message.reply_text("ℹ️ Koi unused redeem code nahi bacha.")

    lines = [f"📦 <b>Unused Codes ({len(unused)}):</b>"]
    for c, days in unused[:30]:
        lines.append(f"• <code>{c}</code> — {days}d")
    await update.message.reply_text("\n".join(lines), parse_mode="HTML")

async def redeem_cmd(update, context):
    user = update.effective_user
    if not context.args:
        return await update.message.reply_text("Usage: <code>/redeem PREM-XXXX-XXXX</code>", parse_mode="HTML")

    code = context.args[0].strip().upper()
    now = datetime.now(timezone.utc)

    async with DATA_LOCK:
        data = load_data()
        rec = data["codes"].get(code)
        if not rec:
            return await update.message.reply_text("❌ Invalid redeem code.")
        if rec.get("used_by") is not None:
            return await update.message.reply_text("⚠️ Yeh code already redeem ho chuka hai.")

        uid = str(user.id)
        data["users"].setdefault(uid, {"premium_until": None, "usage": {}})
        is_prem, current_exp = is_premium_user(data, user.id)
        base_time = current_exp if (is_prem and current_exp) else now
        new_exp = base_time + timedelta(days=rec["days"])

        data["users"][uid]["premium_until"] = new_exp.isoformat()
        rec["used_by"] = user.id
        rec["used_at"] = now.isoformat()
        save_data(data)

    exp_ist = new_exp.astimezone(IST).strftime("%d-%m-%Y %I:%M %p IST")
    await update.message.reply_text(
        f"✅ <b>Premium Activated!</b>\n\n"
        f"🎟️ Code: <code>{code}</code>\n"
        f"⏳ Added: <b>{rec['days']} days</b>\n"
        f"⌛ Valid till: <code>{exp_ist}</code>",
        parse_mode="HTML",
    )

    try:
        await context.bot.send_message(
            chat_id=LOG_CHANNEL,
            text=(
                "💎 <b>Code Redeemed</b>\n"
                f"👤 User: {html.escape(user.full_name)} (<code>{user.id}</code>)\n"
                f"🎟️ Code: <code>{code}</code> (+{rec['days']}d)"
            ),
            parse_mode="HTML",
        )
    except Exception:
        pass

async def myplan_cmd(update, context):
    user = update.effective_user
    data = load_data()
    is_prem, exp = is_premium_user(data, user.id)
    used_today = data["users"].get(str(user.id), {}).get("usage", {}).get(today_ist(), 0)

    if is_prem and exp:
        exp_ist = exp.astimezone(IST).strftime("%d-%m-%Y %I:%M %p IST")
        text = (
            "💎 <b>Plan Status: PREMIUM</b>\n\n"
            f"⌛ Valid till: <code>{exp_ist}</code>\n"
            f"🔍 Today's Searches: <b>{used_today}</b> (Unlimited)"
        )
        kb = back_keyboard()
    else:
        text = (
            "🆓 <b>Plan Status: FREE</b>\n\n"
            f"🔍 Today's Searches: <b>{used_today}/{DAILY_FREE_SEARCH_LIMIT}</b>\n"
            "Redeem code ke liye: <code>/redeem CODE</code>"
        )
        kb = premium_keyboard()

    if update.callback_query:
        await update.callback_query.message.reply_text(text, parse_mode="HTML", reply_markup=kb)
    else:
        await update.message.reply_text(text, parse_mode="HTML", reply_markup=kb)

# --- CALLBACK & MESSAGE HANDLERS ---
async def button_handler(update, context):
    query = update.callback_query
    await query.answer()

    if query.data == "start":
        context.user_data["mode"] = None
        await send_main_menu(None, context, edit_query=query)

    elif query.data == "myplan":
        await myplan_cmd(update, context)

    elif query.data == "about":
        clean_admin = ADMIN_USERNAME.lstrip("@")
        about_text = (
            "👤 <b>About Bot</b>\n\n"
            f"Maintained by: @{clean_admin}\n"
            f"Free limit: <b>{DAILY_FREE_SEARCH_LIMIT} mobile search/day</b>.\n"
            "Premium ke liye Admin se contact karein, phir <code>/redeem CODE</code> use karein."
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
        file_path = "vid.mp4"
        try:
            await asyncio.to_thread(download_yt_video, text, file_path)
            with open(file_path, "rb") as vid:
                await update.message.reply_video(video=vid, reply_markup=back_keyboard())
            await status.delete()
        except Exception as e:
            logging.error(f"YT DL error: {e}")
            await status.edit_text("❌ Download Failed.", reply_markup=back_keyboard())
        finally:
            if os.path.exists(file_path):
                os.remove(file_path)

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

    # 4. MOBILE INFO (Daily 1 Free Search + Premium + Redeem + Logs)
    elif mode == "mob":
        day_key = today_ist()
        async with DATA_LOCK:
            data = load_data()
            uid = str(user.id)
            user_rec = data["users"].setdefault(uid, {"premium_until": None, "usage": {}})
            usage = user_rec.setdefault("usage", {})
            is_prem, _ = is_premium_user(data, user.id)
            used_today = usage.get(day_key, 0)

            if not is_prem and used_today >= DAILY_FREE_SEARCH_LIMIT:
                context.user_data["mode"] = None
                return await update.message.reply_text(
                    "⚠️ <b>Aaj ki 1 free mobile search limit khatam ho gayi hai!</b>\n\n"
                    "Unlimited searches ke liye Admin se Premium lein, phir <code>/redeem CODE</code> se activate karein.",
                    parse_mode="HTML",
                    reply_markup=premium_keyboard(),
                )

            if not is_prem:
                usage[day_key] = used_today + 1
                save_data(data)

        log_text = (
            "📞 <b>Mobile Lookup Request</b>\n\n"
            f"👤 <b>User:</b> {html.escape(user.full_name)}\n"
            f"🆔 <b>User ID:</b> <code>{user.id}</code>\n"
            f"💎 <b>Plan:</b> {'Premium' if is_prem else 'Free (1/day)'}\n"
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
            except Exception
