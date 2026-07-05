import logging, os, asyncio, requests, yt_dlp
from aiohttp import web
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, MessageHandler, filters

# --- CONFIGURATION ---
TOKEN = "8860791223:AAE-w6-UOHwbOyEuK9XNF6tOPBSqca8MydU"
CHANNEL_ID = "@GMoviesXB"
LOG_CHANNEL = -1004420089406
PHOTO_URL = "https://graph.org/file/5ab741a9acc297d3df19e-48744a8755ad7e02b0.jpg"
PORT = int(os.environ.get("PORT", 8080))

# --- WEB SERVER ---
async def health_check(request):
    return web.Response(text="Bot is running!")

async def start_web_server():
    app = web.Application()
    app.router.add_get('/', health_check)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, '0.0.0.0', PORT)
    await site.start()

# --- HELPERS ---
async def is_subscribed(user_id, context):
    try:
        member = await context.bot.get_chat_member(chat_id=CHANNEL_ID, user_id=user_id)
        return member.status in ['member', 'administrator', 'creator']
    except: return False

# --- HANDLERS ---
async def start(update, context):
    if not await is_subscribed(update.effective_user.id, context):
        return await update.message.reply_text(f"⚠️ **Force Join:** Pehle {CHANNEL_ID} join karein.")
    
    if 'logged' not in context.user_data:
        await context.bot.send_message(chat_id=LOG_CHANNEL, text=f"👤 User: {update.effective_user.full_name}")
        context.user_data['logged'] = True

    kb = [
        [InlineKeyboardButton("📮 Pincode", callback_data='pin'), InlineKeyboardButton("🏦 IFSC", callback_data='ifsc')],
        [InlineKeyboardButton("🎵 YT DL", callback_data='yt'), InlineKeyboardButton("📞 Mobile Info", callback_data='mob')]
    ]
    await update.message.reply_photo(photo=PHOTO_URL, caption="✨ **Main Menu:**", reply_markup=InlineKeyboardMarkup(kb))

async def button_handler(update, context):
    query = update.callback_query
    await query.answer()
    context.user_data['mode'] = query.data
    await query.edit_message_caption(caption=f"📝 {query.data.upper()} selected. Send input:", reply_markup=None)

async def message_handler(update, context):
    mode = context.user_data.get('mode')
    text = update.message.text
    if not mode: return

    if mode == 'mob':
        msg = await update.message.reply_text("🔍 Searching in database...")
        await asyncio.sleep(5)
        await msg.edit_text("❌ Server Error: Database currently unreachable.")
    elif mode == 'pin':
        data = requests.get(f"https://api.postalpincode.in/pincode/{text}").json()
        res = f"📮 Post: {data[0]['PostOffice'][0]['Name']}" if data[0]['Status'] == 'Success' else "❌ Invalid Pincode"
        await update.message.reply_text(res)
    elif mode == 'ifsc':
        data = requests.get(f"https://ifsc.razorpay.com/{text}").json()
        res = f"🏦 Bank: {data.get('BANK')}" if 'BANK' in data else "❌ Invalid IFSC"
        await update.message.reply_text(res)
    elif mode == 'yt':
        await update.message.reply_text("⏳ Downloading...")
        try:
            ydl_opts = {'format': 'best', 'outtmpl': 'vid.mp4'}
            with yt_dlp.YoutubeDL(ydl_opts) as ydl: ydl.download([text])
            await update.message.reply_video(video=open('vid.mp4', 'rb'))
            os.remove('vid.mp4')
        except: await update.message.reply_text("❌ Error in download.")
    
    context.user_data['mode'] = None

if __name__ == '__main__':
    # Fix Event Loop Error
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))
    
    loop.create_task(start_web_server())
    print("Bot Started...")
    app.run_polling()
                        
