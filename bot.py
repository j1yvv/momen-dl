import os, asyncio, tempfile, logging
from pathlib import Path
import yt_dlp
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ChatMemberStatus
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("downloader-pro")
BOT_TOKEN = os.environ["BOT_TOKEN"]
CHANNEL = os.getenv("REQUIRED_CHANNEL", "@j9yvv")
CHANNEL_URL = os.getenv("CHANNEL_URL", "https://t.me/j9yvv")
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "49"))
AUDIO_MODE = set()

def sub_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📢 اشترك بالقناة", url=CHANNEL_URL)],
        [InlineKeyboardButton("✅ تحققت من الاشتراك", callback_data="check_sub")]
    ])

async def is_subscribed(update, context):
    try:
        member = await context.bot.get_chat_member(CHANNEL, update.effective_user.id)
        return member.status in (ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except Exception as e:
        log.warning("Membership check failed: %s", e)
        return False

async def gate(update, context):
    if await is_subscribed(update, context):
        return True
    await update.effective_message.reply_text(
        "🔒 لاستخدام البوت، اشترك بقناتنا أولاً ثم اضغط تحقق.",
        reply_markup=sub_keyboard()
    )
    return False

def download_media(url, audio_only=False):
    folder = tempfile.mkdtemp(prefix="downloader_pro_")
    opts = {"outtmpl": f"{folder}/%(title).70s.%(ext)s", "noplaylist": True,
            "quiet": True, "no_warnings": True, "restrictfilenames": True,
            "max_filesize": MAX_UPLOAD_MB * 1024 * 1024}
    if audio_only:
        opts.update({"format": "bestaudio/best", "postprocessors": [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}]})
    else:
        opts.update({"format": "best[ext=mp4]/best", "merge_output_format": "mp4"})
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([url])
    found = [p for p in Path(folder).iterdir() if p.is_file()]
    if not found:
        raise RuntimeError("No downloaded file")
    return str(max(found, key=lambda p: p.stat().st_size))

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await gate(update, context): return
    await update.message.reply_text("أهلاً بك في Downloader Pro 🚀\\nأرسل رابط فيديو عام.\\n/audio لاستخراج الصوت MP3.")

async def check_sub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if await is_subscribed(update, context):
        await q.message.reply_text("✅ تم التحقق! أرسل رابط الفيديو.")
    else:
        await q.message.reply_text("لم يظهر اشتراكك بعد. اشترك ثم اضغط تحقق.", reply_markup=sub_keyboard())

async def audio_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await gate(update, context): return
    AUDIO_MODE.add(update.effective_user.id)
    await update.message.reply_text("أرسل رابط الفيديو لاستخراج MP3 🎵")

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await gate(update, context): return
    await update.message.reply_text("/start بدء البوت\\n/audio استخراج MP3\\n/help المساعدة\\n⚖️ حمّل المحتوى المسموح لك فقط.")

async def handle_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await gate(update, context): return
    url = (update.message.text or "").strip()
    if not url.startswith(("https://", "http://")):
        await update.message.reply_text("أرسل رابطاً صحيحاً يبدأ بـ https:// أو http://")
        return
    audio_only = update.effective_user.id in AUDIO_MODE
    AUDIO_MODE.discard(update.effective_user.id)
    msg = await update.message.reply_text("⏳ جاري التحميل...")
    path = None
    try:
        path = await asyncio.to_thread(download_media, url, audio_only)
        if os.path.getsize(path) > MAX_UPLOAD_MB * 1024 * 1024:
            raise RuntimeError("File too large")
        with open(path, "rb") as f:
            if audio_only: await update.message.reply_audio(audio=f, filename="audio.mp3")
            else: await update.message.reply_video(video=f, supports_streaming=True)
        await msg.edit_text("✅ تم التحميل")
    except Exception as e:
        log.exception("Download failed: %s", e)
        await msg.edit_text("تعذر التحميل. تأكد أن الرابط عام ومدعوم وجرب رابطاً آخر.")
    finally:
        if path:
            folder = Path(path).parent
            try:
                Path(path).unlink(missing_ok=True)
                folder.rmdir()
            except OSError: pass

def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("audio", audio_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CallbackQueryHandler(check_sub, pattern="^check_sub$"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_link))
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
