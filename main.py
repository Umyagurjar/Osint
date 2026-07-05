import os, asyncio, requests, yt_dlp
from aiohttp import web
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, MessageHandler, filters

# --- CONFIG ---
TOKEN = "8860791223:AAE-w6-UOHwbOyEuK9XNF6tOPBSqca8MydU"
CHANNEL_ID = "@GMoviesXB"
LOG_CHANNEL = -1004420089406
ADMIN_USERNAME = "@UmeshGurjar1390"  # Yahan apna username likhein
HEADER_IMG = "https://graph.org/file/5ab741a9acc297d3df19e-48744a8755ad7e02b0.jpg"
PORT = int(os.environ.get("PORT", 8080))

# --- WEB SERVER ---
async def start_web_server():
    app = web.Application()
    app.router.add_get('/', lambda r: web.Response(text="Bot is Active"))
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, '0.0.0.0', PORT).start()

# --- HELPERS ---
async def is_subscribed(user_id, context):
    try:
        member = await context.bot.get_chat_member(chat_id=CHANNEL_ID, user_id=user_id)
        return member.status in ['member', 'administrator', 'creator']
    except: return False

def get_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📮 Pincode", callback_data='pin'), InlineKeyboardButton("🏦 IFSC", callback_data='ifsc')],
        [InlineKeyboardButton("🎵 YT DL", callback_data='yt'), InlineKeyboardButton("📞 Mobile Info", callback_data='mob')],
        [InlineKeyboardButton("ℹ️ About Admin", callback_data='about')]
    ])

# --- HANDLERS ---
async def start(update, context):
    if not await is_subscribed(update.effective_user.id, context):
        return await update.message.reply_text(f"⚠️ Join {CHANNEL_ID} first.")
    
    if 'logged' not in context.user_data:
        await context.bot.send_message(chat_id=LOG_CHANNEL, text=f"👤 New: {update.effective_user.full_name}")
        context.user_data['logged'] = True

    await update.message.reply_photo(HEADER_IMG, caption="✨ Main Menu:", reply_markup=get_menu())

async def button_handler(update, context):
    query = update.callback_query
    await query.answer()
    
    if query.data == 'start':
        await query.edit_message_caption(caption="✨ Main Menu:", reply_markup=get_menu())
    
    elif query.data == 'about':
        about_text = (f"👤 **About Bot**\n\n"
                      f"Maintained by: {ADMIN_USERNAME}\n"
                      f"Need help? Contact Admin for support.\n\n"
                      f"[Click here to Message Admin](https://t.me/{ADMIN_USERNAME.replace('@','')})")
        await query.edit_message_caption(caption=about_text, parse_mode='Markdown', 
                                         reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data='start')]]))
    
    else:
        context.user_data['mode'] = query.data
        await query.edit_message_caption(caption=f"📝 {query.data.upper()} Selected. Send input:", 
                                         reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data='start')]]))

async def message_handler(update, context):
    mode = context.user_data.get('mode')
    text = update.message.text
    if not mode: return
    
    if mode == 'yt':
        status = await update.message.reply_text("⏳ Downloading...")
        try:
            ydl_opts = {'format': 'best', 'outtmpl': 'vid.mp4'}
            with yt_dlp.YoutubeDL(ydl_opts) as ydl: ydl.download([text])
            await update.message.reply_video(video=open('vid.mp4', 'rb'), reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data='start')]]))
            os.remove('vid.mp4'); await status.delete()
        except: await status.edit_text("❌ Download Failed.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data='start')]]))
    
    elif mode == 'pin':
        data = requests.get(f"https://api.postalpincode.in/pincode/{text}").json()
        if data[0]['Status'] == 'Success':
            p = data[0]['PostOffice'][0]
            await update.message.reply_text(f"📮 Details:\n🏢 Name: {p['Name']}\n📍 District: {p['District']}\n🌍 State: {p['State']}", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data='start')]]))
        else: await update.message.reply_text("❌ Invalid Pincode.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data='start')]]))
    
    elif mode == 'ifsc':
        data = requests.get(f"https://ifsc.razorpay.com/{text}").json()
        if 'BANK' in data:
            await update.message.reply_text(f"🏦 Bank: {data['BANK']}\n🏢 Branch: {data['BRANCH']}\n🏠 Address: {data['ADDRESS']}", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data='start')]]))
        else: await update.message.reply_text("❌ Invalid IFSC.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data='start')]]))
    
    context.user_data['mode'] = None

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

if __name__ == '__main__':
    asyncio.run(main())
        
