# Telegram Facebook & TikTok Downloader

Envoie un lien public Facebook ou TikTok : le bot tente de renvoyer trois formats :
- Vidéo MP4
- Image miniature (si fournie par la plateforme)
- Audio MP3 (conversion FFmpeg)

## Installation
Python 3.10+ et FFmpeg requis (FFmpeg est inclus dans le Dockerfile).

```bash
pip install -r requirements.txt
```

Définis le secret `TELEGRAM_BOT_TOKEN` avec le token de @BotFather, puis lance :
```bash
python bot.py
```

Ne publie jamais ton token dans GitHub. Pour déployer, utilise Docker et ajoute `TELEGRAM_BOT_TOKEN` dans les variables secrètes de ton hébergeur.

## Limites
Les vidéos privées, supprimées, géobloquées ou protégées peuvent échouer. La miniature dépend de sa disponibilité. Les limites d'envoi Telegram et la limite configurable `MAX_UPLOAD_MB` peuvent empêcher l'envoi de fichiers volumineux. N'utilise le bot qu'avec des contenus que tu as le droit de télécharger et partager.
