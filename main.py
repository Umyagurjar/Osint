import os, asyncio, requests, yt_dlp
from aiohttp import web
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, MessageHandler, filters

# --- CONFIG ---
TOKEN = "8860791223:AAE-w6-UOHwbOyEuK9XNF6tOPBSqca8MydU"
CHANNEL_ID = "@GMoviesXB"
LOG_CHANNEL = -1004420089406
HEADER_IMG = "https://graph.org/file/5ab741a9acc297d3df19e-48744a8755ad7e02b0.jpg"
PORT = int(os.environ.get("PORT", 8080))

# --- WEB SERVER (Health Check) ---
async def web_app():
    app = web.Application()
    app.router.add_get('/', lambda r: web.Response(text="Bot is Active"))
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, '0.0.0.0', PORT).start()

# --- HANDLERS ---
async def start(update, context):
    if not update.effective_user.id: return
    # Force Join Check
    try:
        member = await context.bot.get_chat_member(chat_id=CHANNEL_ID, user_id=update.effective_user.id)
        if member.status not in ['member', 'administrator', 'creator']:
            await update.message.reply_text(f"⚠️ Join {CHANNEL_ID} first!")
            return
    except: pass
    
    # Log User
    if 'logged' not in context.user_data:
        await context.bot.send_message(chat_id=LOG_CHANNEL, text=f"👤 {update.effective_user.full_name}")
        context.user_data['logged'] = True

    kb = [[InlineKeyboardButton("📮 Pincode", callback_data='pin'), InlineKeyboardButton("🏦 IFSC", callback_data='ifsc')],
          [InlineKeyboardButton("🎵 YT DL", callback_data='yt'), InlineKeyboardButton("📞 Mobile Info", callback_data='mob')]]
    await update.message.reply_photo(HEADER_IMG, caption="✨ Choose a tool:", reply_markup=InlineKeyboardMarkup(kb))

async def button_handler(update, context):
    query = update.callback_query
    await query.answer()
    if query.data == 'start':
        await query.edit_message_caption(caption="✨ Choose a tool:", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("📮 Pincode", callback_data='pin'), InlineKeyboardButton("🏦 IFSC", callback_data='ifsc')], [InlineKeyboardButton("🎵 YT DL", callback_data='yt'), InlineKeyboardButton("📞 Mobile Info", callback_data='mob')]]))
    else:
        context.user_data['mode'] = query.data
        await query.edit_message_caption(caption=f"📝 {query.data.upper()} selected. Send info:", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data='start')]]))

async def message_handler(update, context):
    mode = context.user_data.get('mode')
    if not mode: return
    
    if mode == 'yt':
        status = await update.message.reply_text("⏳ Downloading...")
        try:
            ydl_opts = {'format': 'best', 'outtmpl': 'vid.mp4'}
            with yt_dlp.YoutubeDL(ydl_opts) as ydl: ydl.download([update.message.text])
            await update.message.reply_video(open('vid.mp4', 'rb'), reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data='start')]]))
            os.remove('vid.mp4'); await status.delete()
        except: await status.edit_text("❌ Failed", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data='start')]]))
    context.user_data['mode'] = None

if __name__ == '__main__':
    # Bot Build
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))
    
    # Run server and bot together
    loop = asyncio.get_event_loop()
    loop.create_task(web_app())
    app.run_polling()
                                            
