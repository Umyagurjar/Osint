import logging, os, asyncio, requests, yt_dlp
from aiohttp import web
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, MessageHandler, filters

# --- CONFIG ---
TOKEN = "8860791223:AAE-w6-UOHwbOyEuK9XNF6tOPBSqca8MydU"
CHANNEL_ID = "@GMoviesXB" # Force Join ke liye
LOG_CHANNEL = -1004420089406 # Logs yahan jayenge
HEADER_IMG = "https://graph.org/file/5ab741a9acc297d3df19e-48744a8755ad7e02b0.jpg"
PORT = int(os.environ.get("PORT", 8080))

# --- FORCE JOIN HELPER ---
async def is_subscribed(user_id, context):
    try:
        member = await context.bot.get_chat_member(chat_id=CHANNEL_ID, user_id=user_id)
        return member.status in ['member', 'administrator', 'creator']
    except: return False

# --- HANDLERS ---
async def start(update, context):
    # 1. Force Join Check
    if not await is_subscribed(update.effective_user.id, context):
        return await update.message.reply_text(f"⚠️ **Force Join:** Please join {CHANNEL_ID} first to use this bot!")
    
    # 2. Logs (Single Time)
    if 'logged' not in context.user_data:
        log_msg = f"👤 **New User:**\nName: {update.effective_user.full_name}\nID: {update.effective_user.id}"
        await context.bot.send_message(chat_id=LOG_CHANNEL, text=log_msg)
        context.user_data['logged'] = True

    # Header Image & Menu
    kb = [
        [InlineKeyboardButton("📮 Pincode", callback_data='pin'), InlineKeyboardButton("🏦 IFSC", callback_data='ifsc')],
        [InlineKeyboardButton("🎵 YT DL", callback_data='yt'), InlineKeyboardButton("📞 Mobile Info", callback_data='mob')]
    ]
    await update.message.reply_photo(photo=HEADER_IMG, caption="✨ Choose a tool:", reply_markup=InlineKeyboardMarkup(kb))

# --- WEB SERVER & RUNNER ---
async def start_web_server():
    app = web.Application()
    app.router.add_get('/', lambda r: web.Response(text="Bot is running!"))
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, '0.0.0.0', PORT)
    await site.start()

if __name__ == '__main__':
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.create_task(start_web_server())
    
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.run_polling()
        
