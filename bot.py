import asyncio
import logging
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp
from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "49"))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("video-downloader")
URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
ALLOWED_HOSTS = ("facebook.com", "fb.watch", "fb.com", "tiktok.com", "vm.tiktok.com", "vt.tiktok.com")

def supported_url(url):
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in ALLOWED_HOSTS)

def download_all(url, folder):
    folder = Path(folder)
    common = {
        "outtmpl": str(folder / "%(title).70s-%(id)s.%(ext)s"),
        "noplaylist": True, "quiet": True, "no_warnings": True,
        "restrictfilenames": True, "socket_timeout": 30, "retries": 2,
        "writethumbnail": True, "max_filesize": MAX_UPLOAD_BYTES,
    }
    with yt_dlp.YoutubeDL({**common, "format": "best[ext=mp4]/best", "merge_output_format": "mp4"}) as ydl:
        info = ydl.extract_info(url, download=True)
        video = Path(ydl.prepare_filename(info))
        if not video.exists():
            candidates = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in (".mp4", ".mkv", ".webm")]
            if not candidates:
                raise RuntimeError("Vidéo introuvable après téléchargement.")
            video = candidates[0]

    # Download audio as MP3. FFmpeg is required in the runtime.
    audio_opts = {
        **common,
        "format": "bestaudio/best",
        "outtmpl": str(folder / "%(title).70s-%(id)s-audio.%(ext)s"),
        "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}],
    }
    with yt_dlp.YoutubeDL(audio_opts) as ydl:
        audio_info = ydl.extract_info(url, download=True)
        audio_base = Path(ydl.prepare_filename(audio_info))
        audio = audio_base.with_suffix(".mp3")
        if not audio.exists():
            mp3s = list(folder.glob("*audio*.mp3"))
            if not mp3s:
                raise RuntimeError("Conversion audio MP3 impossible. Vérifie FFmpeg.")
            audio = mp3s[0]

    # Find the downloaded thumbnail and convert common image formats if needed.
    images = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
    image = images[0] if images else None
    if image and image.suffix.lower() == ".webp":
        try:
            from PIL import Image
            converted = image.with_suffix(".jpg")
            Image.open(image).convert("RGB").save(converted, "JPEG")
            image = converted
        except Exception:
            pass

    title = (info.get("title") or "Vidéo téléchargée").strip()
    desc = (info.get("description") or "").strip()
    caption = title + (("\n\n" + desc[:650]) if desc and desc.lower() != title.lower() else "")
    return video, image, audio, caption[:950]

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Bienvenue sur le téléchargeur Facebook & TikTok !\n\n"
        "Envoie un lien public. Je tenterai de te renvoyer 3 fichiers :\n"
        "🎬 Vidéo MP4\n🖼️ Image miniature\n🎵 Audio MP3"
    )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Colle simplement un lien public Facebook ou TikTok.\n"
        "Le bot renvoie la vidéo MP4, sa miniature et l'audio MP3 si disponibles.\n"
        "Les contenus privés ou protégés peuvent échouer. Utilise uniquement des contenus "
        "que tu as le droit de télécharger et de partager."
    )

async def handle_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    urls = URL_RE.findall(message.text or "")
    if not urls:
        await message.reply_text("Envoie un lien Facebook ou TikTok.")
        return
    url = urls[0].rstrip(".,);]")
    if not supported_url(url):
        await message.reply_text("❌ Lien non reconnu : Facebook ou TikTok uniquement.")
        return

    status = await message.reply_text("⏳ Préparation des 3 formats : vidéo, image et audio…")
    try:
        with tempfile.TemporaryDirectory(prefix="tg-download-") as tmp:
            video, image, audio, caption = await asyncio.to_thread(download_all, url, tmp)

            if video.stat().st_size > MAX_UPLOAD_BYTES:
                await status.edit_text(f"❌ La vidéo dépasse la limite de {MAX_UPLOAD_MB} Mo.")
                return
            if audio.stat().st_size > MAX_UPLOAD_BYTES:
                await status.edit_text(f"❌ L'audio dépasse la limite de {MAX_UPLOAD_MB} Mo.")
                return

            await context.bot.send_chat_action(message.chat_id, ChatAction.UPLOAD_VIDEO)
            with video.open("rb") as f:
                await message.reply_video(video=f, caption=("🎬 VIDÉO MP4\n" + caption)[:1024], supports_streaming=True)

            if image and image.exists():
                with image.open("rb") as f:
                    await message.reply_photo(photo=f, caption="🖼️ Image / miniature")

            await context.bot.send_chat_action(message.chat_id, ChatAction.UPLOAD_DOCUMENT)
            with audio.open("rb") as f:
                await message.reply_audio(audio=f, title=caption.split("\n", 1)[0][:64], caption="🎵 AUDIO MP3")

            await status.edit_text("✅ Terminé ! Les formats disponibles ont été envoyés.")
    except yt_dlp.utils.DownloadError as exc:
        log.warning("Download error: %s", exc)
        await status.edit_text("❌ Téléchargement impossible. Vérifie que la vidéo est publique et accessible.")
    except Exception:
        log.exception("Processing error")
        await status.edit_text("❌ Erreur pendant la préparation des formats. Réessaie avec un autre lien.")

def main():
    if not TOKEN:
        raise RuntimeError("La variable TELEGRAM_BOT_TOKEN est manquante.")
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_link))
    log.info("Bot démarré.")
    app.run_polling()

if __name__ == "__main__":
    main()
