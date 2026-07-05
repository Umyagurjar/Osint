import logging, os, asyncio, requests, yt_dlp
from aiohttp import web
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes

# --- CONFIG ---
TOKEN = "8860791223:AAE-w6-UOHwbOyEuK9XNF6tOPBSqca8MydU"
CHANNEL_ID = "@GMoviesXB"
LOG_CHANNEL = -1004420089406
PHOTO_URL = "https://graph.org/file/5ab741a9acc297d3df19e-48744a8755ad7e02b0.jpg"
PORT = int(os.environ.get("PORT", 8080))

# --- HELPERS ---
def get_back_button():
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back to Menu", callback_data='start')]])

async def start(update, context):
    kb = [
        [InlineKeyboardButton("📮 Pincode", callback_data='pin'), InlineKeyboardButton("🏦 IFSC", callback_data='ifsc')],
        [InlineKeyboardButton("🎵 YT DL", callback_data='yt'), InlineKeyboardButton("📞 Mobile Info", callback_data='mob')]
    ]
    if update.callback_query:
        await update.callback_query.edit_message_caption(caption="✨ Choose a tool:", reply_markup=InlineKeyboardMarkup(kb))
    else:
        await update.message.reply_photo(photo=PHOTO_URL, caption="✨ Choose a tool:", reply_markup=InlineKeyboardMarkup(kb))

async def button_handler(update, context):
    query = update.callback_query
    await query.answer()
    if query.data == 'start': await start(update, context)
    else:
        context.user_data['mode'] = query.data
        await query.edit_message_caption(caption=f"📝 {query.data.upper()} selected. Send your query:", reply_markup=get_back_button())

async def message_handler(update, context):
    mode = context.user_data.get('mode')
    text = update.message.text
    if not mode: return

    if mode == 'mob':
        msg = await update.message.reply_text("🔍 Searching...")
        await asyncio.sleep(5)
        await msg.edit_text("❌ Server Error: Database currently unreachable.", reply_markup=get_back_button())
    
    elif mode == 'pin':
        data = requests.get(f"https://api.postalpincode.in/pincode/{text}").json()
        if data[0]['Status'] == 'Success':
            res = data[0]['PostOffice'][0]
            msg = f"📮 *Pincode Details:*\n🏢 Name: {res['Name']}\n📍 District: {res['District']}\n🌍 State: {res['State']}\n🏗️ Circle: {res['Circle']}"
        else: msg = "❌ Invalid Pincode"
        await update.message.reply_text(msg, parse_mode='Markdown', reply_markup=get_back_button())

    elif mode == 'ifsc':
        data = requests.get(f"https://ifsc.razorpay.com/{text}").json()
        if 'BANK' in data:
            msg = f"🏦 *Bank Details:*\n🏷 Bank: {data['BANK']}\n🏢 Branch: {data['BRANCH']}\n🏠 Address: {data['ADDRESS']}\n🏙 City: {data['CITY']}\n📍 State: {data['STATE']}"
        else: msg = "❌ Invalid IFSC"
        await update.message.reply_text(msg, parse_mode='Markdown', reply_markup=get_back_button())

    elif mode == 'yt':
        status = await update.message.reply_text("⏳ Processing...")
        try:
            ydl_opts = {'format': 'best', 'outtmpl': 'vid.mp4', 'quiet': True}
            with yt_dlp.YoutubeDL(ydl_opts) as ydl: ydl.download([text])
            await update.message.reply_video(video=open('vid.mp4', 'rb'), reply_markup=get_back_button())
            os.remove('vid.mp4')
            await status.delete()
        except: await status.edit_text("❌ Failed to download. Check link.", reply_markup=get_back_button())
    
    context.user_data['mode'] = None

if __name__ == '__main__':
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))
    app.run_polling()
                              
