"""Create a local Telegram user session; OTP and 2FA are entered at the terminal."""
import os, getpass, asyncio
from pathlib import Path
from dotenv import load_dotenv
from telethon import TelegramClient
load_dotenv()
async def main():
    api_id=int(os.getenv('TG_API_ID') or input('Telegram API ID: '))
    api_hash=os.getenv('TG_API_HASH') or getpass.getpass('Telegram API hash: ')
    path=Path(os.getenv('TG_SESSION_PATH') or '.local/telegram'); path.parent.mkdir(parents=True,exist_ok=True)
    client=TelegramClient(str(path),api_id,api_hash)
    try:
        await client.start()
        print('Local Telegram session created. Keep the session file private; it grants account access.')
    finally: await client.disconnect()
if __name__=='__main__': asyncio.run(main())
