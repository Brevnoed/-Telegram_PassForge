import os
BOT_TOKEN = " "
ADMIN_IDS = list(map(int, os.getenv("ADMIN_IDS", " ").split(",")))
