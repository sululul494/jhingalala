import asyncio
import os
import logging
from highrise import BaseBot, __main__
from highrise.models import User, SessionMetadata
from radio_integration import RadioClient

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class RadioBot(BaseBot):
    def __init__(self, room_id: str, token: str, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.room_id = room_id
        self.token = token
        
        # Initialize Radio Client
        # It defaults to http://localhost:8080 if RADIO_URL is not set in env
        radio_url = os.environ.get("RADIO_URL", "https://itachihits.up.railway.app")
        self.radio = RadioClient(radio_url)
        self.bot_name = ""

    async def on_start(self, session_metadata: SessionMetadata) -> None:
        logger.info(f"📻 RadioBot connected to room: {session_metadata.room_info.room_name}")
        self.bot_name = session_metadata.user_id

    async def on_chat(self, user: User, message: str) -> None:
        msg = message.lower().strip()

        # 🎵 PLAY COMMAND
        if msg.startswith("-play "):
            query = message[6:].strip()
            if not query:
                await self.highrise.chat("Please provide a song name or YouTube URL! (e.g. -play shape of you)")
                return

            try:
                await self.highrise.chat(f"🔍 Searching for '{query}'...")
                result = await self.radio.play(query, requester=user.username)
                
                title = result.get('title', 'Unknown')
                duration = result.get('duration_str', '??:??')
                position = result.get('position', 1)
                
                if position == 1:
                    await self.highrise.chat(f"▶️ Now Playing: {title} [{duration}]")
                else:
                    await self.highrise.chat(f"✅ Queued: {title} [{duration}] (Position #{position})")
            except Exception as e:
                await self.highrise.chat(f"❌ Error: {str(e)}")

        # ⏭️ SKIP COMMAND
        elif msg == "-skip":
            # Optional: Add role check here to restrict skipping
            try:
                result = await self.radio.skip()
                skipped = result.get('skipped', 'Unknown')
                next_track = result.get('next', None)
                
                msg_text = f"⏭️ Skipped: {skipped}"
                if next_track:
                    msg_text += f"\n▶️ Now Playing: {next_track}"
                else:
                    msg_text += "\n📭 Queue is now empty."
                    
                await self.highrise.chat(msg_text)
            except Exception as e:
                await self.highrise.chat(f"❌ Error skipping: {str(e)}")

        # 🎶 NOW PLAYING COMMAND
        elif msg in ["-np", "-nowplaying"]:
            try:
                track = await self.radio.now_playing()
                formatted = self.radio.format_now_playing(track)
                await self.highrise.chat(formatted)
            except Exception as e:
                await self.highrise.chat(f"❌ Cannot fetch status: {str(e)}")

        # 📋 QUEUE COMMAND
        elif msg == "-queue":
            try:
                queue_data = await self.radio.get_queue()
                formatted = self.radio.format_queue(queue_data)
                await self.highrise.chat(formatted)
            except Exception as e:
                await self.highrise.chat(f"❌ Cannot fetch queue: {str(e)}")
                
        # 🗑️ CLEAR COMMAND
        elif msg == "-clear":
            # Optional: Add role check here
            try:
                result = await self.radio.clear()
                count = result.get('cleared', 0)
                await self.highrise.chat(f"🗑️ Queue cleared! Removed {count} tracks.")
            except Exception as e:
                await self.highrise.chat(f"❌ Error clearing queue: {str(e)}")

        # 📻 RADIO INFO COMMAND
        elif msg == "-radio":
            stream_url = self.radio.stream_url
            await self.highrise.chat(
                "📻 Welcome to the Room Radio!\n"
                f"Listen outside the room here: {stream_url}\n"
                "Commands: -play, -skip, -queue, -np, -clear"
            )

if __name__ == "__main__":
    # You can set these in your environment variables on wsipybyte
    room_id = os.environ.get("ROOM_ID", "65ec9deb640051f92f054765")
    token = os.environ.get("API_TOKEN", "8d05a32e5540470a7ff231c92d469fb92b63cbe8bcc79037247814a16437c59d")
    
    bot = RadioBot(room_id, token)
    
    # Run the bot
    bot_definition = __main__.BotDefinition(bot, room_id, token)
    asyncio.run(__main__.main([bot_definition]))
