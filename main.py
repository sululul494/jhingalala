from highrise import BaseBot, __main__
from highrise.models import (User, Position,
                              GetMessagesRequest,GetRoomPrivilegeRequest, GetWalletRequest,AnchorPosition, 
                              GetUserOutfitRequest,GetInventoryRequest, GetBackpackRequest,GetRoomUsersRequest, 
                              GetConversationsRequest, Item, Reaction, SessionMetadata,SetOutfitRequest,MoveUserToRoomRequest)
from highrise.webapi import WebAPI
import asyncio
import random
import json  # Import JSON for file handling
from datetime import datetime, timezone, timedelta
import logging
import os
from collections import deque
import re
from typing import Any, Dict, Union
from typing import List
from pathlib import Path


# Set up logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

# Function to load emote list from JSON file
def load_emote_list():
    emote_file = 'emotes.json'
    try:
        with open(emote_file, 'r') as f:
            emote_data = json.load(f)
            # Convert list to dict: number -> data, command name (lowercase) -> data
            emote_dict = {}
            for idx, entry in enumerate(emote_data, 1):
                # Add by number
                emote_dict[str(idx)] = {
                    "id": entry.get("emote"),
                    "duration": entry.get("duration", 5.0)
                }
                # Add by command name (lowercase)
                if "command" in entry:
                    emote_dict[entry["command"].lower()] = {
                        "id": entry.get("emote"),
                        "duration": entry.get("duration", 5.0)
                    }
            return emote_dict
    except FileNotFoundError:
        logger.error(f"{emote_file} file not found, creating a new one.")
        with open(emote_file, 'w') as f:
            json.dump([], f)
        return {}
    except json.JSONDecodeError:
        logger.error(f"Error decoding {emote_file}")
        return {}

# Function to load bot emote list from JSON file
def load_bot_emote_list():
    try:
        with open('bot_emotes.json', 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        logger.error("bot_emotes.json file not found, creating a new one.")
        with open('bot_emotes.json', 'w') as f:
            json.dump({}, f)
        return {}
    except json.JSONDecodeError:
        logger.error("Error decoding bot_emotes.json")
        return {}

# Load emote lists from files
emote_list = load_emote_list()
bot_emote_list = load_bot_emote_list()
class Roles:
    def __init__(self):
        self.valid_roles = ['moderator','host']  # Define valid roles
         # Load teleport locations when the bot starts

    def assign_role(self, username: str, role: str) -> str:
        # Logic to assign the role to the user
        # This is a placeholder; implement your actual role assignment logic here
        return f"Role '{role}' assigned to @{username}."

    def list_roles(self) -> str:
        return f"Available roles: {', '.join(self.valid_roles)}"

# Define authorized users


# No unused feature lists - keeping code clean

# Initialize a dictionary to store teleportation points
teleportation_points = {}

# Dictionary to store outfit codes
Moderator = {}




class MyBot(BaseBot):
    user_roles = {}  # Dictionary to keep track of user roles
    message_queue = deque()  # Queue to hold messages
    emote_queue = deque()    # Queue to hold emotes
    message_rate_limit = 10  # Messages per minute
    emote_rate_limit = 5    # Emotes per minute
    last_message_time = datetime.now()
    last_emote_time = datetime.now()
    user_data = {}

    def __init__(self, room_id: str, token: str, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.room_id = room_id
        self.token = token
        self.last_set_location_file = "last_set_location.json"
        self.set_position = None
        self.load_last_set_location()
        self.bot_name = ""
        self.session_metadata = None  # Will be set in on_start
        self.looping_users = {}
        self.looping_tasks = {}
        self.looping_emotes = {}
        self.roles = Roles()
        self.room_owner = None  # Will be set in on_start
        self.authorized_users = self.user_roles
        self.fun_fact_task = None
        self.message_time = None
        self.get_emote_duration = 30
        self.send_welcome_message = False
        self.looping_emote_task = None
        self.load_user_roles()
        self.user_data = {}
        self.load_user_data()
        self.room_name = None  # Initialize as None, will be set in on_start
        self.user_last_visit = {}  # Dictionary to store user last visit times
        self.on_user_join_task = None  # Task to handle user join events
        self.last_message_time = datetime.now()  # Track the last time a message was sent
        self.mute_duration = timedelta()  # Track mute duration
        self.room_invite_link = "https://high.rs/room?id=6887cab4c1f8294414ee1bb6&invite_id=6888fe73d52cb5163bbed7de"
        self.user_profile_data_file = 'user_profile_data.json'
        self.user_profiles = {}
        self.user_profiles = self.load_user_profiles()
        self.positions_folder = Path("teleport_positions")
        self.positions_folder.mkdir(exist_ok=True)
        self.frozen_users = {}  # Dictionary to store frozen users
        self.frozen_users_ids = {}  # Dictionary to store frozen users IDs
        self.load_last_set_location()
        self.save_last_set_location()
        self.webapi = WebAPI()  # Initialize the WebAPI
        self.bot_emote_task = None  # Initialize bot emote task

        # Welcome message settings
        self.welcome_message = f"Welcome to {self.room_name}\nPM me to get started or use '-emotelist' to see all available emotes!"
        self.welcome_loop_interval = 1800  # 30 minutes default
        self.welcome_loop_task = None
        self.load_welcome_settings()

        # VIP announcement settings
        self.vip_announcement = "🌟 VIP ACCESS AVAILABLE! 🌟\nTip 100g to get VIP for 30 days!\n✨ Benefits: Special reactions, VIP teleports, -summon & -clear commands\nUse '-vip info' for details!"
        self.vip_announcement_interval = 120  # 2 minutes (120 seconds)
        self.vip_announcement_task = None
        self.load_vip_announcement_settings()

        # AutoMod settings
        self.automod_enabled = False
        self.automod_settings = {
            "min_account_age_days": 7,
            "auto_kick_new_accounts": False,
            "banned_words_kick": False,
            "spam_protection": False,
            "max_messages_per_minute": 10
        }
        self.banned_words = [
            "spam", "scam", "hack", "cheat", "bot", "fake", "virus", 
            "free", "money", "cash", "prize", "winner", "click", "link"
        ]
        self.user_message_count = {}  # Track user message frequency
        self.load_automod_settings()

        # Shadow Clone settings
        self.shadow_clone_active = False
        self.shadow_clone_task = None
        self.user_position_history = {}  # Store position history for each user
        self.shadow_delay = 3  # 3 second delay for shadow effect
        self.max_history_length = 10  # Maximum positions to store per user

        # Reality Glitch settings
        self.reality_glitch_active = False
        self.reality_glitch_task = None
        self.original_reality = {}  # Store original user positions
        self.glitch_intensity = 3  # How dramatic the glitches are
        self.glitch_frequency = 5  # Seconds between glitches

        # Floor positions
        self.floor1_position = Position(18.0, 0.0, 7.5)  # Default floor 1 position
        self.floor2_position = Position(13.5, 8.25, 7.5)  # Default floor 2 position
        self.floor3_position = Position(9.5, 17.75, 10.5)  # Default floor 3 position
        self.load_floor_positions()

        # Flash Mode settings
        self.flash_mode_users = set()  # Set of user IDs who have flash mode enabled

        # Load bot emotes
        self.bot_emote_list = load_bot_emote_list()
        self.vip_users = set()
        self.vip_users_file = 'vip_users.json'
        self.vip_expiry_file = 'vip_expiry.json'
        self.vip_expiry = {}  # Track VIP expiration dates {user_id: timestamp}
        self.load_vip_users()
        self.load_vip_expiry()

        # Floor command toggles (independent for each floor)
        self.floor_commands_enabled = {
            'f1': True,
            'f2': True,
            'f3': True
        }
        self.floor_toggle_file = 'floor_toggle.json'
        self.load_floor_toggle()

        # Time-based unlock system for normal users
        self.user_unlocks = {}  # Track unlocked commands {user_id: {command: expiry_timestamp}}
        self.unlock_file = 'user_unlocks.json'
        self.load_user_unlocks()

    def get_user_rank(self, command_count: int) -> tuple[str, str]:
        """Return (rank_name, emoji) based on command count."""
        if command_count >= 1000:
            return ("Legend", "🏆")
        elif command_count >= 500:
            return ("Pro", "🔥")
        elif command_count >= 200:
            return ("Regular", "💎")
        elif command_count >= 50:
            return ("Active", "✨")
        elif command_count >= 10:
            return ("Newbie", "🌱")
        else:
            return ("Beginner", "👋")

    def load_user_data(self):
        """Loads user data from user_data.json."""
        if os.path.exists('user_data.json'):
            with open('user_data.json', 'r') as f:
                try:
                    self.user_data = json.load(f)
                except json.JSONDecodeError:
                    self.user_data = {}  # Handle empty or corrupt file
        else:
            self.user_data = {}

    def save_user_data(self):
        """Saves user data to user_data.json."""
        with open('user_data.json', 'w') as f:
            json.dump(self.user_data, f)
        logger.info("User data saved")

    def load_user_roles(self):
        """Load user roles from a JSON file."""
        try:
            with open('user_roles.json', 'r') as f:
                self.user_roles = json.load(f)
        except FileNotFoundError:
            self.user_roles = {}  # Initialize to empty if file doesn't exist
        except json.JSONDecodeError:
            self.user_roles = {}  # Initialize to empty if JSON is invalid

    def save_user_roles(self):
        """Save user roles to a JSON file."""
        with open('user_roles.json', 'w') as f:
            json.dump(self.user_roles, f)

    def load_user_logs(self):
        """Loads user logs from user_logs.json."""
        if os.path.exists('user_logs.json'):
            with open('user_logs.json', 'r') as f:
                try:
                    return json.load(f)
                except json.JSONDecodeError:
                    return {}  # Handle empty or corrupt file
        return {}

    def save_user_logs(self, user_logs):
        """Saves user logs to user_logs.json."""
        with open('user_logs.json', 'w') as f:
            json.dump(user_logs, f)

    def load_user_profiles(self):
        """Loads user profiles from user_profile_data.json."""
        if os.path.exists(self.user_profile_data_file):
            with open(self.user_profile_data_file, 'r') as f:
                try:
                    return json.load(f)
                except json.JSONDecodeError:
                    return {}  # Handle empty or corrupt file
        return {}

    def save_user_profiles(self):
        """Saves user profiles to user_profile_data.json."""
        with open(self.user_profile_data_file, 'w') as f:
            json.dump(self.user_profiles, f)

    def load_automod_settings(self):
        """Load automod settings from file."""
        try:
            with open('automod_settings.json', 'r') as f:
                loaded_settings = json.load(f)
                self.automod_enabled = loaded_settings.get('enabled', False)
                self.automod_settings.update(loaded_settings.get('settings', {}))
                self.banned_words = loaded_settings.get('banned_words', self.banned_words)
        except (FileNotFoundError, json.JSONDecodeError):
            self.save_automod_settings()  # Create default file

    def save_automod_settings(self):
        """Save automod settings to file."""
        settings_data = {
            'enabled': self.automod_enabled,
            'settings': self.automod_settings,
            'banned_words': self.banned_words
        }
        with open('automod_settings.json', 'w') as f:
            json.dump(settings_data, f, indent=4)

    def load_welcome_settings(self):
        """Load welcome message settings from file."""
        try:
            with open('welcome_settings.json', 'r') as f:
                settings = json.load(f)
                self.welcome_message = settings.get('message', self.welcome_message)
                self.welcome_loop_interval = settings.get('interval', 1800)
        except (FileNotFoundError, json.JSONDecodeError):
            self.save_welcome_settings()  # Create default file

    def save_welcome_settings(self):
        """Save welcome message settings to file."""
        settings_data = {
            'message': self.welcome_message,
            'interval': self.welcome_loop_interval
        }
        with open('welcome_settings.json', 'w') as f:
            json.dump(settings_data, f, indent=4)

    def load_vip_announcement_settings(self):
        """Load VIP announcement settings from file."""
        try:
            with open('vip_announcement_settings.json', 'r') as f:
                settings = json.load(f)
                self.vip_announcement = settings.get('message', self.vip_announcement)
                self.vip_announcement_interval = settings.get('interval', 300)
        except (FileNotFoundError, json.JSONDecodeError):
            self.save_vip_announcement_settings()  # Create default file

    def save_vip_announcement_settings(self):
        """Save VIP announcement settings to file."""
        settings_data = {
            'message': self.vip_announcement,
            'interval': self.vip_announcement_interval
        }
        with open('vip_announcement_settings.json', 'w') as f:
            json.dump(settings_data, f, indent=4)

    @staticmethod
    def load_conversations(file_path="conversations.json"):
        try:
            with open(file_path, "r") as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    @staticmethod
    def save_conversations(conversations, file_path="conversations.json"):
        with open(file_path, "w") as f:
            json.dump(conversations, f)

    @staticmethod
    def load_UserEmote_ids(file_path="UserEmotes.json"):
        try:
            with open(file_path, "r") as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    @staticmethod
    def save_UserEmote_ids(UserEmote_ids, file_path="UserEmotes.json"):
        with open(file_path, "w") as f:
            json.dump(UserEmote_ids, f)

    def save_position(self, position_name, position, restricted=False):
        file_path = self.positions_folder / f"{position_name}.json"
        with open(file_path, 'w') as f:
            json.dump({
                "x": position.x,
                "y": position.y,
                "z": position.z,
                "facing": position.facing,
                "restricted": restricted
            }, f)
    def load_last_set_location(self):
        # Load last set location from JSON file if it exists
        if os.path.exists(self.last_set_location_file):
            try:
                with open(self.last_set_location_file, "r") as file:
                    data = json.load(file)
                    self.set_position = self.deserialize_position(data.get("last_set_position", None))  # Load the last set position
            except json.JSONDecodeError:
                print("Error: Last set location file is empty or invalid. Initializing with default value.")
                self.set_position = None

    def load_position(self, position_name):
        file_path = self.positions_folder / f"{position_name}.json"
        if file_path.exists():
            with open(file_path, 'r') as f:
                data = json.load(f)
                return Position(
                    data.get("x", 0),
                    data.get("y", 0),
                    data.get("z", 0),
                    facing=data.get("facing", 'FrontRight')
                ), data.get("restricted", False)
        return None, None

    def delete_position(self, position_name):
        file_path = self.positions_folder / f"{position_name}.json"
        if file_path.exists():
            os.remove(file_path)
            return True
        return False
    def load_moderators(self):
        try:
            with open("moderators.json", "r") as file:
                content = file.read().strip()  # Read and strip whitespace
                if content:  # Check if the content is not empty
                    self.moderators = json.loads(content)  # Use loads to decode
                else:
                    self.moderators = []  # Initialize to an empty list if the file is empty
        except FileNotFoundError:
            self.moderators = []  # Initialize to an empty list if the file doesn't exist
        except json.JSONDecodeError:
            self.moderators = []  # Initialize to an empty list if JSON is invalid
            logger.error("Failed to decode moderators.json. Initialized to an empty list.")
    def save_moderators(self):
      with open("moderators.json", "w") as file:
            json.dump(self.moderators, file)
    def save_last_set_location(self):
        # Save the last set location to JSON file
        data = {
            "last_set_position": self.serialize_position(self.set_position)  # Serialize the position
        }
        with open(self.last_set_location_file, "w") as file:
            json.dump(data, file, indent=4)

    def serialize_position(self, position):
        # Convert the position object to a serializable format
        if position is None:
            return None
        return {
            "x": position.x,  # Assuming position has x, y, and z attributes
            "y": position.y,
            "z": position.z
        }

    def deserialize_position(self, position_data):
        # Convert the serialized position back to a Position object
        if position_data is None:
            return None
        # Use get to avoid KeyError and provide default values if keys are missing
        x = position_data.get("x", 0)  # Default to 0 if x is missing
        y = position_data.get("y", 0)  # Default to 0 if y is missing
        z = position_data.get("z", 0)  # Default to 0 if z is missing
        return Position(x, y, z)  # Adjust based on your Position class

    def load_last_set_location(self):
        # Load last set location from JSON file if it exists
        if os.path.exists(self.last_set_location_file):
            try:
                with open(self.last_set_location_file, "r") as file:
                    data = json.load(file)
                    self.set_position = self.deserialize_position(data.get("last_set_position", None))  # Load the last set position
            except json.JSONDecodeError:
                print("Error: Last set location file is empty or invalid. Initializing with default value.")
                self.set_position = None


    async def on_start(self, session_metadata: SessionMetadata) -> None:
        self.session_metadata = session_metadata
        # Get the room name from session metadata
        self.room_name = session_metadata.room_info.room_name# Set the actual room owner ID
        self.room_owner = session_metadata.room_info.owner_id
        logger.info(f"Bot started in room: {self.room_name}")
        logger.info(f"Room owner ID: {self.room_owner}")

        logger.info(f"{self.bot_name} is running!")
        self.print_session_metadata(session_metadata)
        self.welcome_loop_task = asyncio.create_task(self.start_welcome_loop())
        self.vip_announcement_task = asyncio.create_task(self.start_vip_announcement_loop())
        asyncio.create_task(self.monitor_frozen_users())
        # Initialize shadow clone system
        self.shadow_clone_active = False
        self.shadow_clone_task = None
        await asyncio.sleep(10)
        self.load_last_set_location()
        await asyncio.sleep(10)

        # Only teleport if we have a valid position
        if self.set_position:
            try:
                await self.highrise.teleport(session_metadata.user_id, dest=self.set_position)
                logger.info(f"Bot teleported to saved position: {self.set_position}")
            except Exception as e:
                logger.error(f"Failed to teleport to saved position: {e}")
                # Reset invalid position
                self.set_position = None
                self.save_last_set_location()
        else:
            logger.info("No saved position found, bot will stay at spawn location")

        await asyncio.sleep(10)
        self.load_user_data()
        # Flash mode is now manual - users can enable it with -flash on
        logger.info("Flash mode is set to manual - users can enable with -flash on")
        asyncio.create_task(self.start_emote_dance_loop())




    def print_session_metadata(self, session_metadata: SessionMetadata) -> None:
        logger.debug("Session Metadata structure:")
        for attr in dir(session_metadata):
            if not attr.startswith("_"):
                value = getattr(session_metadata, attr)
                logger.debug(f"{attr}: {value}")

    async def on_user_join(self, user: User, position: Position) -> None:
        try:
            # Get room privilege first
            privilege_response = await self.highrise.get_room_privilege(user.id)

            user_id = user.id
            if user_id not in self.user_data:
                self.user_data[user_id] = {"join_count": 0, "total_time": 0, "last_join": None}
                self.user_last_visit[user.username] = datetime.now(timezone.utc).timestamp()

            # Ensure all required keys exist (fix for corrupted data)
            if "join_count" not in self.user_data[user_id]:
                self.user_data[user_id]["join_count"] = 0
            if "total_time" not in self.user_data[user_id]:
                self.user_data[user_id]["total_time"] = 0
            if "last_join" not in self.user_data[user_id]:
                self.user_data[user_id]["last_join"] = None

            self.user_data[user_id]["join_count"] += 1
            self.user_data[user_id]["last_join"] = datetime.now(timezone.utc).timestamp()

            join_count = self.user_data[user_id]["join_count"]

            # Flash mode is now manual - users can enable it themselves with -flash on

            # Get current IST time and show last active time
            ist_timezone = timezone(timedelta(hours=5, minutes=30))
            current_ist_time = datetime.now(ist_timezone)
            time_str = current_ist_time.strftime("%d.%m.%Y %H:%M:%S")

            # Send decorative welcome message with room name and last seen time in DM
            welcome_with_time = f"""🌟 Welcome @{user.username}! 🌟
🏠 Room: {self.room_name}
🕐 Last Seen: {time_str}
⚡ Flash Mode: Use '-flash on' to enable instant teleportation!"""
            await self.highrise.send_whisper(user.id, welcome_with_time)

            # List of messages to send when a moderator joins
            moderator_messages = [
                f"𝘽𝙤𝙤𝙢 @{user.username} 𝗵𝗮𝘀 𝗮𝗿𝗿𝗶𝘃𝗲𝗱! 𝗟𝗲𝘁 𝘁𝗵𝗲 𝗳𝘂𝗻 𝗯𝗲 𝗴𝗶𝘃𝗲𝗻!🎉!",
                f"𝙇𝙤𝙤𝙠 𝙬'𝙨 𝙝𝙚𝙧𝙚! @{user.username} 𝙝𝙖𝙨 𝙟𝙤𝙞𝙣𝙚𝙙 𝙪𝙨! 𝙇𝙚𝙩 𝙩𝙝𝙚 𝙛𝙪𝙣 𝙗𝙚𝙜𝙞𝙣𝙨 😼!",
                f"@{user.username} 𝙞𝙨 𝙞𝙣 𝙩𝙝𝙚 𝙝𝙤𝙪𝙨𝙚! 𝙏𝙞𝙢𝙚 𝙛𝙤𝙧 𝙨𝙤𝙢𝙚 𝙛𝙪𝙣🥳!",
                f"𝘼𝙩𝙩𝙚𝙣𝙩𝙞𝙤𝙣 𝙚𝙫𝙚𝙧𝙮𝙤𝙣𝙚! @{user.username} 𝙞𝙨 𝙣𝙤𝙬 𝙞𝙣 𝙩𝙝𝙚 𝙧𝙤𝙤𝙢🤫!",
                f"𝙏𝙃𝙀 𝙍𝙊𝙊𝙈 𝙄𝙎 𝙎𝙃𝘼𝙆𝙄𝙉𝙂! @{user.username} 𝙄𝙎 𝙄𝙉 𝙏𝙃𝙀 𝙃𝙊𝙐𝙎𝙀🌪️!",
                f"𝙏𝙃𝙀 𝙋𝙊𝙒𝙀𝙍𝙁𝙐𝙇 @{user.username} 𝙃𝘼𝙎 𝘼𝙍𝙍𝙄𝙑𝙀𝘿! 🚀",
                f"𝙏𝙃𝙀 𝙍𝙊𝙊𝙈 𝙄𝙎 𝙊𝙑𝙀𝙍𝙋𝙊𝙒𝙀𝙍𝙀𝘿! @{user.username} 𝙄𝙎 𝙄𝙉 𝙏𝙃𝙀 𝙃𝙊𝙐𝙎𝙀🔥!",
                f"𝙏𝙃𝙀 𝙎𝙐𝙋𝙀𝙍𝙄𝙊𝙍 @{user.username} 𝙃𝘼𝙎 𝘼𝙍𝙍𝙄𝙑𝙀𝘿! 👑",
                f"𝙏𝙃𝙀 𝙍𝙊𝙊𝙈 𝙄𝙎 𝙎𝙃𝘼𝙆𝙄𝙉𝙂! @{user.username} 𝙄𝙎 𝙄𝙉 𝙏𝙃𝙀 𝙃𝙊𝙐𝙎𝙀🌪️!",
                f"👑 𝙏𝙃𝙀 𝙇𝙀𝘿𝙀𝙍 𝙃𝘼𝙎 𝙀𝙉𝙏𝙀𝙍𝙀𝘿! @{user.username} 𝙄𝙎 𝙄𝙉 𝙏𝙃𝙀 𝙃𝙊𝙐𝙎𝙀👑!",
            ]

            if privilege_response.moderator:
                # Send moderator welcome message and reactions
                message = random.choice(moderator_messages)
                await self.highrise.chat(message)
                for _ in range(10):
                    await self.highrise.react("wink", user_id)

            self.save_user_data()

            # Check if the user is a VIP and check expiry
            if self.check_vip_expiry(user_id):
                for _ in range(10):
                    react = random.choice(["heart", "wink", "clap", "wave"])
                    await self.highrise.react(react, user_id)

            # AutoMod check for new accounts (skip for moderators and room owner)
            if (self.automod_enabled and 
                self.automod_settings.get("auto_kick_new_accounts", False) and 
                not privilege_response.moderator and 
                user.id != self.session_metadata.room_info.owner_id):

                try:
                    # Get user's account creation date from their ID
                    user_timestamp = int(user.id[:8], 16)
                    account_creation = datetime.fromtimestamp(user_timestamp)
                    account_age = (datetime.now() - account_creation).days

                    min_age = self.automod_settings.get("min_account_age_days", 7)
                    if account_age < min_age:
                        await self.highrise.moderate_room(user.id, "kick")
                        await self.highrise.chat(f"@{user.username} was auto-kicked (account age: {account_age} days, minimum: {min_age} days)")
                except Exception as e:
                    logger.error(f"AutoMod account age check failed: {e}")

        except Exception as e:
            logger.exception(f"Error in on_user_join: {str(e)}")



    async def on_user_leave(self, user: User) -> None:
        try:
            user_id = user.id
            if user_id in self.user_data:
                # Ensure all required keys exist (fix for corrupted data)
                if "last_join" not in self.user_data[user_id]:
                    self.user_data[user_id]["last_join"] = None
                if "total_time" not in self.user_data[user_id]:
                    self.user_data[user_id]["total_time"] = 0

                if self.user_data[user_id]["last_join"] is not None:
                    join_time = self.user_data[user_id]["last_join"]
                    leave_time = datetime.now(timezone.utc).timestamp()
                    time_spent = leave_time - join_time
                    self.user_data[user_id]["total_time"] += time_spent
                    self.user_data[user_id]["last_join"] = None
                    self.save_user_data()

            # Remove user from flash mode when they leave
            if user.id in self.flash_mode_users:
                self.flash_mode_users.remove(user.id)

        except Exception as e:
            logger.exception(f"Error in on_user_leave: {str(e)}")

    async def on_tip(self, sender: User, receiver: User, tip: Item) -> None:
        """Handle tip events - grant VIP for 100 gold tips."""
        try:
            # SECURITY: Only grant VIP if the bot is the receiver of the tip
            if receiver.id != self.session_metadata.user_id:
                return

            # Check if tip is exactly 100 gold (gold_bar_100 item)
            if tip.type == "gold_bar_100" and tip.amount == 1:
                # Grant VIP for 30 days
                self.grant_vip(sender.id, duration_days=30)

                # Calculate expiry date
                expiry_date = datetime.now(timezone.utc) + timedelta(days=30)
                expiry_str = expiry_date.strftime("%B %d, %Y")

                # Send confirmation messages
                await self.highrise.chat(f"🌟 Thank you @{sender.username} for your 100g tip! You've been granted VIP access for 30 days! 🎉")
                await self.highrise.send_whisper(
                    sender.id,
                    f"🌟 VIP GRANTED!\n"
                    f"Thank you for tipping 100g!\n"
                    f"✨ VIP Benefits:\n"
                    f"- Special reactions on join\n"
                    f"- VIP commands & teleports\n"
                    f"- VIP badge in profile\n\n"
                    f"📅 Expires: {expiry_str}\n"
                    f"Use '-profile' to check!"
                )

                logger.info(f"VIP granted to {sender.username} ({sender.id}) via 100g tip to bot")

        except Exception as e:
            logger.exception(f"Error in on_tip: {str(e)}")

    async def on_emote(self, user: User, emote_id: str, receiver: User | None) -> None:
        """Handle emote events."""
        pass  # Reserved for future use

    async def on_user_move(self, user: User, position: Position) -> None:
        """Handle user movement and flash mode teleportation."""
        try:
            # Flash mode: instant teleportation for users who have it enabled
            if user.id in self.flash_mode_users:
                try:
                    # Instantly teleport user to the position they clicked/moved to
                    await self.highrise.teleport(user.id, position)
                except Exception as flash_error:
                    logger.error(f"Flash mode teleport failed for {user.username}: {str(flash_error)}")
                    # Remove user from flash mode if teleportation consistently fails
                    self.flash_mode_users.discard(user.id)
                    await self.highrise.send_whisper(user.id, "⚡ Flash mode disabled due to teleportation error. Try enabling it again.")

            # Update position history for shadow clone system
            if self.shadow_clone_active and user.id != self.session_metadata.user_id:
                current_time = asyncio.get_event_loop().time()
                if user.id not in self.user_position_history:
                    self.user_position_history[user.id] = []

                self.user_position_history[user.id].append({
                    'position': position,
                    'timestamp': current_time,
                    'username': user.username
                })

                # Keep only recent history
                if len(self.user_position_history[user.id]) > self.max_history_length:
                    self.user_position_history[user.id].pop(0)

        except Exception as e:
            logger.exception(f"Error in on_user_move: {str(e)}")





    async def on_chat(self, user: User, message: str) -> None:
        # Ensure emote_list is accessible in this scope
        global emote_list
        if not emote_list:
            emote_list = load_emote_list()

        user_id = user.id
        UserEmote_ids = self.load_UserEmote_ids()
        privilege_response = await self.highrise.get_room_privilege(user_id)
        room_owner = self.session_metadata.room_info.owner_id

        # --- Check if user has DMed bot first (required to use commands) ---
        # Allow moderators and room owner to bypass this check
        is_moderator = privilege_response.moderator if privilege_response else False
        if message.strip().startswith("-") and user_id not in UserEmote_ids and not is_moderator and user_id != room_owner:
            return  # Silently ignore commands from users who haven't DMed the bot

        # --- Command Usage Counter ---
        # Only count if message starts with '-'
        if message.strip().startswith("-"):
            if user_id not in self.user_data:
                self.user_data[user_id] = {}
            if "command_count" not in self.user_data[user_id]:
                self.user_data[user_id]["command_count"] = 0
            self.user_data[user_id]["command_count"] += 1
            self.save_user_data()

        # --- Get Level Command (send in DM) ---
        if message.strip().lower() == "-getlvl":
            total_time = self.user_data.get(user_id, {}).get("total_time", 0)
            hours_spent = total_time / 3600

            is_moderator = privilege_response.moderator if privilege_response else False
            is_vip = user_id in self.vip_users

            if is_moderator or is_vip:
                status_msg = "🎉 You have full access to all commands!"
                if is_moderator:
                    status_msg += "\n🛡️ Moderator privileges active"
                if is_vip:
                    status_msg += "\n🌟 VIP membership active"
                await self.highrise.send_whisper(user.id, status_msg)
                return

            # Check unlock eligibility
            self.check_unlock_eligibility(user_id)

            # Unlock chart
            unlock_chart = [
                (5, "summon", 2, "📍"),
                (10, "clear", 3, "🧹"),
                (20, "goto", 5, "🚀"),
                (30, "loop", 7, "🔄"),
            ]

            level_msg = f"⏱️ 𝗧𝗶𝗺𝗲 𝗦𝗽𝗲𝗻𝘁: {hours_spent:.1f} hours\n\n"
            level_msg += "╔════════════════════════╗\n"
            level_msg += "║   🎯 𝗨𝗡𝗟𝗢𝗖𝗞 𝗣𝗥𝗢𝗚𝗥𝗘𝗦𝗦   ║\n"
            level_msg += "╚════════════════════════╝\n\n"

            for hours_req, cmd, duration, emoji in unlock_chart:
                if hours_spent >= hours_req:
                    # Check if active
                    if self.has_unlock(user_id, cmd):
                        expiry = self.user_unlocks[user_id][cmd]
                        days_left = int((expiry - datetime.now(timezone.utc).timestamp()) / 86400)
                        level_msg += f"{emoji} -{cmd}: ✅ Active ({days_left}d)\n"
                    else:
                        level_msg += f"{emoji} -{cmd}: 🔓 Unlocked (use to activate)\n"
                else:
                    remaining = hours_req - hours_spent
                    level_msg += f"{emoji} -{cmd}: 🔒 {remaining:.1f}h needed\n"

            level_msg += f"\n💡 Stay active to unlock more commands!"
            await self.highrise.send_whisper(user.id, level_msg)
            return

        # --- VIP Info Command (send in DM) ---
        if message.strip().lower() == "-vip info" or message.strip().lower() == "-vipinfo":
            vip_info_msg = (
                "╔══════════════════════════╗\n"
                "║    🌟 𝗩𝗜𝗣 𝗠𝗘𝗠𝗕𝗘𝗥𝗦𝗛𝗜𝗣    ║\n"
                "╚══════════════════════════╝\n\n"
                "💎 𝗛𝗼𝘄 𝘁𝗼 𝗴𝗲𝘁 𝗩𝗜𝗣:\n"
                "Type '-buyvip' in my DM to start the purchase process!\n\n"
                "✨ 𝗩𝗜𝗣 𝗕𝗲𝗻𝗲𝗳𝗶𝘁𝘀:\n"
                "🎁 Special reactions when you join\n"
                "📍 Access to VIP teleport locations\n"
                "🚀 -summon command (bring users to you)\n"
                "🧹 -clear command (clear your area)\n"
                "🌟 VIP badge in your profile\n"
                "⚡ Priority access to all features\n\n"
                "💰 𝗣𝗿𝗶𝗰𝗲: 100 gold bars\n"
                "⏰ 𝗗𝘂𝗿𝗮𝘁𝗶𝗼𝗻: 30 days\n\n"
                "📨 Ready to upgrade? Type '-buyvip' now!"
            )

            # Try to get the DM conversation_id
            conversation_id = None
            try:
                conversations_resp = await self.highrise.get_conversations()
                if hasattr(conversations_resp, 'conversations'):
                    for conv in conversations_resp.conversations:
                        if conv.member_ids and user_id in conv.member_ids and len(conv.member_ids) == 2:
                            conversation_id = conv.id
                            break
            except Exception:
                conversation_id = None
            if conversation_id:
                await self.highrise.send_message(conversation_id, vip_info_msg)
            else:
                await self.highrise.send_whisper(user.id, vip_info_msg)
            return

        # --- Help Command (send in DM) ---
        if message.strip().lower() == "-help" or message.strip().lower() == "help":
            # Check if user has messaged the bot before
            if user_id not in UserEmote_ids:
                await self.highrise.send_whisper(user.id, "Please send me a message in DMs first to unlock the help menu! 📨")
                return
            
            # Get conversation ID
            conversation_id = None
            try:
                conversations_resp = await self.highrise.get_conversations()
                if hasattr(conversations_resp, 'conversations'):
                    for conv in conversations_resp.conversations:
                        if conv.member_ids and user.id in conv.member_ids and len(conv.member_ids) == 2:
                            conversation_id = conv.id
                            break
            except Exception:
                conversation_id = None

            # Fallback to whisper if conversation not found
            async def send_help_msg(msg):
                if conversation_id:
                    await self.highrise.send_message(conversation_id, msg)
                else:
                    await self.highrise.send_whisper(user.id, msg)

            # Check user privileges
            is_mod = privilege_response.moderator if privilege_response else False
            is_owner = user.id == room_owner
            bot_owners = ["Mr__Sad", "Shinigami_souls", "CHIEF._"]
            is_bot_owner = user.username in bot_owners

            # Base commands for all users
            help_msg1 = (
                "🤖 Bot Help Menu:\n\n"
                "📝 Basic Commands:\n"
                "-emotelist - Get full list\n"
                "-profile - View your stats\n"
                "-getlvl - Check unlock progress\n"
                "-vip info - VIP membership info\n"
                "-flash on/off - Teleport mode\n"
                "-goto @user - Go to user\n"
                "-loop <emote> - Loop emote"
            )
            await send_help_msg(help_msg1)
            await asyncio.sleep(0.5)

            help_msg2 = (
                "💡 Emote Tips:\n"
                "• Type emote number or name\n"
                "• Type 'stop' to end loop\n"
                "• -match <emote> @user\n"
                "  to sync with someone\n\n"
                "🌟 VIP Access:\n"
                "Tip 100g to get VIP for 30 days!\n"
                "Access VIP teleports & more!"
            )
            await send_help_msg(help_msg2)
            await asyncio.sleep(0.5)

            # VIP commands
            if user.id in self.vip_users:
                vip_msg = (
                    "🌟 VIP Commands:\n"
                    "-summon @user - Bring user\n"
                    "-clear - Clear your area"
                )
                await send_help_msg(vip_msg)
                await asyncio.sleep(0.5)

            # Moderator commands
            if is_mod or is_owner:
                mod_msg1 = (
                    "🛡️ Moderator Commands:\n"
                    "-tele @user <spot> - TP user\n"
                    "-send <emote> @user\n"
                    "-loop @user <emote>\n"
                    "-summon @user - Bring user\n"
                    "-stuck/@user - Freeze user"
                )
                await send_help_msg(mod_msg1)
                await asyncio.sleep(0.5)

                mod_msg2 = (
                    "-leave @user - Unfreeze\n"
                    "-kick/@mute/@ban @user\n"
                    "-heartall/winkall\n"
                    "-heart @user <count>\n"
                    "-<emote> all - Send to all"
                )
                await send_help_msg(mod_msg2)
                await asyncio.sleep(0.5)

                mod_msg3 = (
                    "-bot <emote>/all/stop\n"
                    "-come - Bot comes to you\n"
                    "-set - Save bot position\n"
                    "-goback - Return to spot\n"
                    "-create/remove tele"
                )
                await send_help_msg(mod_msg3)
                await asyncio.sleep(0.5)

                mod_msg4 = (
                    "-automod on/off/settings\n"
                    "-time <days> - Age check\n"
                    "-flash list/stop\n"
                    "-inviteall - Invite DMs"
                )
                await send_help_msg(mod_msg4)
                await asyncio.sleep(0.5)

                mod_msg5 = (
                    "🎨 Fun Commands:\n"
                    "-shadow clone on/off\n"
                    "-reality glitch on/off\n"
                    "-dance party\n"
                    "-announcement <msg>"
                )
                await send_help_msg(mod_msg5)
                await asyncio.sleep(0.5)

            # Bot owner exclusive commands
            if is_bot_owner:
                owner_msg1 = (
                    "👑 Owner Commands:\n"
                    "-addemo <name> <id>\n"
                    "-rememo <name/num>\n"
                    "-updatenames - Refresh\n"
                    "-promote @user <role>"
                )
                await send_help_msg(owner_msg1)
                await asyncio.sleep(0.5)

                owner_msg2 = (
                    "-goroom <room_id>\n"
                    "-changefit - Change bot\n"
                    "-updatewelc <msg>\n"
                    "-msgloop <time>s\n"
                    "-updtf1 - Update floor1"
                )
                await send_help_msg(owner_msg2)
                await asyncio.sleep(0.5)

            return

        # --- Profile Command (send in DM) ---
        if message.strip().lower() == "-profile":
            count = self.user_data.get(user_id, {}).get("command_count", 0)
            total_time = self.user_data.get(user_id, {}).get("total_time", 0)
            hours_spent = total_time / 3600
            join_count = self.user_data.get(user_id, {}).get("join_count", 0)

            is_moderator = privilege_response.moderator if privilege_response else False
            is_vip = user_id in self.vip_users

            # Check for unlocks
            self.check_unlock_eligibility(user_id)

            # Get rank and emoji (skip for moderators)
            role_line = ""
            if is_moderator:
                role_line = "🛡️ 𝗥𝗼𝗹𝗲: Moderator\n"
            elif is_vip:
                role_line = "🌟 𝗥𝗼𝗹𝗲: VIP Member\n"
            else:
                rank_name, rank_emoji = self.get_user_rank(count)
                role_line = f"{rank_emoji} 𝗥𝗮𝗻𝗸: {rank_name}\n"

            # Get active unlocks
            unlocked_commands = []
            if user_id in self.user_unlocks:
                current_time = datetime.now(timezone.utc).timestamp()
                for cmd, expiry in self.user_unlocks[user_id].items():
                    if current_time < expiry:
                        days_left = int((expiry - current_time) / 86400)
                        unlocked_commands.append(f"-{cmd} ({days_left}d)")

            unlock_line = ""
            if unlocked_commands and not is_moderator and not is_vip:
                unlock_line = f"🔓 𝗨𝗻𝗹𝗼𝗰𝗸𝗲𝗱: {', '.join(unlocked_commands)}\n"

            profile_msg = (
                f"\n╔══════════════════════════╗\n"
                f"║     📊 𝗣𝗥𝗢𝗙𝗜𝗟𝗘 𝗖𝗔𝗥𝗗     ║\n"
                f"╚══════════════════════════╝\n\n"
                f"👤 𝗨𝘀𝗲𝗿: @{user.username}\n"
                f"{role_line}"
                f"⏱️ 𝗧𝗶𝗺𝗲 𝗦𝗽𝗲𝗻𝘁: {hours_spent:.1f} hours\n"
                f"🔢 𝗖𝗼𝗺𝗺𝗮𝗻𝗱𝘀: {count} used\n"
                f"🚪 𝗩𝗶𝘀𝗶𝘁𝘀: {join_count} times\n"
                f"{unlock_line}\n"
                f"💡 Use '-getlvl' to see unlock progress!"
            )
            # Try to get the DM conversation_id
            conversation_id = None
            try:
                conversations_resp = await self.highrise.get_conversations()
                if hasattr(conversations_resp, 'conversations'):
                    for conv in conversations_resp.conversations:
                        if conv.member_ids and user_id in conv.member_ids and len(conv.member_ids) == 2:
                            conversation_id = conv.id
                            break
            except Exception:
                conversation_id = None
            if conversation_id:
                await self.highrise.send_message(conversation_id, profile_msg)
            else:
                await self.highrise.send_whisper(user.id, profile_msg)
            return

        # --- Emote List Command (send in DM) ---
        if message.lower().startswith("-emotelist"):
            # Reload emote list to get latest updates
            current_emotes = load_emote_list()
            emote_lines = ['Emote list:']
            numeric_emotes = {}
            name_emotes = {}
            for key, data in current_emotes.items():
                if key.isdigit():
                    numeric_emotes[int(key)] = data
                else:
                    name_emotes[key] = data
            for num in sorted(numeric_emotes.keys()):
                emote_id = numeric_emotes[num]["id"]
                emote_name = None
                for name, data in name_emotes.items():
                    if data["id"] == emote_id:
                        emote_name = name
                        break
                if emote_name:
                    emote_lines.append(f'{num}. {emote_name.title()}')
                else:
                    emote_lines.append(f'{num}. Unknown Emote')
            chunk_size = 10
            chunks = [emote_lines[i:i + chunk_size] for i in range(0, len(emote_lines), chunk_size)]
            # Try to get the DM conversation_id
            conversation_id = None
            try:
                conversations_resp = await self.highrise.get_conversations()
                if hasattr(conversations_resp, 'conversations'):
                    for conv in conversations_resp.conversations:
                        if conv.member_ids and user_id in conv.member_ids and len(conv.member_ids) == 2:
                            conversation_id = conv.id
                            break
            except Exception:
                conversation_id = None
            for chunk in chunks:
                chunk_text = '\n'.join(chunk)
                if conversation_id:
                    await self.highrise.send_message(conversation_id, chunk_text)
                else:
                    await self.highrise.send_whisper(user.id, chunk_text)
                await asyncio.sleep(0.5)
            return

        # AutoMod checks (skip for moderators and room owner)
        if self.automod_enabled and not privilege_response.moderator and user.id != room_owner:
            # Check for banned words
            if self.automod_settings.get("banned_words_kick", False):
                message_lower = message.lower()
                for banned_word in self.banned_words:
                    if banned_word.lower() in message_lower:
                        try:
                            await self.highrise.moderate_room(user.id, "kick")
                            await self.highrise.chat(f"@{user.username} was auto-kicked for using banned word: {banned_word}")
                            return
                        except Exception as e:
                            logger.error(f"AutoMod kick failed: {e}")

            # Spam protection
            if self.automod_settings.get("spam_protection", False):
                current_time = datetime.now()
                if user.id not in self.user_message_count:
                    self.user_message_count[user.id] = []

                # Remove messages older than 1 minute
                self.user_message_count[user.id] = [
                    msg_time for msg_time in self.user_message_count[user.id]
                    if (current_time - msg_time).seconds < 60
                ]

                # Add current message
                self.user_message_count[user.id].append(current_time)

                # Check if user exceeded limit
                max_messages = self.automod_settings.get("max_messages_per_minute", 10)
                if len(self.user_message_count[user.id]) > max_messages:
                    try:
                        await self.highrise.moderate_room(user.id, "mute", 300)  # 5 minute mute
                        await self.highrise.chat(f"@{user.username} was auto-muted for spamming (>{max_messages} messages/minute)")
                        return
                    except Exception as e:
                        logger.error(f"AutoMod mute failed: {e}")

        # Auto-add user to UserEmote_ids if not already added
        if user.id not in UserEmote_ids:
            UserEmote_ids[user.id] = True
            self.save_UserEmote_ids(UserEmote_ids)

        # Check for sit command (single emote, no loop)
        if message.lower().startswith("sit"):
            try:
                await self.highrise.send_emote("sit-idle-cute", self.session_metadata.user_id)
            except Exception as e:
                logger.error(f"Error sending sit emote: {e}")
            return

        # Check for stop command
        if message.lower() == "stop":
            stopped_something = False

            # Stop personal emote loop
            if user.id in self.looping_tasks:
                self.looping_tasks[user.id].cancel()
                del self.looping_tasks[user.id]
                await self.highrise.send_whisper(user.id, "Stopping your personal emote loop.")
                stopped_something = True

            # Stop any match loops involving this user
            if hasattr(self, 'match_tasks'):
                tasks_to_cancel = []
                for match_key, task in self.match_tasks.items():
                    if user.id in match_key:
                        tasks_to_cancel.append(match_key)

                for match_key in tasks_to_cancel:
                    self.match_tasks[match_key].cancel()
                    del self.match_tasks[match_key]
                    await self.highrise.send_whisper(user.id, "Stopping your match loop.")
                    stopped_something = True

            if not stopped_something:
                await self.highrise.send_whisper(user.id, f"You are not currently in any loops, @{user.username}.")
            return

        # Promote command
        if message.startswith("-promote"):
            if user.username != "smarty._.pie":
                await self.highrise.chat("You do not have permission to use this command.")
                return
            parts = message.split()
            if len(parts) != 3:
                await self.highrise.chat("Invalid promote command format.")
                return
            command, username, role = parts
            if "@" not in username:
                username = username
            else:
                username = username[1:]
            if role.lower() not in ["moderator", "designer"]:
                await self.highrise.chat("Invalid role, please specify a valid role.")
                return
            #check if user is in room
            room_users = (await self.highrise.get_room_users()).content
            for room_user, pos in room_users:
                if room_user.username.lower() == username.lower():
                    user_id = room_user.id
                    break
            if "user_id" not in locals():
                await self.highrise.chat("User not found, please specify a valid user and coordinate")
                return
            #promote user
            try:
                # First check if the bot has moderator privileges
                bot_privileges = await self.highrise.get_room_privilege(self.session_metadata.user_id)
                if not bot_privileges.moderator:
                    await self.highrise.chat("I need moderator privileges to promote users.")
                    return

                # Get current user privileges
                permissions = await self.highrise.get_room_privilege(user_id)

                # Set the new role
                if role.lower() == "moderator":
                    permissions.moderator = True
                elif role.lower() == "designer":
                    permissions.designer = True

                # Apply the changes
                await self.highrise.change_room_privilege(user_id, permissions)
                await self.highrise.chat(f"{username} has been promoted to {role}.")
            except Exception as e:
                error_message = str(e)
                if "cannot edit this room" in error_message.lower():
                    await self.highrise.chat("I need moderator privileges to promote users. Please make sure I have the correct permissions.")
                else:
                    await self.highrise.chat(f"Error promoting user: {error_message}")
                return

        # Conversation commands



        if message.lower() == "-fix":
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return

            try:
                await self.highrise.chat("🔄 Bot is refreshing...")
                # Save any necessary state
                self.save_user_data()
                self.save_user_roles()
                self.save_last_set_location()

                # Cancel all running tasks
                for task in self.looping_tasks.values():
                    task.cancel()
                if self.fun_fact_task:
                    self.fun_fact_task.cancel()

                # Reinitialize the bot
                self.looping_tasks.clear()
                self.frozen_users.clear()

                # Restart core tasks
                asyncio.create_task(self.start_welcome_loop())
                asyncio.create_task(self.monitor_frozen_users())

                # Teleport bot back to set position if exists
                if self.set_position:
                    await self.highrise.teleport(self.session_metadata.user_id, dest=self.set_position)

                await self.highrise.chat("✅ Bot has been refreshed successfully!")

            except Exception as e:
                logger.error(f"Error during refresh: {str(e)}")
                await self.highrise.chat("❌ Error occurred while refreshing the bot")

        if message.lower().startswith("-goroom"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return

            parts = message.split()
            if len(parts) != 2:
                await self.highrise.send_whisper(user.id, "Usage: -goroom <room_id>")
                return

            new_room_id = parts[1].strip()

            # Validate room ID format (24 characters)
            if len(new_room_id) != 24:
                await self.highrise.send_whisper(user.id, "Invalid room ID format. Room ID should be 24 characters long.")
                return

            try:
                # Save all current data before switching
                self.save_user_data()
                self.save_user_roles()
                self.save_last_set_location()

                await self.highrise.chat(f"🔄 Attempting to move to room {new_room_id}...")

                # Try to move to the new room using WebAPI
                try:
                    move_request = MoveUserToRoomRequest(
                        room_id=new_room_id,
                        user_id=self.session_metadata.user_id
                    )
                    await self.webapi.move_user_to_room(move_request)

                    # Wait a moment for the move to complete
                    await asyncio.sleep(3)

                    # Check if we have designer privileges in the new room
                    try:
                        bot_privileges = await self.highrise.get_room_privilege(self.session_metadata.user_id)
                        if not bot_privileges.designer:
                            await self.highrise.chat("❌ I need designer privileges in this room to function properly!")
                            await self.highrise.send_whisper(user.id, "Bot needs designer privileges in the target room to operate correctly.")
                        else:
                            await self.highrise.chat("✅ Successfully moved to the new room with designer privileges!")

                            # Update the room ID in the bot instance
                            self.room_id = new_room_id

                            # Restart core tasks after room switch
                            await asyncio.sleep(2)
                            asyncio.create_task(self.start_welcome_loop())
                            asyncio.create_task(self.monitor_frozen_users())

                            # Teleport bot to set position if exists
                            if self.set_position:
                                await asyncio.sleep(1)
                                await self.highrise.teleport(self.session_metadata.user_id, dest=self.set_position)

                    except Exception as privilege_error:
                        logger.error(f"Error checking privileges: {str(privilege_error)}")
                        await self.highrise.chat("✅ Moved to new room, but couldn't verify privileges.")

                except Exception as move_error:
                    logger.error(f"Error moving to room: {str(move_error)}")
                    await self.highrise.send_whisper(user.id, f"❌ Failed to move to room {new_room_id}. Error: {str(move_error)}")
                    return

            except Exception as e:
                logger.error(f"Error during room switch: {str(e)}")
                await self.highrise.send_whisper(user.id, f"❌ Error occurred while switching rooms: {str(e)}")



        # Check for single emote command and automatically start looping
        if message.isdigit():  # Check if the message is a number
            emote_key = message  # Use the message directly as the key
            if emote_key in emote_list:  # Check if the key exists in emote_list
                # Check if user has DMed the bot first
                if user_id not in UserEmote_ids and not is_moderator and user_id != room_owner:
                    await self.highrise.chat(f"@{user.username}, please send me a DM first! Just say 'hello' in my DMs to unlock emotes 📨")
                    return
                # If the user is already looping an emote, stop the existing task
                if user.id in self.looping_tasks:
                    self.looping_tasks[user.id].cancel()
                    del self.looping_tasks[user.id]
                    await self.highrise.send_whisper(user.id, "Stopping your personal emote loop.")

                emote_id = emote_list[emote_key]["id"]
                duration = emote_list[emote_key]["duration"]

                # Create a new task for the emote loop
                async def emote_loop():
                    # Find the emote name for display
                    emote_name = None
                    for name, data in emote_list.items():
                        if data["id"] == emote_id and name != emote_key and not name.isdigit():
                            emote_name = name
                            break

                    if emote_name:
                        await self.highrise.send_whisper(user.id, f"Now looping [{emote_key}. {emote_name.title()}] - Type 'stop' to stop the loop.")
                    else:
                        await self.highrise.send_whisper(user.id, f"Now looping emote [{emote_key}] - Type 'stop' to stop the loop.")

                    while user.id in self.looping_tasks:
                        try:
                            await self.highrise.send_emote(emote_id, user.id)
                            await asyncio.sleep(duration)
                        except Exception as e:
                            print(f"Error sending emote: {e}")
                            break

                self.looping_tasks[user.id] = asyncio.create_task(emote_loop())
                return
        elif message.lower() in emote_list:  # Check if the message is an emote name (case-insensitive)
            # Check if user has DMed the bot first
            if user_id not in UserEmote_ids and not is_moderator and user_id != room_owner:
                await self.highrise.chat(f"@{user.username}, please send me a DM first! Just say 'hello' in my DMs to unlock emotes 📨")
                return
            # If the user is already looping an emote, stop the existing task
            if user.id in self.looping_tasks:
                self.looping_tasks[user.id].cancel()
                del self.looping_tasks[user.id]

            emote_id = emote_list[message.lower()]["id"]
            duration = emote_list[message.lower()]["duration"]

            # Create a new task for the emote loop
            async def emote_loop():
                # Find the emote number for display
                emote_number = None
                for num, data in emote_list.items():
                    if data["id"] == emote_id and num.isdigit():
                        emote_number = num
                        break

                if emote_number:
                    await self.highrise.send_whisper(user.id, f"Now looping [{emote_number}. {message.title()}] - Type 'stop' to stop the loop.")
                else:
                    await self.highrise.send_whisper(user.id, f"Now looping [{message.title()}] - Type 'stop' to stop the loop.")

                while user.id in self.looping_tasks:
                    try:
                        await self.highrise.send_emote(emote_id, user.id)
                        await asyncio.sleep(duration)
                    except Exception as e:
                        print(f"Error sending emote: {e}")
                        break

            self.looping_tasks[user.id] = asyncio.create_task(emote_loop())
            return
        else:
            # Check for emote names with spaces (case-insensitive)
            for emote_name in emote_list.keys():
                if message.lower() == emote_name.lower():  # Case-insensitive comparison
                    # Check if user has DMed the bot first
                    if user_id not in UserEmote_ids and not is_moderator and user_id != room_owner:
                        await self.highrise.chat(f"@{user.username}, please send me a DM first! Just say 'hello' in my DMs to unlock emotes 📨")
                        return
                    # If the user is already looping an emote, stop the existing task
                    if user.id in self.looping_tasks:
                        self.looping_tasks[user.id].cancel()
                        del self.looping_tasks[user.id]

                    emote_id = emote_list[emote_name]["id"]
                    duration = emote_list[emote_name]["duration"]

                    # Create a new task for the emote loop
                    async def emote_loop():
                        # Find the emote number for display
                        emote_number = None
                        for num, data in emote_list.items():
                            if data["id"] == emote_id and num.isdigit():
                                emote_number = num
                                break

                        if emote_number:
                            await self.highrise.send_whisper(user.id, f"Now looping [{emote_number}. {emote_name.title()}] - Type 'stop' to stop the loop.")
                        else:
                            await self.highrise.send_whisper(user.id, f"Now looping [{emote_name.title()}] - Type 'stop' to stop the loop.")

                        while user.id in self.looping_tasks:
                            try:
                                await self.highrise.send_emote(emote_id, user.id)
                                await asyncio.sleep(duration)
                            except Exception as e:
                                print(f"Error sending emote: {e}")
                                break

                    self.looping_tasks[user.id] = asyncio.create_task(emote_loop())
                    return

        if message.lower().startswith("-addtele vip"):
            # VIP-only teleport creation
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, only moderators can create VIP teleports.")
                return

            room_users = (await self.highrise.get_room_users()).content
            for room_user, pos in room_users:
                if room_user.id == user.id:
                    current_position = pos 
                    # Save with "vip" prefix and mark as VIP-only
                    self.save_position("vip", current_position, restricted=True)
                    await self.highrise.send_whisper(user.id, f"VIP teleport location saved! VIP users can use 'vip' to teleport here.")
                    await self.highrise.chat(f"🌟 VIP teleport location has been set by @{user.username}!")
                    break
            else:
                await self.highrise.send_whisper(user.id, "Unable to save your current position.")

        elif message.lower().startswith("-create tele "):
                if not (privilege_response.moderator or user.id == room_owner):
                        await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                        return
                parts = message.split()
                position_name = parts[2]
                restricted = len(parts) > 3 and parts[3].lower() == "restricted"
                room_users = (await self.highrise.get_room_users()).content
                for room_user, pos in room_users:
                    if room_user.id == user.id:
                        current_position = pos 
                        self.save_position(position_name, current_position, restricted=restricted)
                        await self.highrise.send_whisper(user.id, f"Position '{position_name}' saved for teleport (restricted={restricted}).")
                        break
                else:
                    await self.highrise.send_whisper(user.id, "Unable to save your current position.")
        elif message.lower().startswith("-remove tele "):
            if not (privilege_response.moderator or SessionMetadata.room_info.owner_id):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            position_name = message[13:].strip() 
            if self.delete_position(position_name):
                await self.highrise.send_whisper(user.id, f"Position '{position_name}' removed.")
            else:
                await self.highrise.send_whisper(user.id, f"Position '{position_name}' not found.")

        elif message.lower().startswith("-floortoggle"):
            # Toggle floor commands on/off (moderator only)
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, only moderators can toggle floor commands.")
                return

            parts = message.split()
            if len(parts) == 1:
                # Show current status
                status_msg = "🔧 Floor Command Status:\n"
                status_msg += f"• F1: {'✅ Enabled' if self.floor_commands_enabled['f1'] else '❌ Disabled'}\n"
                status_msg += f"• F2: {'✅ Enabled' if self.floor_commands_enabled['f2'] else '❌ Disabled'}\n"
                status_msg += f"• F3: {'✅ Enabled' if self.floor_commands_enabled['f3'] else '❌ Disabled'}\n\n"
                status_msg += "Usage:\n-floortoggle f1/f2/f3 (toggle specific floor)\n-floortoggle all (toggle all floors)"
                await self.highrise.send_whisper(user.id, status_msg)
                return

            target = parts[1].lower()
            
            if target == "all":
                # Toggle all floors
                all_enabled = all(self.floor_commands_enabled.values())
                new_state = not all_enabled
                self.floor_commands_enabled = {'f1': new_state, 'f2': new_state, 'f3': new_state}
                self.save_floor_toggle()
                status = "enabled" if new_state else "disabled"
                await self.highrise.chat(f"🔧 All floor commands have been {status} by @{user.username}!")
                await self.highrise.send_whisper(user.id, f"All floor commands are now {status}.")
            elif target in ['f1', 'f2', 'f3']:
                # Toggle specific floor
                self.floor_commands_enabled[target] = not self.floor_commands_enabled[target]
                self.save_floor_toggle()
                status = "enabled" if self.floor_commands_enabled[target] else "disabled"
                await self.highrise.chat(f"🔧 Floor {target.upper()} command has been {status} by @{user.username}!")
                await self.highrise.send_whisper(user.id, f"Floor {target.upper()} is now {status}.")
            else:
                await self.highrise.send_whisper(user.id, "Usage: -floortoggle f1/f2/f3/all")
        elif message.lower() in [f.stem.lower() for f in self.positions_folder.glob("*.json")]:
            position_name = message.lower()
            saved_position, restricted = self.load_position(position_name)
            if saved_position:
                # Check access for restricted teleports
                if restricted:
                    # VIP teleport - only accessible to VIP users, moderators, and room owner
                    if position_name == "vip":
                        if not (self.check_vip_expiry(user.id) or privilege_response.moderator or user.id == room_owner):
                            await self.highrise.send_whisper(user.id, f"Sorry {user.username}, this is a VIP-only teleport location. Tip 100g to become VIP!")
                            return
                    # Other restricted teleports - only moderators and room owner
                    elif not (privilege_response.moderator or user.id == room_owner):
                        await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                        return

                await self.highrise.teleport(user.id, saved_position)
                await self.highrise.send_whisper(user.id, f"Teleported to '{position_name}'.")
            else:
                await self.highrise.send_whisper(user.id, f"Position '{position_name}' does not exist.")

        if message.lower().startswith("-changefit"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return

            try:
                await self.highrise.set_outfit(outfit=[
                    Item(
                        type='clothing',
                        amount=1,
                        id='body-flesh',
                        account_bound=False,
                        active_palette=0
                    ),
                    Item(
                        type='clothing',
                        amount=1,
                        id='hair-front-n_basic2018wavyshort',
                        account_bound=False,
                        active_palette=7
                    ),
                    Item(
                        type='clothing',
                        amount=1,
                        id='eyebrow-n_10',
                        account_bound=False,
                        active_palette=1
                    ),
                    Item(
                        type='clothing',
                        amount=1,
                        id='nose-n_01',
                        account_bound=False,
                        active_palette=0
                    ),
                    Item(
                        type='clothing',
                        amount=1,
                        id='eye-n_basic2018femininelonglashes',
                        account_bound=False,
                        active_palette=0
                    ),
                    Item(
                        type='clothing',
                        amount=1,
                        id='pants-n_basic2018blackjeans',
                        account_bound=False,
                        active_palette=0
                    ),
                    Item(
                        type='clothing',
                        amount=1,
                        id='shirt-n_basic2018whitetee',
                        account_bound=False,
                        active_palette=0
                    ),
                    Item(
                        type='clothing',
                        amount=1,
                        id='shoes-n_room12019sneakersblack',
                        account_bound=False,
                        active_palette=0
                    ),
                    Item(
                        type='clothing',
                        amount=1,
                        id='mouth-basic2018openthinpeaked',
                        account_bound=False,
                        active_palette=0
                    ),
                    Item(
                        type='clothing',
                        amount=1,
                        id='freckle-n_basic2018freckle22',
                        account_bound=False,
                        active_palette=1
                    ),
                ])
                await self.highrise.send_whisper(user.id, "Bot outfit changed successfully!")
            except Exception as e:
                logger.error(f"Error changing outfit: {str(e)}")
                await self.highrise.send_whisper(user.id, f"Failed to change outfit: {str(e)}")
        if message.startswith('-goback'):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.highrise.teleport(self.session_metadata.user_id, dest=self.set_position)
            await self.highrise.send_whisper(user_id, 'back to my position')
        if message.lstrip().startswith('-tele'):
            if not (privilege_response.moderator or SessionMetadata.room_info.owner_id):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return

            response = await self.highrise.get_room_users()
            users = [content[0] for content in response.content]
            usernames = [user.username.lower() for user in users]

            parts = message[1:].split()
            args = parts[1:]

            if len(args) < 2:
                await self.highrise.send_whisper(user.id, "Usage: -tele @username <position_name>")
                return
            elif args[0][0] != "@":
                await self.highrise.send_whisper(user.id, "Incorrect format. Please use '@username'.")
                return
            elif args[0][1:].lower() not in usernames:
                await self.highrise.send_whisper(user.id, f"{args[0][1:]} is not in the room.")
                return

            position_name = " ".join(args[1:])

            # Determine the destination based on the position name
            if position_name.lower() == 'floor 1':
                dest = self.floor1_position
                restricted = False  # Set to False for predefined floors
            elif position_name.lower() == 'floor 2':
                dest = self.floor2_position
                restricted = False  # Set to False for predefined floors
            elif position_name.lower() == 'floor 3':
                dest = self.floor3_position
                restricted = False  # Set to False for predefined floors
            else:
                # Load the position based on the name
                saved_position, restricted = self.load_position(position_name)  # Assuming you have a method to load positions

                if saved_position:
                    dest = saved_position
                else:
                    await self.highrise.send_whisper(user.id, f"Position '{position_name}' does not exist.")
                    return

            user_id = next(
                (u.id for u in users if u.username.lower() == args[0][1:].lower()),
                None)
            if not user_id:
                await self.highrise.send_whisper(user.id, f"User {args[0][1:]} unavailable.")
                return


            await self.highrise.teleport(user_id, dest)  # Teleport the user to the destination
            await self.highrise.send_whisper(user.id, f"Teleported {args[0][1:]} to '{position_name}'.")


        if message.lower().startswith("-host"):
            await self.get_host_coordinates(user)

        elif message.lower().startswith("-heartall"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.send_heart_reaction(user)

        elif message.lower().startswith("-heart"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.send_heart_reaction_to_user(user, message)

        elif message.lower().startswith("-winkall"):
            await self.send_wink_reaction(user)

        elif message == "-floor 1" or message == "-f1":
            if self.floor_commands_enabled.get('f1', True):
                await self.highrise.teleport(user.id, self.floor1_position)
            else:
                await self.highrise.send_whisper(user.id, "Floor 1 command is currently disabled.")

        elif message == "-floor 2" or message == "-f2":
            if self.floor_commands_enabled.get('f2', True):
                await self.highrise.teleport(user.id, self.floor2_position)
            else:
                await self.highrise.send_whisper(user.id, "Floor 2 command is currently disabled.")

        elif message == "-floor 3" or message == "-f3":
            if self.floor_commands_enabled.get('f3', True):
                await self.highrise.teleport(user.id, self.floor3_position)
            else:
                await self.highrise.send_whisper(user.id, "Floor 3 command is currently disabled.")

        # Check for summon command
        elif message.lower().startswith("-summon"):
            has_access = (privilege_response.moderator or 
                         user.id == room_owner or 
                         user.id in self.vip_users or 
                         self.has_unlock(user.id, "summon"))

            if not has_access:
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you need VIP, moderator status, or unlock this command. Check '-getlvl' for progress!")
                return
            await self.summon_user(user, message)

        # Check for goto command
        elif message.lower().startswith("-goto"):
            # Normal users need unlock after 20 hours
            if not (privilege_response.moderator or user.id == room_owner or user.id in self.vip_users):
                if not self.has_unlock(user.id, "goto"):
                    total_time = self.user_data.get(user.id, {}).get("total_time", 0)
                    hours_spent = total_time / 3600
                    if hours_spent < 20:
                        await self.highrise.send_whisper(user.id, f"You need 20 hours in the room to unlock this command. Current: {hours_spent:.1f}h")
                        return
            await self.goto_user(user,message)

        # Check for come command
        elif message.lower().startswith("-come"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.come(user)



        # Check for loop emote command
        elif message.lower().startswith("-loop"):
            parts = message.split(" ")
            if len(parts) == 3:  # -loop <username> <emote>
                if not (privilege_response.moderator or user.id == room_owner):
                    await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                    return
                await self.loop_emote_for_user(user, message)
            else:  # Original -loop <emote> command
                # Normal users need unlock after 30 hours
                if not (privilege_response.moderator or user.id == room_owner or user.id in self.vip_users):
                    if not self.has_unlock(user.id, "loop"):
                        total_time = self.user_data.get(user.id, {}).get("total_time", 0)
                        hours_spent = total_time / 3600
                        if hours_spent < 30:
                            await self.highrise.send_whisper(user.id, f"You need 30 hours in the room to unlock this command. Current: {hours_spent:.1f}h")
                            return
                await self.loop_emote(user, message)

        elif message.lower().startswith("-give"):
            await self.give_role(user, message)

        # Emote command - Available for ALL users
        elif message.lower().startswith("-send"):
            await self.perform_emote(user, message)


        elif message.lower().startswith("-swap"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.swap_position(user, message)

        elif message.lower().startswith("-tele list"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            positions = [f.stem.lower() for f in self.positions_folder.glob("*.json")]
            if positions:
                await self.highrise.send_whisper(user.id, "Saved positions: " + ", ".join(positions))
            else:
                await self.highrise.send_whisper(user.id, "No positions saved.")


        # Check for the roles command
        elif message.lower() == "list":
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.show_roles(user,message)
        elif message.lower().startswith("-set"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.set_position_command(user)  # Call the set position command

        elif message.lower().endswith(" all") and message.startswith("-"):
            emote_name_or_number = message[1:-4].strip()  # Extract the emote name or number (removing " all")
            emote_id = None

            # Check if the emote_name_or_number is a number
            if emote_name_or_number.isdigit():
                emote_key = emote_name_or_number  # Use the numeric string directly as the key
                if emote_key in emote_list:  # Check if the key exists in emote_list
                    emote_id = emote_list[emote_key]["id"]  # Get the emote ID
                else:
                    await self.highrise.send_whisper(user.id, "Emote number out of range.")
                    return
            else:
                # Find the emote ID based on name
                for emote_name, emote_data in emote_list.items():
                    if emote_name.lower() == emote_name_or_number.lower():
                        emote_id = emote_data["id"]
                        break

            if emote_id:
                # Check if the user has permission (e.g., is a moderator)
                if not (privilege_response.moderator or user.id == room_owner):
                    await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                    return
                # Get all users in the room
                room_users = await self.highrise.get_room_users()
                for room_user, _ in room_users.content:
                    await self.highrise.send_emote(emote_id, room_user.id)  # Send the emote to each user
                await self.highrise.send_whisper(user.id, f"Sent '{emote_name_or_number}' to all users.")
            else:
                await self.highrise.send_whisper(user.id, "Emote not found.")
            return  # Exit after processing the command


        if message.startswith("-kick"):
            # Check if the user is authorized to use the kick command
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return

            # Separate message into parts
            parts = message.split()

            # Check if message is valid "kick @username"
            if len(parts) != 2:
                await self.highrise.send_whisper(user.id, "Invalid kick command format. Use: kick @username")
                return

            # Extract username from the message
            username = parts[1][1:] if parts[1].startswith("@") else parts[1]

            # Check if user is in the room
            room_users = (await self.highrise.get_room_users()).content
            user_id = None  # Initialize user_id to None
            for room_user, pos in room_users:
                if room_user.username.lower() == username.lower():
                    user_id = room_user.id
                    break

            if user_id is None:  # Check if user_id was found
                await self.highrise.send_whisper(user.id, "User not found, please specify a valid user.")
                return

            # Kick user
            try:
                await self.highrise.moderate_room(user_id, "kick")
                # Send message to chat
                await self.highrise.send_whisper(user.id, f"@{username} has been kicked from the room.")
            except Exception as e:
                await self.highrise.send_whisper(user.id, f"Error kicking user: {str(e)}")

        if message.lower() == "-inviteall":
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return

            # Get current room users and update their profiles
            room_users = await self.highrise.get_room_users()
            total_users = len(room_users.content)

            # Update user profiles with current room users
            profiles_updated = 0
            for room_user, _ in room_users.content:
                # Skip bot itself
                if room_user.id == self.session_metadata.user_id:
                    continue

                # Create or update user profile
                if room_user.id not in self.user_profiles:
                    self.user_profiles[room_user.id] = {
                        "username": room_user.username,
                        "last_seen": datetime.now(timezone.utc).timestamp(),
                        "invited": False
                    }
                    profiles_updated += 1
                else:
                    # Update last seen
                    self.user_profiles[room_user.id]["username"] = room_user.username
                    self.user_profiles[room_user.id]["last_seen"] = datetime.now(timezone.utc).timestamp()

            # Save updated profiles
            if profiles_updated > 0:
                self.save_user_profiles()
                logger.info(f"Updated {profiles_updated} new user profiles")

            # Load conversations and send invites
            conversations = self.load_conversations()
            total_conversations = len(conversations)
            total_joined = sum(1 for conv in conversations.values() if isinstance(conv, dict) and conv.get('joined', False))
            total_unjoined = total_conversations - total_joined

            start_message = (
                "📨 Starting invitation process!\n"
                f"👥 Current room users: {total_users}\n"
                f"✅ Joined conversations: {total_joined}\n"
                f"⏳ Unjoined conversations: {total_unjoined}\n"
                f"📊 Total conversations: {total_conversations}\n"
                f"🔄 Profiles updated: {profiles_updated}"
            )
            await self.highrise.send_whisper(user.id, start_message)

            invites_sent = 0
            failed_invites = 0

            for conversation_id, conv_data in conversations.items():
                await asyncio.sleep(1)
                try:
                    logger.info(f"Sending invite to conversation ID: {conversation_id}")
                    await self.highrise.send_message(
                        conversation_id, 
                        f"Don't you want to come hang with me? Let's have a good time together. "
                        f"Come join {self.room_invite_link} and have a good time with us 😎\n\n"
                        f"🌟 NEW: Tip 100g to get VIP access for 30 days!\n"
                        f"💫 Try our new Emotion Echo feature!"
                    )
                    await self.highrise.send_message(conversation_id, content="", message_type="invite", room_id=self.room_id)

                    # Mark as invited in profiles if we have user_id from conversation
                    # This helps track who we've invited
                    invites_sent += 1

                except Exception as e:
                    logger.error(f"Failed to send invite to {conversation_id}: {str(e)}")
                    failed_invites += 1

            # Send final summary
            summary = (
                f"📨 Invite process completed!\n"
                f"✅ Invites sent: {invites_sent}\n"
                f"❌ Failed: {failed_invites}\n"
                f"💾 User profiles saved"
            )
            await self.highrise.send_whisper(user.id, summary)

        if message.lower().startswith("-emotelist"):
            # Reload emote list to get latest updates
            current_emotes = load_emote_list()

            # Generate dynamic emote list from current emotes.json
            emote_lines = ['Emote list:']

            # Get all numeric entries and sort them
            numeric_emotes = {}
            name_emotes = {}

            for key, data in current_emotes.items():
                if key.isdigit():
                    numeric_emotes[int(key)] = data
                else:
                    name_emotes[key] = data

            # Sort numeric emotes and add to list
            for num in sorted(numeric_emotes.keys()):
                # Find corresponding name for this emote
                emote_id = numeric_emotes[num]["id"]
                emote_name = None
                for name, data in name_emotes.items():
                    if data["id"] == emote_id:
                        emote_name = name
                        break

                if emote_name:
                    emote_lines.append(f'{num}. {emote_name.title()}')
                else:
                    emote_lines.append(f'{num}. Unknown Emote')

            # Split into smaller chunks to avoid message length limit
            chunk_size = 10  # Reduced chunk size
            chunks = [emote_lines[i:i + chunk_size] for i in range(0, len(emote_lines), chunk_size)]

            # Send each chunk as a separate whisper with delay
            for i, chunk in enumerate(chunks):
                chunk_text = '\n'.join(chunk)
                # Ensure message isn't too long (max ~500 chars per message)
                if len(chunk_text) > 500:
                    # Further split if still too long
                    mini_chunks = [chunk[j:j + 5] for j in range(0, len(chunk), 5)]
                    for mini_chunk in mini_chunks:
                        mini_text = '\n'.join(mini_chunk)
                        await self.highrise.send_whisper(user.id, mini_text)
                        await asyncio.sleep(0.5)  # Small delay between messages
                else:
                    await self.highrise.send_whisper(user.id, chunk_text)
                    await asyncio.sleep(0.5)  # Small delay between messages

        if message.lower().startswith("-tipall"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            parts = message.split(" ")
            if len(parts) != 2:
                await self.highrise.send_message(user.id, "Invalid command")
                return
            # Checks if the amount is valid
            try:
                amount = int(parts[1])
            except:
                await self.highrise.chat("Invalid amount")
                return
            # Checks if the bot has the amount
            wallet = await self.highrise.get_wallet()
            bot_amount = wallet.content[0].amount if wallet and wallet.content else 0

            if bot_amount < amount:
                await self.highrise.chat("Not enough funds")
                return
            # Get all users in the room
            room_users = await self.highrise.get_room_users()
            # Check if the bot has enough funds to tip all users the specified amount
            total_tip_amount = amount * len(room_users.content)
            if bot_amount < total_tip_amount:
                await self.highrise.chat("Not enough funds to tip everyone")
                return
            # Tip each user in the room the specified amount
            for room_user, pos in room_users.content:
                bars_dictionary = {
                    10000: "gold_bar_10k",
                    5000: "gold_bar_5000",
                    1000: "gold_bar_1k",
                    500: "gold_bar_500",
                    100: "gold_bar_100",
                    50: "gold_bar_50",
                    10: "gold_bar_10",
                    5: "gold_bar_5",
                    1: "gold_bar_1"
                }
                fees_dictionary = {
                    10000: 1000,
                    5000: 500,
                    1000: 100,
                    500: 50,
                    100: 10,
                    50: 5,
                    10: 1,
                    5: 1,
                    1: 1
                }
                # Convert the amount to a string of bars and calculate the fee
                tip = []
                remaining_amount = amount
                total = 0  # Initialize total here
                for bar in bars_dictionary:
                    if remaining_amount >= bar:
                        bar_amount = remaining_amount // bar
                        remaining_amount = remaining_amount % bar
                        for i in range(bar_amount):
                            tip.append(bars_dictionary[bar])
                            total += bar + fees_dictionary[bar]  # Accumulate total here
                if total > bot_amount:
                    await self.highrise.chat("Not enough funds")
                    return
                for bar in tip:
                    await self.highrise.tip_user(room_user.id, bar)
        elif message.startswith("-ban"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            parts = message.split()
            if len(parts) < 2:
                await self.highrise.chat(user.id, "Usage: -ban @username")
                return

            mention = parts[1]
            username_to_ban = mention.lstrip('@')  # Remove the '@' symbol from the mention
            response = await self.highrise.get_room_users()
            users = [content[0] for content in response.content]  # Extract the User objects
            user_ids = [user.id for user in users]  # Extract the user IDs

            if username_to_ban.lower() in [user.username.lower() for user in users]:
                user_index = [user.username.lower() for user in users].index(username_to_ban.lower())
                user_id_to_ban = user_ids[user_index]
                await self.highrise.moderate_room(user_id_to_ban, "ban", 3600)  # Ban for 1 hour
                await self.highrise.chat(f"Banned {mention} for 1 hour.")

            else:
                    await self.highrise.send_whisper(user.id, f"User {mention} is not in the room.")

        elif message.startswith("-mute"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            parts = message.split()
            if len(parts) < 2:
                await self.highrise.chat(user.id, "Usage: -mute @username")
                return

            mention = parts[1]
            username_to_mute = mention.lstrip('@')  # Remove the '@' symbol from the mention
            response = await self.highrise.get_room_users()
            users = [content[0] for content in response.content]  # Extract the User objects
            user_ids = [user.id for user in users]  # Extract the user IDs

            if username_to_mute.lower() in [user.username.lower() for user in users]:
                user_index = [user.username.lower() for user in users].index(username_to_mute.lower())
                user_id_to_mute = user_ids[user_index]
                await self.highrise.moderate_room(user_id_to_mute, "mute",3600)  # Mute for 1 hour
                await self.highrise.chat(f"Muted {mention} for 1 hour.")
            else:
                await self.highrise.send_whisper(user.id, f"User {mention} is not in the room.")

        elif message.startswith("-unmute"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            parts = message.split()
            if len(parts) < 2:
                await self.highrise.chat(user.id, "Usage: -unmute @username")
                return

            mention = parts[1]
            username_to_mute = mention.lstrip('@')  # Remove the '@' symbol from the mention
            response = await self.highrise.get_room_users()
            users = [content[0] for content in response.content]  # Extract the User objects
            user_ids = [user.id for user in users]  # Extract the user IDs

            if username_to_mute.lower() in [user.username.lower() for user in users]:
                user_index = [user.username.lower() for user in users].index(username_to_mute.lower())
                user_id_to_mute = user_ids[user_index]
                await self.highrise.moderate_room(user_id_to_mute, "mute",1)  # Mute for 1 hour
                await self.highrise.chat(f"{mention} Unmuted.")
            else:
                await self.highrise.send_whisper(user.id, f"User {mention} is not in the room.")

        elif message.startswith("-wallet"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            wallet = await self.highrise.get_wallet()
            for currency in wallet.content:
                if currency.type == 'gold':
                    gold = currency.amount
                    await self.highrise.send_whisper(user.id, f"I have {gold}g in my wallet.")
                    return
                await self.highrise.send_whisper(user.id, "No gold in wallet.")

        elif message.lower() == "-clear":
            has_access = (privilege_response.moderator or 
                         user.id == room_owner or 
                         user.id in self.vip_users or 
                         self.has_unlock(user.id, "clear"))

            if not has_access:
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you need VIP, moderator status, or unlock this command. Check '-getlvl' for progress!")
                return
            await self.clear_area(user)

        elif message.lower().startswith("-automod"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.handle_automod_command(user, message)

        elif message.lower().startswith("-shadow clone"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.handle_shadow_clone_command(user, message)

        elif message.lower().startswith("-reality glitch"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.handle_reality_glitch_command(user, message)

        elif message.lower().startswith("-dance party"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.start_dance_party(user)

        elif message.lower().startswith("-invisible mode"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.invisible_mode(user)

        elif message.lower().startswith("-announcement"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.special_announcement(user, message)

        elif message.lower().startswith("-updtf1"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.update_floor1_position(user)

        elif message.lower().startswith("-updtf2"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.update_floor2_position(user)

        elif message.lower().startswith("-updtf3"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.update_floor3_position(user)

        elif message.lower().startswith("-updatewelc"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.update_welcome_message(user, message)

        elif message.lower().startswith("-msgloop"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.update_message_loop_interval(user, message)

        elif message.lower().startswith("-updatevip"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.update_vip_announcement(user, message)

        elif message.lower().startswith("-viploop"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.update_vip_announcement_interval(user, message)

        # Add new command handler
        if message.lower().startswith("-time"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return

            try:
                # Parse the time argument (in days)
                parts = message.split()
                if len(parts) != 2:
                    await self.highrise.send_whisper(user.id, "Usage: -time <days>")
                    return

                min_age_days = int(parts[1])

                # Get all users in the room
                room_users = await self.highrise.get_room_users()
                removed_users = 0

                for room_user, _ in room_users.content:
                    if room_user.id == room_owner or room_user.id == self.session_metadata.user_id:
                        continue  # Skip room owner and bot

                    # Get user's account creation date from their ID
                    # Highrise IDs contain a timestamp in their first 8 characters
                    user_timestamp = int(room_user.id[:8], 16)
                    account_creation = datetime.fromtimestamp(user_timestamp)
                    account_age = (datetime.now() - account_creation).days

                    if account_age < min_age_days:
                        try:
                            await self.highrise.moderate_room(room_user.id, "kick")
                            removed_users += 1
                            await self.highrise.chat(f"@{room_user.username} was removed (account age: {account_age} days)")
                        except Exception as e:
                            logger.error(f"Failed to remove user {room_user.username}: {e}")

                await self.highrise.chat(f"Removed {removed_users} users with accounts younger than {min_age_days} days")

            except ValueError:
                await self.highrise.send_whisper(user.id, "Please provide a valid number of days")
            except Exception as e:
                logger.error(f"Error in account age check: {e}")
                await self.highrise.send_whisper(user.id, "An error occurred while checking account ages")

        elif message.startswith("-addemo"):
            # Only allow bot owner and creators to use this command
            authorized_users = ["Mr__Sad", "Shinigami_souls", "CHIEF._"]
            if user.username not in authorized_users:
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, only the bot owner and creators can use this command.")
                return

            # Extract the input from the message
            input_part = message[8:].strip()  # Remove "-addemo " and get the rest

            if not input_part:
                await self.highrise.send_whisper(user.id, "Usage: -addemo <emote_name> or -addemo <emote_link>")
                return

            # Extract emote ID from the input
            emote_id = None
            emote_name = None
            duration = 5.0
            search_by_name = False

            if "high.rs/item?id=" in input_part and "type=emote" in input_part:
                # Extract from URL like https://high.rs/item?id=emote-id&type=emote
                import re
                match = re.search(r'id=([^&]+)', input_part)
                if match:
                    emote_id = match.group(1)
                else:
                    await self.highrise.send_whisper(user.id, "Could not extract emote ID from high.rs link.")
                    return
            elif "highrise.game/emotes/" in input_part:
                # Extract from URL like https://highrise.game/emotes/emote-id
                emote_id = input_part.split("/")[-1]
            elif input_part.startswith("emote-") or input_part.startswith("dance-") or input_part.startswith("idle-"):
                # Direct emote ID
                emote_id = input_part
            else:
                # Search by emote name using WebAPI
                search_by_name = True
                search_name = input_part.lower().replace(" ", "")
                await self.highrise.send_whisper(user.id, f"🔍 Searching for emote '{input_part}' using WebAPI...")

                # Common emote name patterns to search
                search_patterns = [
                    f"emote-{search_name}",
                    f"dance-{search_name}",
                    f"idle-{search_name}",
                    f"emote-{search_name.replace('dance', '').replace('emote', '').replace('idle', '')}",
                    f"dance-{search_name.replace('dance', '').replace('emote', '').replace('idle', '')}",
                    f"idle-{search_name.replace('dance', '').replace('emote', '').replace('idle', '')}"
                ]

                # Try to find the emote by searching common patterns
                found_emote = None
                for pattern in search_patterns:
                    try:
                        await self.highrise.send_whisper(user.id, f"Trying pattern: {pattern}")
                        emote_data = await self.webapi.get_item(pattern)
                        if emote_data:
                            emote_id = pattern
                            found_emote = emote_data
                            await self.highrise.send_whisper(user.id, f"✅ Found emote with ID: {pattern}")
                            break
                    except Exception as e:
                        # Continue searching if this pattern doesn't work
                        continue

                if not found_emote:
                    await self.highrise.send_whisper(user.id, f"❌ Could not find emote '{input_part}' using WebAPI search patterns.")
                    await self.highrise.send_whisper(user.id, "💡 Try using the exact emote ID like 'emote-moonwalk' or 'dance-moonwalk'")
                    return

            # Try to get emote details from WebAPI
            try:
                # Use the correct WebAPI method to get emote information
                emote_data = await self.webapi.get_item(emote_id)
                duration = getattr(emote_data, 'duration', 5.0) if hasattr(emote_data, 'duration') else 5.0
                is_free = getattr(emote_data, 'rarity', 'common') == 'none' if hasattr(emote_data, 'rarity') else True

                # Try to get emote name from the API response
                if hasattr(emote_data, 'name') and emote_data.name:
                    emote_name = emote_data.name
                elif hasattr(emote_data, 'display_name') and emote_data.display_name:
                    emote_name = emote_data.display_name
                else:
                    # Fallback to formatted ID or user input
                    if search_by_name:
                        emote_name = input_part.title()
                    else:
                        emote_name = emote_id.replace("emote-", "").replace("dance-", "").replace("idle-", "").replace("-", " ").title()

                # Show WebAPI details
                await self.highrise.send_whisper(user.id, f"📋 WebAPI Name: {emote_name}")
                await self.highrise.send_whisper(user.id, f"⏱️ Duration: {duration}s")
                if hasattr(emote_data, 'rarity') and emote_data.rarity:
                    await self.highrise.send_whisper(user.id, f"✨ Rarity: {emote_data.rarity}")

            except Exception as e:
                # Fallback values if WebAPI fails
                duration = 5.0
                is_free = True
                if search_by_name:
                    emote_name = input_part.title()
                else:
                    emote_name = emote_id.replace("emote-", "").replace("dance-", "").replace("idle-", "").replace("-", " ").title()
                await self.highrise.send_whisper(user.id, f"⚠️ Using default values as emote details could not be fetched from API.")

            # Find the next available number
            with open('emotes.json', 'r') as f:
                current_emotes = json.load(f)

            # Check if this emote ID already exists
            for existing_key, existing_data in current_emotes.items():
                if existing_data.get("id") == emote_id:
                    await self.highrise.send_whisper(user.id, f"Emote with ID '{emote_id}' already exists as '{existing_key}'. Cannot add duplicate emotes.")
                    return

            # Check if emote name already exists
            if emote_name.lower() in current_emotes:
                await self.highrise.send_whisper(user.id, f"Emote name '{emote_name}' already exists. Cannot add duplicate emotes.")
                return

            # Find the highest number currently used
            max_number = 0  # Start from 0
            for key in current_emotes.keys():
                if key.isdigit():
                    max_number = max(max_number, int(key))

            next_number = str(max_number + 1)

            # Add the new emote with both name and number as keys
            new_emote_data = {
                "id": emote_id,
                "duration": duration,
                "is_free": is_free
            }

            current_emotes[emote_name.lower()] = new_emote_data
            current_emotes[next_number] = new_emote_data

            # Save the updated emotes
            with open('emotes.json', 'w') as f:
                json.dump(current_emotes, f, indent=4)

            # Reload the global emote_list
            emote_list = load_emote_list()

            await self.highrise.send_whisper(user.id, f"✅ Successfully added emote '{emote_name}' as #{next_number} with ID '{emote_id}'")

        elif message.startswith("-rememo"):
            # Only allow bot owner and creators to use this command
            authorized_users = ["Mr__Sad", "Shinigami_souls", "CHIEF._"]
            if user.username not in authorized_users:
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, only the bot owner and creators can use this command.")
                return

            # Extract the emote identifier from the message
            emote_identifier = message[8:].strip()  # Remove "-rememo " and get the rest

            if not emote_identifier:
                await self.highrise.send_whisper(user.id, "Usage: -rememo <emote_name_or_number>")
                return

            # Load current emotes
            emote_file = 'emotes.json'
            with open(emote_file, 'r') as f:
                current_emotes = json.load(f)

            # Find the emote to remove
            emote_to_remove = None
            keys_to_remove = []

            # Check if it's a number
            if emote_identifier.isdigit():
                if emote_identifier in current_emotes:
                    emote_to_remove = current_emotes[emote_identifier]
                    # Find all keys with the same emote ID
                    for key, data in current_emotes.items():
                        if data["id"] == emote_to_remove["id"]:
                            keys_to_remove.append(key)
                else:
                    await self.highrise.send_whisper(user.id, f"Emote number {emote_identifier} not found.")
                    return
            else:
                # Check if it's an emote name
                emote_key = emote_identifier.lower()
                if emote_key in current_emotes:
                    emote_to_remove = current_emotes[emote_key]
                    # Find all keys with the same emote ID
                    for key, data in current_emotes.items():
                        if data["id"] == emote_to_remove["id"]:
                            keys_to_remove.append(key)
                else:
                    await self.highrise.send_whisper(user.id, f"Emote '{emote_identifier}' not found.")
                    return

            # Remove all matching keys
            for key in keys_to_remove:
                del current_emotes[key]

            # Reorganize numbering after removal
            reorganized_emotes = {}
            numeric_entries = {}
            name_entries = {}

            # Separate numeric and name entries
            for key, data in current_emotes.items():
                if key.isdigit():
                    numeric_entries[int(key)] = data
                else:
                    name_entries[key] = data

            # Sort numeric entries and reassign consecutive numbers
            sorted_numbers = sorted(numeric_entries.keys())
            new_number = 1

            # Add name entries back as they are
            for name, data in name_entries.items():
                reorganized_emotes[name] = data

            # Reassign consecutive numbers starting from 1
            for old_number in sorted_numbers:
                data = numeric_entries[old_number]
                reorganized_emotes[str(new_number)] = data
                new_number += 1

            # Save the reorganized emotes
            with open(emote_file, 'w') as f:
                json.dump(reorganized_emotes, f, indent=4)

            # Reload the global emote_list
            emote_list = load_emote_list()

            await self.highrise.send_whisper(user.id, f"Successfully removed emote '{emote_identifier}' and reorganized the numbering. All emotes have been renumbered consecutively.")

        elif message.startswith("-updatenames"):
            # Only allow bot owner and creators to use this command
            authorized_users = ["Mr__Sad", "Shinigami_souls", "CHIEF._"]
            if user.username not in authorized_users:
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, only the bot owner and creators can use this command.")
                return

            await self.highrise.send_whisper(user.id, "🔄 Starting emote name updates using WebAPI...")

            try:
                # Load current emotes
                with open('emotes.json', 'r') as f:
                    current_emotes = json.load(f)

                updated_count = 0
                failed_count = 0

                # Create a mapping of emote IDs to their current names for tracking
                id_to_names = {}
                for key, data in current_emotes.items():
                    emote_id = data.get("id")
                    if emote_id:
                        if emote_id not in id_to_names:
                            id_to_names[emote_id] = []
                        id_to_names[emote_id].append(key)

                await self.highrise.send_whisper(user.id, f"📊 Found {len(id_to_names)} unique emote IDs to update...")

                # Process each unique emote ID
                for emote_id, keys in id_to_names.items():
                    try:
                        # Use WebAPI to get item details - search by emote ID
                        # Use get_items with limit and search by ID, or try get_item directly
                        found_item = None
                        try:
                            found_item = await self.webapi.get_item(emote_id)
                        except Exception as direct_error:
                            logger.debug(f"Direct item lookup failed for {emote_id}: {str(direct_error)}")

                        if found_item:
                            # Get the official name from the API
                            api_name = None
                            if hasattr(found_item, 'item_name') and found_item.item_name:
                                api_name = found_item.item_name
                            elif hasattr(found_item, 'name') and found_item.name:
                                api_name = found_item.name
                            elif hasattr(found_item, 'display_name') and found_item.display_name:
                                api_name = found_item.display_name
                            elif hasattr(found_item, 'id') and found_item.id:
                                # Fallback to formatted ID name
                                api_name = found_item.id.replace("emote-", "").replace("dance-", "").replace("idle-", "").replace("-", " ").title()

                            if api_name and api_name.strip():
                                # Clean up the API name
                                clean_name = api_name.lower().strip()

                                # Update the name entries (skip numeric entries)
                                for key in keys:
                                    if not key.isdigit() and key != clean_name:
                                        # Remove old name entry
                                        old_data = current_emotes.pop(key, None)
                                        if old_data:
                                            # Add new name entry
                                            current_emotes[clean_name] = old_data
                                            updated_count += 1
                                            logger.info(f"Updated emote name: {key} -> {clean_name}")
                                            break  # Only update one name entry per emote ID
                            else:
                                failed_count += 1
                                logger.warning(f"No valid name found for emote {emote_id}")
                        else:
                            failed_count += 1
                            # This is likely an invalid/removed emote ID
                            logger.warning(f"Emote {emote_id} not found in API - may be removed/invalid")

                    except Exception as e:
                        error_msg = str(e)
                        failed_count += 1

                        if "Too many requests" in error_msg or "rate limit" in error_msg.lower():
                            logger.warning(f"Rate limited on emote {emote_id}, will skip and continue")
                            await asyncio.sleep(10)  # Extra delay after rate limit hit
                        else:
                            logger.error(f"Failed to update emote {emote_id}: {error_msg}")
                        continue

                    # Delay to avoid rate limiting
                    await asyncio.sleep(3.0)  # 3 second delay between API calls


                # Save the updated emotes
                with open('emotes.json', 'w') as f:
                    json.dump(current_emotes, f, indent=4)

                # Reload the global emote_list
                emote_list = load_emote_list()

                # Send completion message
                await self.highrise.send_whisper(user.id, f"✅ Emote name update completed!")
                await self.highrise.send_whisper(user.id, f"📈 Updated: {updated_count} emotes")
                await self.highrise.send_whisper(user.id, f"❌ Failed: {failed_count} emotes")
                await self.highrise.chat(f"🔄 Emote database updated! {updated_count} names refreshed from API.")

            except Exception as e:
                error_msg = str(e)
                logger.error(f"Error in updatenames command: {error_msg}")
                await self.highrise.send_whisper(user.id, f"❌ Error updating emote names: {error_msg}")

                # Try to provide helpful error context
                if "rate limit" in error_msg.lower():
                    await self.highrise.send_whisper(user.id, "⚠️ Hit API rate limit. Try again in a few minutes.")
                elif "connection" in error_msg.lower():
                    await self.highrise.send_whisper(user.id, "⚠️ Connection issue. Check your internet and try again.")
                elif "permission" in error_msg.lower():
                    await self.highrise.send_whisper(user.id, "⚠️ Permission denied. Bot may need additional privileges.")

        elif message.startswith("-bot"):
            # Check authorization
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return

            # Extract emote name/number from the message
            emote_identifier = message[5:].strip()  # Remove "-bot " and get the rest

            if not emote_identifier:
                # Provide help message
                total_emotes = len(self.bot_emote_list) if self.bot_emote_list else 0
                help_msg = f"Usage: -bot <emote_name/number> or -bot all or -bot stop\n"
                help_msg += f"Total bot emotes: {total_emotes}\n"
                help_msg += f"Examples: -bot dance, -bot all"
                await self.highrise.send_whisper(user.id, help_msg)
                return

            # Handle stop command
            if emote_identifier.lower() == "stop":
                if hasattr(self, 'bot_emote_task') and self.bot_emote_task and not self.bot_emote_task.done():
                    self.bot_emote_task.cancel()
                    self.bot_emote_task = None
                    await self.highrise.send_whisper(user.id, "✅ Bot emote loop stopped.")
                    await self.highrise.chat("🤖 Bot stopped dancing!")
                else:
                    await self.highrise.send_whisper(user.id, "ℹ️ Bot is not currently running any emote loop.")
                return

            # Handle "all" command for random emotes from bot_emote_list
            if emote_identifier.lower() == "all":
                # Stop any existing bot emote task
                if hasattr(self, 'bot_emote_task') and self.bot_emote_task and not self.bot_emote_task.done():
                    self.bot_emote_task.cancel()
                    self.bot_emote_task = None

                # Start random emote loop using bot emotes
                async def start_bot_emote_loop():
                    await self.highrise.send_whisper(user.id, "🤖 Bot started random emote loop! Type '-bot stop' to stop.")
                    await self.highrise.chat("🤖 Bot is now performing random emotes continuously!")

                    consecutive_failures = 0
                    max_failures = 10

                    while True:
                        try:
                            # Get a random emote from bot_emote_list
                            if not self.bot_emote_list:
                                await self.highrise.send_whisper(user.id, "❌ No bot emotes available!")
                                break

                            # Get ALL unique emote IDs from bot_emote_list
                            unique_emotes = {}
                            for key, value in self.bot_emote_list.items():
                                emote_id = value["id"]
                                if emote_id not in unique_emotes:
                                    unique_emotes[emote_id] = {"key": key, "data": value}

                            if not unique_emotes:
                                await self.highrise.send_whisper(user.id, "❌ No emotes available!")
                                break

                            # Pick a random unique emote
                            emote_id = random.choice(list(unique_emotes.keys()))
                            emote_data = unique_emotes[emote_id]["data"]
                            duration = emote_data.get("duration", 5.0)

                            # Send emote to bot using correct syntax
                            await self.highrise.send_emote(emote_id, self.session_metadata.user_id)
                            consecutive_failures = 0  # Reset failure counter on success

                            # Wait for emote duration before next loop
                            await asyncio.sleep(duration)

                        except asyncio.CancelledError:
                            await self.highrise.chat("🤖 Bot stopped the random emote loop!")
                            break
                        except Exception as e:
                            error_msg = str(e)
                            consecutive_failures += 1

                            logger.debug(f"Error in bot emote loop: {error_msg}")
                            await asyncio.sleep(1)

                            # If too many failures, stop the loop
                            if consecutive_failures >= max_failures:
                                await self.highrise.send_whisper(user.id, f"❌ Too many errors. Stopping bot loop.")
                                break
                            continue

                self.bot_emote_task = asyncio.create_task(start_bot_emote_loop())
                return

            # Handle specific emote by name from bot_emote_list
            try:
                emote_id = None
                emote_duration = 5.0
                found_emote_name = None

                # Search by name in bot_emote_list
                if emote_identifier.lower() in self.bot_emote_list:
                    emote_info = self.bot_emote_list[emote_identifier.lower()]
                    emote_id = emote_info["id"]
                    emote_duration = emote_info.get("duration", 5.0)
                    found_emote_name = emote_identifier.title()
                else:
                    # Try partial matching
                    for name, data in self.bot_emote_list.items():
                        if emote_identifier.lower() in name.lower():
                            emote_id = data["id"]
                            emote_duration = data.get("duration", 5.0)
                            found_emote_name = name.title()
                            break

                if not emote_id:
                    available = ', '.join(list(self.bot_emote_list.keys())[:10])
                    await self.highrise.send_whisper(user.id, f"Emote '{emote_identifier}' not found. Available: {available}...")
                    return

                # Stop any existing bot emote task
                if hasattr(self, 'bot_emote_task') and self.bot_emote_task and not self.bot_emote_task.done():
                    self.bot_emote_task.cancel()

                # Start single emote continuous loop
                async def single_emote_loop():
                    display_name = found_emote_name if found_emote_name else emote_identifier

                    await self.highrise.send_whisper(user.id, f"🤖 Bot looping '{display_name}' (Duration: {emote_duration}s). Type '-bot stop' to stop.")
                    await self.highrise.chat(f"🤖 Bot performing: {display_name}")

                    while True:
                        try:
                            await self.highrise.send_emote(emote_id, self.session_metadata.user_id)
                            await asyncio.sleep(emote_duration)
                        except asyncio.CancelledError:
                            await self.highrise.chat(f"🤖 Bot stopped performing: {display_name}")
                            break
                        except Exception as e:
                            logger.error(f"Error in emote loop: {str(e)}")
                            await asyncio.sleep(3)

                self.bot_emote_task = asyncio.create_task(single_emote_loop())

            except Exception as e:
                logger.error(f"Error in -bot command: {str(e)}")
                await self.highrise.send_whisper(user.id, f"Failed to start emote loop: {str(e)}")

        elif message.lower().startswith("-flash"):
            # Allow all users to use basic flash commands, but restrict admin commands
            if len(message.split()) > 1:
                command = message.split()[1].lower()
                if command in ["stop", "list"] and not (privilege_response.moderator or user.id == room_owner):
                    await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                    return
            await self.handle_flash_command(user, message)



        elif message.lower().startswith("-test"):
            await self.highrise.send_whisper(user.id, f"✅ Bot is working! Your changes are applied, @{user.username}")
            await self.highrise.chat(f"🤖 Test command executed by @{user.username} - Bot is running updated code!")

        elif message.lower().startswith("-stuck"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.freeze_user(user, message)

        elif message.lower().startswith("-leave"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            await self.unfreeze_user(user, message)

        elif message.lower().startswith("-match"):
            await self.match_emote(user, message)

        # --- Add VIP Command ---
        if message.lower().startswith("-addvip"):
            if not (privilege_response.moderator or user.id == room_owner):
                await self.highrise.send_whisper(user.id, f"Sorry {user.username}, you are not authorized to use this command.")
                return
            parts = message.split()
            if len(parts) < 2:
                await self.highrise.send_whisper(user.id, "Usage: -addvip @username")
                return
            target_username = parts[1].lstrip('@')
            room_users = (await self.highrise.get_room_users()).content
            target_user_id = None
            for room_user, _ in room_users:
                if room_user.username.lower() == target_username.lower():
                    target_user_id = room_user.id
                    break
            if not target_user_id:
                await self.highrise.send_whisper(user.id, f"User @{target_username} not found in the room.")
                return
            self.vip_users.add(target_user_id)
            self.save_vip_users()
            await self.highrise.send_whisper(user.id, f"@{target_username} has been added as a VIP! 🌟")
            return

        # --- Add Emote Command (for emotes (1).json) ---
        if message.startswith("-addemo"):
            await self.add_emote(user, message)
            return
        # --- Remove Emote Command (for emotes (1).json) ---
        if message.startswith("-rememo"):
            await self.remove_emote(user, message)
            return

        # Direct emote commands (e.g., "smooch @username" or "1 @username") - Available for ALL users, regular emotes only
        elif "@" in message and not message.startswith("-"):
            # Check if the first word is a valid emote name or number
            first_word = message.split()[0].lower()

            # Only check in emote_list (NOT bot_emote_list for direct commands)
            # Support both emote names and numbers
            if first_word in emote_list or first_word.isdigit() and first_word in emote_list:
                # Allow all users to use this command
                await self.perform_emote(user, message)

    async def come(self, user: User) -> None:

        # Get the user's current position
        response = await self.highrise.get_room_users()
        your_pos = None
        for content in response.content:
            if content[0].id == user.id:
                your_pos = content[1]  # Assuming content[1] is the user's position
                break

        if not your_pos:
            await self.highrise.send_whisper(user.id,
                "Invalid command, please specify a valid username.")
            return

        await self.highrise.send_whisper(user.id, "AA rha hu bhai")
        await self.highrise.walk_to(your_pos)

    async def summon_user(self, user: User, message: str) -> None:

        parts = message.split(" ")
        if len(parts) < 2:
            await self.highrise.send_whisper(user.id, "Usage: -summon <@username>")
            return

        target_username = parts[1][1:]  # Remove the '@' from the username

        # Get the current position of the summoner
        summoner_position = await self.get_user_position(user)

        if not summoner_position:
            await self.highrise.send_whisper(user.id, "Could not retrieve your coordinates.")
            return

        # Find the target user in the room
        room_users = await self.highrise.get_room_users()
        target_user = None
        for room_user, position in room_users.content:
            if room_user.username.lower() == target_username.lower():
                target_user = room_user
                break

        if target_user:
            try:
                await self.highrise.teleport(target_user.id, summoner_position)
                await self.highrise.send_whisper(user.id, f"{target_username} has been summoned to your location.")
            except Exception as e:
                print("Error during summoning:", e)
                await self.highrise.send_whisper(user.id, "An error occurred while trying to summon the user.")
        else:
            await self.highrise.send_whisper(user.id, f"User @{target_username} not found in the room.")

    async def goto_user(self, user: User, message: str) -> None:
        """Teleport the summoner to the specified user's location."""
        parts = message.split(" ")
        if len(parts) < 2:
            await self.highrise.send_whisper(user.id, "Usage: -goto <@username>")
            return

        target_username = parts[1][1:]  # Remove the '@' from the username

        # Find the target user in the room
        room_users = await self.highrise.get_room_users()
        target_user = None
        for room_user, position in room_users.content:
            if room_user.username.lower() == target_username.lower():
                target_user = room_user
                break

        if target_user:
            try:
                target_position = await self.get_user_position(target_user)
                await self.highrise.teleport(user.id, target_position)
                await self.highrise.send_whisper(user.id, f"You have been teleported to @{target_username}'s location.")
            except Exception as e:
                print("Error during goto:", e)
                await self.highrise.send_whisper(user.id, "An error occurred while trying to go to the user.")
        else:
            await self.highrise.send_whisper(user.id, f"User @{target_username} not found in the room.")

    async def get_user_position(self, user: User) -> Position:
        """Get the current position of a user."""
        room_users = await self.highrise.get_room_users()
        for room_user, position in room_users.content:
            if room_user.id == user.id:
                return position  # Return the Position object
        return None  # Return None if the user is not found

    async def loop_emote_for_user(self, user: User, message: str) -> None:
        """Start looping an emote for a specific user (moderator command)."""
        parts = message.split(" ")
        if len(parts) < 3:
            await self.highrise.send_whisper(user.id, "Usage: -loop <@username> <emote name>")
            return

        target_username = parts[1][1:] if parts[1].startswith("@") else parts[1]
        emote_name = " ".join(parts[2:])

        # Find the target user in the room
        room_users = await self.highrise.get_room_users()
        target_user = None
        for room_user, _ in room_users.content:
            if room_user.username.lower() == target_username.lower():
                target_user = room_user
                break

        if not target_user:
            await self.highrise.send_whisper(user.id, f"User @{target_username} not found in the room.")
            return

        # Find the emote info based on the name or number
        emote_info = None
        found_emote_name = None
        # Check if it's a number
        if emote_name.isdigit():
            if emote_name in emote_list:
                emote_info = emote_list[emote_name]
                found_emote_name = emote_name
                # Find the name for this emote
                for name, data in emote_list.items():
                    if not name.isdigit() and data["id"] == emote_info["id"]:
                        found_emote_name = f"{emote_name}. {name.title()}"
                        break
        else:
            # Check if it's an emote name
            emote_key = emote_name.lower()
            if emote_key in emote_list:
                emote_info = emote_list[emote_key]
                found_emote_name = emote_key.title()
                # Find the number for this emote
                for num, data in emote_list.items():
                    if num.isdigit() and data["id"] == emote_info["id"]:
                        found_emote_name = f"{num}. {emote_key.title()}"
                        break
            else:
                # Try partial matching
                for name, data in emote_list.items():
                    if not name.isdigit() and emote_name.lower() in name.lower():
                        emote_info = data
                        found_emote_name = name.title()
                        # Find the number for this emote
                        for num, data_num in emote_list.items():
                            if num.isdigit() and data_num["id"] == emote_info["id"]:
                                found_emote_name = f"{num}. {name.title()}"
                                break
                        break

        if emote_info is None:
            await self.highrise.send_whisper(user.id, f"Emote '{emote_name}' not found.")
            return

        emote_id = emote_info["id"]
        duration = emote_info["duration"]

        # If the target user is already looping an emote, cancel the existing task
        if target_user.id in self.looping_tasks:
            await self.stop_loop(target_user)  # Call the stop loop method for the target user

        # Create a new task for the emote loop
        async def emote_loop():
            await self.highrise.send_whisper(user.id, f"Started looping '{found_emote_name}' for @{target_username}.")
            await self.highrise.send_whisper(target_user.id, f"@{user.username} started looping '{found_emote_name}' for you. Type 'stop' to stop the loop.")

            while target_user.id in self.looping_tasks:
                try:
                    await self.highrise.send_emote(emote_id, target_user.id)
                    await asyncio.sleep(duration)
                except Exception as e:
                    print(f"Error sending emote to {target_username}: {e}")
                    break

        self.looping_tasks[target_user.id] = asyncio.create_task(emote_loop())

    async def loop_emote(self, user: User, message: str) -> None:
        parts = message.split(" ")
        if len(parts) < 2:
            await self.highrise.send_whisper(user.id, "Usage: -loop <emote name> or -loop stop")
            return

        emote_name = " ".join(parts[1:])

        # If the user wants to stop the loop
        if emote_name.lower() == "stop":
            await self.stop_loop(user)  # Call the stop loop method
            return

        # Find the emote info based on the name
        emote_info = None
        found_emote_name = None
        # Check if it's a number
        if emote_name.isdigit():
            if emote_name in emote_list:
                emote_info = emote_list[emote_name]
                found_emote_name = emote_name
                # Find the name for this emote
                for name, data in emote_list.items():
                    if not name.isdigit() and data["id"] == emote_info["id"]:
                        found_emote_name = f"{emote_name}. {name.title()}"
                        break
        else:
            # Check if it's an emote name
            emote_key = emote_name.lower()
            if emote_key in emote_list:
                emote_info = emote_list[emote_key]
                found_emote_name = emote_key.title()
                # Find the number for this emote
                for num, data in emote_list.items():
                    if num.isdigit() and data["id"] == emote_info["id"]:
                        found_emote_name = f"{num}. {emote_key.title()}"
                        break
            else:
                # Try partial matching
                for name, data in emote_list.items():
                    if not name.isdigit() and emote_name.lower() in name.lower():
                        emote_info = data
                        found_emote_name = name.title()
                        # Find the number for this emote
                        for num, data_num in emote_list.items():
                            if num.isdigit() and data_num["id"] == emote_info["id"]:
                                found_emote_name = f"{num}. {name.title()}"
                                break
                        break

        if emote_info is None:
            await self.highrise.send_whisper(user.id, f"Emote '{emote_name}' not found.")
            return

        emote_id = emote_info["id"]
        duration = emote_info["duration"]

        # If the user is already looping an emote, cancel the existing task
        if user.id in self.looping_tasks:
            await self.stop_loop(user)  # Call the stop loop method

        # Create a new task for the new emote loop
        async def emote_loop():
            await self.highrise.send_whisper(user.id, f"Now looping {found_emote_name}.")  # Inform the user
            while user.id in self.looping_tasks:
                try:
                    await self.highrise.send_emote(emote_id, user.id)
                    await asyncio.sleep(duration)  # Use the duration from the emote info
                except Exception as e:
                    print(f"Error sending emote: {e}")
                    break

        self.looping_tasks[user.id] = asyncio.create_task(emote_loop())


    async def stop_loop(self, user: User) -> None:
            """Stops the looping task for the user."""
            if user.id not in self.looping_tasks:
                await self.highrise.send_whisper(user.id,
                    f"You are not currently looping any emotes, @{user.username}.")
                return

            print(f"Stopping loop for user: {user.username}")  # Debugging line
            self.looping_tasks[user.id].cancel()
            del self.looping_tasks[user.id]
            await self.highrise.send_whisper(user.id, "Stopping the loop.")



    async def perform_emote(self, user: User, message: str) -> None:
        """Performs an emote on a specified user."""
        # Split message into parts
        parts = message.split(" ")
        if len(parts) < 2:
            await self.highrise.send_whisper(user.id, "Usage: -send <emote_name/number> @username OR <emote_name/number> @username")
            return

        # Check if this is a -send command or direct emote command
        if message.startswith("-send"):
            command = parts[0]  # -send
            message_without_command = message[len(command):].strip()  # Remove command and get rest of message
        else:
            # Direct emote command (e.g., "smooch @username" or "1 @username")
            message_without_command = message

        # Find the last @ mention in the message
        at_index = message_without_command.rfind('@')
        if at_index == -1:
            await self.highrise.send_whisper(user.id, "Please specify a target user with @username")
            return

        # Split into emote name/number and username
        emote_identifier = message_without_command[:at_index].strip()
        target_username = message_without_command[at_index + 1:].strip()  # Remove @ symbol

        # Find the emote in emote_list - support both numbers and names
        emote_info = None
        emote_display_name = emote_identifier

        # Check if it's a number first
        if emote_identifier.isdigit():
            if emote_identifier in emote_list:
                emote_info = emote_list[emote_identifier]
                # Find the name for this emote number for display
                emote_id = emote_info["id"]
                for name, info in emote_list.items():
                    if not name.isdigit() and info["id"] == emote_id:
                        emote_display_name = name.title()
                        break
        else:
            # Search by name (case-insensitive)
            for name, info in emote_list.items():
                if name.lower() == emote_identifier.lower():
                    emote_info = info
                    emote_display_name = name.title()
                    break

        if emote_info is None:
            await self.highrise.send_whisper(user.id, f"Emote '{emote_identifier}' not found. Use number or name.")
            return

        # Get the target user's ID
        room_users = (await self.highrise.get_room_users()).content
        target_user_id = None
        for room_user, _ in room_users.content:
            if room_user.username.lower() == target_username.lower():
                target_user_id = room_user.id
                break

        if target_user_id is None:
            await self.highrise.send_whisper(user.id, f"User @{target_username} not found in the room.")
            return

        # Send the emote to the target user
        try:
            await self.highrise.send_emote(emote_info["id"], target_user_id)
            await self.highrise.send_whisper(user.id, f"Performed '{emote_display_name}' on @{target_username}!")
        except Exception as e:
            await self.highrise.send_whisper(user.id, f"Failed to send emote to @{target_username}: {str(e)}")









    async def on_message(self, user_id: str, conversation_id: str, is_new_conversation: bool) -> None:
        try:
            response = await self.highrise.get_messages(conversation_id)
            logger.info(f"Received messages: {response}")
            UserEmote_ids = self.load_UserEmote_ids()

            # Always add user to UserEmote_ids when they message, no hello requirement
            UserEmote_ids[user_id] = True 
            self.save_UserEmote_ids(UserEmote_ids) 

            conversations = self.load_conversations()

            if conversation_id not in conversations:
                conversations[conversation_id] = True
                self.save_conversations(conversations) 

            # Only send welcome message for new conversations
            if is_new_conversation:
                await self.highrise.send_message(conversation_id, "Your profile has been added successfully! You can now use all bot commands.")

        except Exception as e:
            logging.error(f"An error occurred in on_message: {e}")



        if isinstance(response, GetMessagesRequest.GetMessagesResponse):
            # Get the content of the latest message
            if response.messages and len(response.messages) > 0:
                message = response.messages[0].content
                logger.info(f"Received message from {user_id}: {message}")
            else:
                return  # No messages to process

            # Add user to profiles if not exists
            if user_id not in self.user_profiles:
                self.user_profiles[user_id] = {
                    "username": "Unknown",
                    "last_seen": datetime.now(timezone.utc).timestamp(),
                    "invited": False
                }
                self.save_user_profiles()

            # --- Buy VIP Command (in DM) ---
            if message.strip().lower() == "-buyvip":
                await self.highrise.send_message(
                    conversation_id,
                    "🌟 𝗩𝗜𝗣 𝗣𝗨𝗥𝗖𝗛𝗔𝗦𝗘 𝗣𝗥𝗢𝗖𝗘𝗦𝗦 🌟\n\n"
                    "To become a VIP member:\n"
                    "1️⃣ Tip the bot 100 gold bars\n"
                    "2️⃣ You can send the tip in parts or all at once\n"
                    "3️⃣ VIP will be activated automatically!\n\n"
                    "⏳ You have 1 minute to complete the tip.\n\n"
                    "💎 Send your 100g tip to the bot now to unlock VIP access for 30 days!"
                )
                
                # Wait for 1 minute for tip
                await asyncio.sleep(60)
                
                # Check if user has VIP now
                if user_id in self.vip_users:
                    await self.highrise.send_message(
                        conversation_id,
                        "✅ Thank you for your tip! Enjoy your VIP membership! 🎉"
                    )
                else:
                    await self.highrise.send_message(
                        conversation_id,
                        "⏰ Time's up! If you tipped but didn't receive VIP, the amount may have been incorrect.\n\n"
                        "💡 VIP requires exactly 100 gold bars.\n"
                        "Type '-buyvip' again to restart the process."
                    )
                return

            if message.lower().startswith("-emotelist") or message.lower().startswith("emotelist"):
                # Reload emote list to get latest updates
                current_emotes = load_emote_list()

                # Generate dynamic emote list from current emotes.json
                emote_lines = ['Emote list:']

                # Get all numeric entries and sort them
                numeric_emotes = {}
                name_emotes = {}

                for key, data in current_emotes.items():
                    if key.isdigit():
                        numeric_emotes[int(key)] = data
                    else:
                        name_emotes[key] = data

                # Sort numeric emotes and add to list
                for num in sorted(numeric_emotes.keys()):
                    # Find corresponding name for this emote
                    emote_id = numeric_emotes[num]["id"]
                    emote_name = None
                    for name, data in name_emotes.items():
                        if data["id"] == emote_id:
                            emote_name = name
                            break

                    if emote_name:
                        emote_lines.append(f'{num}. {emote_name.title()}')
                    else:
                        emote_lines.append(f'{num}. Unknown Emote')

                # Split into smaller chunks to avoid message length limit
                chunk_size = 10  # Reduced chunk size
                chunks = [emote_lines[i:i + chunk_size] for i in range(0, len(emote_lines), chunk_size)]

                # Send each chunk as a separate message with delay
                for i, chunk in enumerate(chunks):
                    chunk_text = '\n'.join(chunk)
                    # Ensure message isn't too long (max ~500 chars per message)
                    if len(chunk_text) > 500:
                        # Further split if still too long
                        mini_chunks = [chunk[j:j + 5] for j in range(0, len(chunk), 5)]
                        for mini_chunk in mini_chunks:
                            mini_text = '\n'.join(mini_chunk)
                            await self.highrise.send_message(conversation_id, mini_text)
                            await asyncio.sleep(0.5)  # Small delay between messages
                    else:
                        await self.highrise.send_message(conversation_id, chunk_text)
                        await asyncio.sleep(0.5)  # Small delay between messages









    async def start_welcome_loop(self) -> None:
        """Starts a loop that sends a welcome message to the room."""
        while True:
            await self.highrise.chat(self.welcome_message)
            await asyncio.sleep(self.welcome_loop_interval)

    async def restart_welcome_loop(self):
        """Restart the welcome loop with new settings."""
        if self.welcome_loop_task:
            self.welcome_loop_task.cancel()
        self.welcome_loop_task = asyncio.create_task(self.start_welcome_loop())

    async def start_vip_announcement_loop(self) -> None:
        """Starts a loop that sends VIP announcement to the room every 5 minutes."""
        while True:
            await asyncio.sleep(self.vip_announcement_interval)
            await self.highrise.chat(self.vip_announcement)

    async def restart_vip_announcement_loop(self):
        """Restart the VIP announcement loop with new settings."""
        if self.vip_announcement_task:
            self.vip_announcement_task.cancel()
        self.vip_announcement_task = asyncio.create_task(self.start_vip_announcement_loop())


    async def show_roles(self, user: User) -> None:

        # Prepare the roles message
        roles_message = "User Roles:\n"
        for username, role in self.user_roles.items():
            roles_message += f"@{username}: {role}\n"

        # Send the roles message to the authorized user
        await self.highrise.send_whisper(user.id, roles_message)
    async def get_host_coordinates(self, user: User) -> None:
        """Retrieve and send the host's and user's coordinates."""
        # Get the user's current position
        response = await self.highrise.get_room_users()
        user_position = None

        for content in response.content:
            if content[0].id == user.id:
                user_position = content[1]  # Assuming content[1] is the user's position
                break

        if user_position is None:
            await self.highrise.send_whisper(user.id, "Could not retrieve your position.")
            return

        logger.info(f"User Position: {user_position}")

        await self.highrise.send_whisper(user.id, f"Your Position: {user_position}")




    async def give_role(self, user: User, message: str) -> None:
        """Assigns a role to a user."""
        parts = message.split(" ")
        if len(parts) < 3:
            await self.highrise.chat("Usage: -give <role> <@username>")
            return

        role = parts[1].lower()
        target_username = parts[2][1:] if parts[2].startswith("@") else parts[2]

        # Validate the role
        if role not in self.roles.valid_roles:
            await self.highrise.chat(f"Invalid role '{role}'. Available roles: {', '.join(self.roles.valid_roles)}.")
            return

        # Assign the role using the Roles class
        result = self.roles.assign_role(target_username, role)
        self.user_roles[target_username] = role  # Save the assigned role
        await self.highrise.chat(result)

        # Save user roles to file
        self.save_user_roles()  # Save roles after assignment

    async def remove_role(self, user: User, message: str) -> None:
        """Removes a role from a user."""
        parts = message.split(" ")
        if len(parts) < 2:
            await self.highrise.send_whisper(user.id, "Usage: -remove <@username>")
            return

        target_username = parts[1][1:] if parts[1].startswith("@") else parts[1]

        # Check if the user is authorized to remove roles
        if user.username not in self.authorized_users:
            await self.highrise.send_whisper(user.id, "You do not have permission to use this command.")
            return

        # Remove the role from the user
        if target_username in self.user_roles:
            del self.user_roles[target_username]
            self.save_user_roles()  # Save changes to the user roles file
            await self.highrise.send_whisper(user.id, f"Role removed from @{target_username}.")
        else:
            await self.highrise.send_whisper(user.id, f"User @{target_username} does not have a role.")

    async def send_heart_reaction(self, user: User) -> None:
        """Sends a heart reaction to all users in the room if the user has the required role."""
        # Check if the user has a role


        # Get the list of users in the room
        room_users = await self.highrise.get_room_users()

        # Send heart reaction to each user
        for room_user, _ in room_users.content:
            try:
                await self.highrise.react("heart", room_user.id)  # Sending heart reaction
            except Exception as e:
                print(f"Failed to send heart reaction to {room_user.username}: {str(e)}")

        await self.highrise.send_whisper(user.id, "Sent heart reactions to all users!")

    async def send_heart_reaction_to_user(self, user: User, message: str) -> None:
        """Sends a specified number of heart reactions to a specific user."""
        parts = message.split(" ")
        if len(parts) < 3:
            await self.highrise.send_whisper(user.id, "Usage: -heart <@username> <number of hearts>")
            return

        target_username = parts[1][1:] if parts[1].startswith("@") else parts[1]  # Remove '@' if present
        try:
            number_of_hearts = int(parts[2])  # Convert the number of hearts to an integer
        except ValueError:
            await self.highrise.send_whisper(user.id, "Please provide a valid number of hearts (max 500).")
            return

        # Limit the number of hearts to 100
        if number_of_hearts > 500:
            number_of_hearts = 500

        # Find the target user in the room
        room_users = await self.highrise.get_room_users()
        target_user_id = None
        for room_user, _ in room_users.content:
            if room_user.username.lower() == target_username.lower():
                target_user_id = room_user.id
                break

        if target_user_id is None:
            await self.highrise.send_whisper(user.id, f"User @{target_username} not found in the room.")
            return

        # Send the specified number of heart reactions
        for _ in range(number_of_hearts):
            try:
                await self.highrise.react("heart", target_user_id)  # Sending heart reaction
            except Exception as e:
                await self.highrise.send_whisper(user.id, f"Failed to send heart reaction: {str(e)}")
                return

        await self.highrise.send_whisper(user.id, f"Sent {number_of_hearts} hearts to @{target_username}!")
    async def send_wink_reaction(self, user: User) -> None:
        """Sends a wink reaction to all users in the room if the user has the required role."""
        # Check if the user has a role

        # Get the list of users in the room
        room_users = await self.highrise.get_room_users()

        # Send heart reaction to each user
        for room_user, _ in room_users.content:
            try:
                await self.highrise.react("wink", room_user.id)  # Sending wink reaction
            except Exception as e:
                print(f"Failed to send wink reaction to {room_user.username}: {str(e)}")

        await self.highrise.send_whisper(user.id, "Sent wink reactions to all users!")

    async def freeze_user(self, user: User, message: str) -> None:
        """Freezes a user at their current position."""

        parts = message.split(" ")
        if len(parts) < 2:
            await self.highrise.send_whisper(user.id, "Usage: -stuck @username")
            return

        target_username = parts[1][1:]  # Remove '@' from the username

        # Find the target user in the room
        room_users = await self.highrise.get_room_users()
        target_user = None
        target_position = None  # Initialize target_position

        for room_user, position in room_users.content:
            if room_user.username.lower() == target_username.lower():
                target_user = room_user
                target_position = position  # Get the position from the room_users
                break

        if target_user:
                # Store the user's current position using their ID
                self.frozen_users[target_user.id] = {
                    "username": target_user.username,
                    "position": target_position  # Ensure this is a Position object
                }
                await self.highrise.send_whisper(user.id, f"User @{target_username} has been frozen at their current position.")
        else:
            await self.highrise.send_whisper(user.id, f"User @{target_username} not found in the room.")


    async def monitor_frozen_users(self):
        """Monitor frozen users and teleport them back if they move."""
        while True:
            await asyncio.sleep(1)  # Check every second
            for user_id, user_data in list(self.frozen_users.items()):
                current_position = await self.user_position(user_id)
                original_position = user_data["position"]  # This should be a Position object

                # Check if the current position is different from the original position
                if (current_position.x != original_position.x or 
                    current_position.y != original_position.y or 
                    current_position.z != original_position.z):  # Include z-coordinate
                    await self.highrise.teleport(user_id, original_position)  # Teleport back to original position

    async def user_position(self, user_id: str) -> Position:
        """Get the current position of a user by their ID."""
        room_users = await self.highrise.get_room_users()
        for room_user, position in room_users.content:
            if room_user.id == user_id:
                return position  # Return the Position object
        return None  # Return None if the user is not found

    async def unfreeze_user(self, user: User, message: str) -> None:
        """Unfreezes a user, allowing them to move freely."""

        parts = message.split(" ")
        if len(parts) < 2:
            await self.highrise.send_whisper(user.id, "Usage: -leave @username")
            return

        target_username = parts[1][1:]  # Remove '@' from the username

        # Check if the user is frozen
        target_user_id = None
        for user_id, data in self.frozen_users.items():
            if data["username"].lower() == target_username.lower():
                target_user_id = user_id
                break

        if target_user_id and target_user_id in self.frozen_users:
            del self.frozen_users[target_user_id]  # Remove the user from the frozen_users dictionary
            await self.highrise.send_whisper(user.id, f"User @{target_username} has been unfrozen.")
        else:
            await self.highrise.send_whisper(user.id, f"User @{target_username} is not frozen or not found.")
    async def set_position_command(self, user: User) -> None:
    # Get the user's current position and set it
        your_pos = await self.get_user_position(user)  # Use the new get_user_position method

        if not your_pos:
            await self.highrise.send_whisper(user.id, "Could not determine your position.")
            return

        self.set_position = your_pos  # Store the position
        self.save_user_data()  # Save the new position
        self.save_last_set_location()  # Save the last set location

    # Pass the Position object directly to the teleport method
        await self.highrise.teleport(self.session_metadata.user_id, dest=self.set_position)  # Pass the user ID and the Position object
        await self.highrise.send_whisper(user.id, f"Position set to ({your_pos.x}, {your_pos.y}, {your_pos.z}).")

    async def get_user_position(self, user: User) -> Position:
        room_users = await self.highrise.get_room_users()
        for room_user, position in room_users.content:
            if room_user.id == user.id:
                return position  # Return the Position object
        return None  # Return None if the user is not found

    async def clear_area(self, user: User) -> None:
        """Clear a 2-coordinate radius area around the user by pushing other users away."""
        try:
            # Get the user's current position
            user_position = await self.get_user_position(user)
            if not user_position:
                await self.highrise.send_whisper(user.id, "Could not determine your position.")
                return

            # Get all users in the room
            room_users = await self.highrise.get_room_users()
            pushed_users = 0

            for room_user, position in room_users.content:
                # Skip the command user and the bot
                if room_user.id == user.id or room_user.id == self.session_metadata.user_id:
                    continue

                # Calculate distance from the command user
                distance_x = abs(position.x - user_position.x)
                distance_z = abs(position.z - user_position.z)

                # Check if user is within 2-coordinate diameter (1 coordinate radius)
                if distance_x <= 2.0 and distance_z <= 2.0:
                    # Calculate push direction (away from the command user)
                    push_x = position.x - user_position.x
                    push_z = position.z - user_position.z

                    # Normalize and multiply by push distance (4 coordinates away)
                    push_distance = 4.0
                    if push_x == 0 and push_z == 0:
                        # If users are at exact same position, push in random direction
                        import random
                        push_x = random.choice([-1, 1]) * push_distance
                        push_z = random.choice([-1, 1]) * push_distance
                    else:
                        # Calculate magnitude for normalization
                        magnitude = (push_x**2 + push_z**2)**0.5
                        if magnitude > 0:
                            push_x = (push_x / magnitude) * push_distance
                            push_z = (push_z / magnitude) * push_distance
                        else:
                            push_x = push_distance
                            push_z = 0

                    # Calculate new position
                    new_x = user_position.x + push_x
                    new_z = user_position.z + push_z
                    new_y = position.y  # Keep the same Y coordinate

                    # Create new position and teleport user
                    new_position = Position(new_x, new_y, new_z)

                    try:
                        await self.highrise.teleport(room_user.id, new_position)
                        pushed_users += 1
                        await self.highrise.send_whisper(room_user.id, f"You were pushed away by @{user.username}'s clear command!")
                    except Exception as e:
                        logger.error(f"Failed to push user {room_user.username}: {str(e)}")

            if pushed_users > 0:
                await self.highrise.send_whisper(user.id, f"Cleared area! Pushed {pushed_users} users away from your position.")
                await self.highrise.chat(f"@{user.username} cleared the area and pushed {pushed_users} users away!")
            else:
                await self.highrise.send_whisper(user.id, "No users found within the 2-coordinate radius to clear.")

        except Exception as e:
            logger.error(f"Error in clear_area: {str(e)}")
            await self.highrise.send_whisper(user.id, "An error occurred while trying to clear the area.")

    async def handle_shadow_clone_command(self, user: User, message: str) -> None:
        """Handle shadow clone commands."""
        parts = message.split()

        if len(parts) == 2:  # Just "-shadow clone"
            if self.shadow_clone_active:
                await self.stop_shadow_clone()
                await self.highrise.send_whisper(user.id, "👻 Shadow Clone mode DEACTIVATED")
                await self.highrise.chat("👻 The shadows have disappeared...")
            else:
                await self.start_shadow_clone()
                await self.highrise.send_whisper(user.id, "👻 Shadow Clone mode ACTIVATED")
                await self.highrise.chat("👻 The bot is now shadowing everyone's movements...")
            return

        if len(parts) >= 3:
            command = parts[2].lower()

            if command == "on":
                if not self.shadow_clone_active:
                    await self.start_shadow_clone()
                    await self.highrise.send_whisper(user.id, "👻 Shadow Clone mode ACTIVATED")
                    await self.highrise.chat("👻 The bot is now shadowing everyone's movements...")
                else:
                    await self.highrise.send_whisper(user.id, "👻 Shadow Clone is already active!")

            elif command == "off":
                if self.shadow_clone_active:
                    await self.stop_shadow_clone()
                    await self.highrise.send_whisper(user.id, "👻 Shadow Clone mode DEACTIVATED")
                    await self.highrise.chat("👻 The shadows have disappeared...")
                else:
                    await self.highrise.send_whisper(user.id, "👻 Shadow Clone is not active!")

            elif command == "delay" and len(parts) >= 4:
                try:
                    new_delay = int(parts[3])
                    if 1 <= new_delay <= 10:
                        self.shadow_delay = new_delay
                        await self.highrise.send_whisper(user.id, f"👻 Shadow delay set to {new_delay} seconds")
                    else:
                        await self.highrise.send_whisper(user.id, "👻 Delay must be between 1-10 seconds")
                except ValueError:
                    await self.highrise.send_whisper(user.id, "👻 Please provide a valid delay time")

            else:
                await self.highrise.send_whisper(user.id, "👻 Shadow Clone Commands:\n-shadow clone (toggle)\n-shadow clone on/off\n-shadow clone delay <1-10>")

    async def start_shadow_clone(self) -> None:
        """Start the shadow clone tracking system."""
        if self.shadow_clone_active:
            return

        self.shadow_clone_active = True
        self.user_position_history = {}

        # Start the shadow clone monitoring task
        self.shadow_clone_task = asyncio.create_task(self.shadow_clone_monitor())

    async def stop_shadow_clone(self) -> None:
        """Stop the shadow clone tracking system."""
        if not self.shadow_clone_active:
            return

        self.shadow_clone_active = False

        if self.shadow_clone_task:
            self.shadow_clone_task.cancel()
            self.shadow_clone_task = None

        self.user_position_history = {}

    async def shadow_clone_monitor(self) -> None:
        """Monitor user movements and create shadow clone effect."""
        try:
            while self.shadow_clone_active:
                # Get current room users and their positions
                room_users = await self.highrise.get_room_users()
                current_time = asyncio.get_event_loop().time()

                # Track positions for all users (except the bot)
                for room_user, position in room_users.content:
                    if room_user.id == self.session_metadata.user_id:
                        continue  # Skip the bot itself

                    user_id = room_user.id

                    # Initialize position history for new users
                    if user_id not in self.user_position_history:
                        self.user_position_history[user_id] = []

                    # Add current position with timestamp
                    self.user_position_history[user_id].append({
                        'position': position,
                        'timestamp': current_time,
                        'username': room_user.username
                    })

                    # Keep only recent history
                    if len(self.user_position_history[user_id]) > self.max_history_length:
                        self.user_position_history[user_id].pop(0)

                # Check for positions to shadow (delayed positions)
                await self.execute_shadow_movements(current_time)

                await asyncio.sleep(1)  # Check every second

        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"Error in shadow clone monitor: {str(e)}")

    async def execute_shadow_movements(self, current_time: float) -> None:
        """Execute shadow movements based on delayed user positions."""
        try:
            target_time = current_time - self.shadow_delay

            # Find the best position to shadow from all users' histories
            best_shadow_position = None
            best_shadow_user = None
            closest_time_diff = float('inf')

            for user_id, history in self.user_position_history.items():
                for entry in history:
                    time_diff = abs(entry['timestamp'] - target_time)

                    # Find the position closest to our target delay time
                    if time_diff < closest_time_diff and time_diff < 1.0:  # Within 1 second tolerance
                        closest_time_diff = time_diff
                        best_shadow_position = entry['position']
                        best_shadow_user = entry['username']

            # Move bot to the shadow position
            if best_shadow_position:
                # Add slight random offset to make it look more ghostly
                import random
                offset_x = random.uniform(-0.5, 0.5)
                offset_z = random.uniform(-0.5, 0.5)

                shadow_position = Position(
                    best_shadow_position.x + offset_x,
                    best_shadow_position.y,
                    best_shadow_position.z + offset_z,
                    facing=best_shadow_position.facing
                )

                await self.highrise.walk_to(shadow_position)

                # Occasionally send a ghostly emote
                if random.random() < 0.1:  # 10% chance
                    ghostly_emotes = ["wave", "bow", "clap"]  # Use basic emotes that are likely to exist
                    emote = random.choice(ghostly_emotes)
                    try:
                        await self.highrise.send_emote(emote)
                    except:
                        pass  # Ignore emote errors

        except Exception as e:
            logger.error(f"Error executing shadow movements: {str(e)}")

    async def handle_reality_glitch_command(self, user: User, message: str) -> None:
        """Handle reality glitch commands."""
        parts = message.split()

        if len(parts) == 2:  # Just "-reality glitch"
            if self.reality_glitch_active:
                await self.stop_reality_glitch()
                await self.highrise.send_whisper(user.id, "🌀 Reality has been stabilized")
                await self.highrise.chat("🌀 The fabric of reality returns to normal...")
            else:
                await self.start_reality_glitch()
                await self.highrise.send_whisper(user.id, "🌀 Reality is now GLITCHING")
                await self.highrise.chat("🌀 WARNING: Reality is experiencing critical errors...")
            return

        if len(parts) >= 3:
            command = parts[2].lower()

            if command == "on":
                if not self.reality_glitch_active:
                    await self.start_reality_glitch()
                    await self.highrise.send_whisper(user.id, "🌀 Reality glitch ACTIVATED")
                    await self.highrise.chat("🌀 ERROR 404: Reality not found...")
                else:
                    await self.highrise.send_whisper(user.id, "🌀 Reality is already glitching!")

            elif command == "off":
                if self.reality_glitch_active:
                    await self.stop_reality_glitch()
                    await self.highrise.send_whisper(user.id, "🌀 Reality glitch DEACTIVATED")
                    await self.highrise.chat("🌀 System restored. Reality.exe running normally.")
                else:
                    await self.highrise.send_whisper(user.id, "🌀 Reality is not glitching!")

            elif command == "intensity" and len(parts) >= 4:
                try:
                    new_intensity = int(parts[3])
                    if 1 <= new_intensity <= 10:
                        self.glitch_intensity = new_intensity
                        await self.highrise.send_whisper(user.id, f"🌀 Glitch intensity set to {new_intensity}/10")
                    else:
                        await self.highrise.send_whisper(user.id, "🌀 Intensity must be between 1-10")
                except ValueError:
                    await self.highrise.send_whisper(user.id, "🌀 Please provide a valid intensity level")

            elif command == "frequency" and len(parts) >= 4:
                try:
                    new_frequency = int(parts[3])
                    if 1 <= new_frequency <= 30:
                        self.glitch_frequency = new_frequency
                        await self.highrise.send_whisper(user.id, f"🌀 Glitch frequency set to every {new_frequency} seconds")
                    else:
                        await self.highrise.send_whisper(user.id, "🌀 Frequency must be between 1-30 seconds")
                except ValueError:
                    await self.highrise.send_whisper(user.id, "🌀 Please provide a valid frequency time")

            else:
                await self.highrise.send_whisper(user.id, "🌀 Reality Glitch Commands:\n-reality glitch (toggle)\n-reality glitch on/off\n-reality glitch intensity <1-10>\n-reality glitch frequency <1-30>")

    async def start_reality_glitch(self) -> None:
        """Start the reality glitch system."""
        if self.reality_glitch_active:
            return

        self.reality_glitch_active = True

        # Store original reality state
        room_users = await self.highrise.get_room_users()
        for room_user, position in room_users.content:
            if room_user.id != self.session_metadata.user_id:  # Don't glitch the bot
                self.original_reality[room_user.id] = {
                    'username': room_user.username,
                    'position': position
                }

        # Start the reality glitch monitoring task
        self.reality_glitch_task = asyncio.create_task(self.reality_glitch_monitor())

    async def stop_reality_glitch(self) -> None:
        """Stop the reality glitch system and restore reality."""
        if not self.reality_glitch_active:
            return

        self.reality_glitch_active = False

        if self.reality_glitch_task:
            self.reality_glitch_task.cancel()
            self.reality_glitch_task = None

        # Restore original reality
        for user_id, data in self.original_reality.items():
            try:
                await self.highrise.teleport(user_id, data['position'])
            except:
                pass  # User might have left

        self.original_reality = {}

    async def reality_glitch_monitor(self) -> None:
        """Monitor and create reality glitches."""
        try:
            while self.reality_glitch_active:
                await asyncio.sleep(self.glitch_frequency)

                if not self.reality_glitch_active:
                    break

                await self.execute_reality_glitch()

        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"Error in reality glitch monitor: {str(e)}")

    async def execute_reality_glitch(self) -> None:
        """Execute a reality glitch event."""
        try:
            room_users = await self.highrise.get_room_users()
            users_to_glitch = [
                (room_user, position) for room_user, position in room_users.content
                if room_user.id != self.session_metadata.user_id and room_user.id in self.original_reality
            ]

            if not users_to_glitch:
                return

            import random

            # Different types of glitches based on intensity
            glitch_types = [
                "position_swap",
                "random_teleport", 
                "reality_echo",
                "dimension_flip",
                "temporal_displacement"
            ]

            # Higher intensity = more dramatic glitches
            available_glitches = glitch_types[:min(len(glitch_types), self.glitch_intensity // 2 + 1)]
            glitch_type = random.choice(available_glitches)

            if glitch_type == "position_swap":
                await self.glitch_position_swap(users_to_glitch)
            elif glitch_type == "random_teleport":
                await self.glitch_random_teleport(users_to_glitch)
            elif glitch_type == "reality_echo":
                await self.glitch_reality_echo(users_to_glitch)
            elif glitch_type == "dimension_flip":
                await self.glitch_dimension_flip(users_to_glitch)
            elif glitch_type == "temporal_displacement":
                await self.glitch_temporal_displacement(users_to_glitch)

            # Send glitch messages
            glitch_messages = [
                "🌀 REALITY.EXE HAS STOPPED WORKING",
                "🌀 ERROR: SPACE-TIME CONTINUUM CORRUPTED",
                "🌀 GLITCH DETECTED IN MATRIX",
                "🌀 WARNING: DIMENSIONAL BARRIERS COMPROMISED",
                "🌀 SYSTEM ERROR: PHYSICS ENGINE CRASHED"
            ]

            if random.random() < 0.3:  # 30% chance to send message
                await self.highrise.chat(random.choice(glitch_messages))

        except Exception as e:
            logger.error(f"Error executing reality glitch: {str(e)}")

    async def glitch_position_swap(self, users_to_glitch: list) -> None:
        """Swap positions of random users."""
        import random
        if len(users_to_glitch) < 2:
            return

        # Select random pairs and swap their positions
        random.shuffle(users_to_glitch)
        for i in range(0, len(users_to_glitch) - 1, 2):
            user1, pos1 = users_to_glitch[i]
            user2, pos2 = users_to_glitch[i + 1]

            try:
                await self.highrise.teleport(user1.id, pos2)
                await self.highrise.teleport(user2.id, pos1)
            except:
                pass

    async def glitch_random_teleport(self, users_to_glitch: list) -> None:
        """Teleport users to random positions."""
        import random

        # Define some glitch positions
        glitch_positions = [
            Position(15.0, 0.0, 5.0),
            Position(10.0, 8.0, 8.0),
            Position(20.0, 0.0, 10.0),
            Position(8.0, 17.0, 12.0),
            Position(22.0, 0.0, 3.0)
        ]

        for room_user, _ in users_to_glitch:
            if random.random() < 0.5:  # 50% chance to teleport each user
                glitch_pos = random.choice(glitch_positions)
                try:
                    await self.highrise.teleport(room_user.id, glitch_pos)
                except:
                    pass

    async def glitch_reality_echo(self, users_to_glitch: list) -> None:
        """Create 'echoes' by moving users to previous positions."""
        import random

        for room_user, current_pos in users_to_glitch:
            if room_user.id in self.original_reality:
                original_pos = self.original_reality[room_user.id]['position']

                # Create position between original and current (echo effect)
                echo_x = (current_pos.x + original_pos.x) / 2
                echo_y = current_pos.y
                echo_z = (current_pos.z + original_pos.z) / 2

                echo_position = Position(echo_x, echo_y, echo_z)

                try:
                    await self.highrise.teleport(room_user.id, echo_position)
                except:
                    pass

    async def glitch_dimension_flip(self, users_to_glitch: list) -> None:
        """Flip the room layout by inverting coordinates."""
        for room_user, current_pos in users_to_glitch:
            # Flip X and Z coordinates around the center of the room
            flipped_x = 25.0 - current_pos.x  # Assuming room width ~25
            flipped_z = 15.0 - current_pos.z  # Assuming room depth ~15

            flipped_position = Position(flipped_x, current_pos.y, flipped_z)

            try:
                await self.highrise.teleport(room_user.id, flipped_position)
            except:
                pass

    async def glitch_temporal_displacement(self, users_to_glitch: list) -> None:
        """Move users back to their original positions (temporal reset)."""
        for room_user, _ in users_to_glitch:
            if room_user.id in self.original_reality:
                original_position = self.original_reality[room_user.id]['position']
                try:
                    await self.highrise.teleport(room_user.id, original_position)
                except:
                    pass

    async def start_dance_party(self, user: User) -> None:
        """Start a room-wide dance party with coordinated emotes."""
        try:
            await self.highrise.chat("🎉 DANCE PARTY STARTING! Everyone get ready to groove! 🎉")

            # Get all users in the room
            room_users = await self.highrise.get_room_users()

            # Dance emotes sequence
            dance_emotes = ["dance-tiktok", "emote-pose7", "emote-pose8", "emote-pose1"]

            for i in range(3):  # Do 3 rounds of synchronized dancing
                for emote in dance_emotes:
                    # Send emote to all users
                    for room_user, _ in room_users.content:
                        try:
                            await self.highrise.send_emote(emote, room_user.id)
                        except:
                            pass  # Continue if emote fails

                    await asyncio.sleep(4)  # Wait between emotes

                if i < 2:  # Don't wait after the last round
                    await self.highrise.chat("🎵 Keep dancing! Round " + str(i + 2) + " coming up! 🎵")
                    await asyncio.sleep(2)

            await self.highrise.chat("🎉 Dance party complete! Thanks for dancing everyone! 🎉")

        except Exception as e:
            logger.error(f"Error in dance party: {str(e)}")
            await self.highrise.send_whisper(user.id, "Dance party encountered an error!")



    async def invisible_mode(self, user: User) -> None:
        """Make the bot 'invisible' by moving to a hidden position."""
        try:
            # Move bot to a far corner or hidden position
            hidden_position = Position(0.0, 0.0, 0.0)  # Adjust coordinates as needed
            await self.highrise.walk_to(hidden_position)
            await self.highrise.chat("👻 Bot has entered invisible mode... where did it go?")

            # Wait 10 seconds then return
            await asyncio.sleep(10)

            if self.set_position:
                await self.highrise.walk_to(self.set_position)

            await self.highrise.chat("👋 Surprise! Bot is back from invisible mode!")

        except Exception as e:
            logger.error(f"Error in invisible mode: {str(e)}")
            await self.highrise.send_whisper(user.id, "Invisible mode failed!")

    async def special_announcement(self, user: User, message: str) -> None:
        """Make a special announcement with effects."""
        announcement_text = message[14:].strip()  # Remove "-announcement "

        if not announcement_text:
            await self.highrise.send_whisper(user.id, "Usage: -announcement <your message>")
            return

        try:
            # Create dramatic effect
            await self.highrise.chat("📢 ATTENTION EVERYONE! 📢")
            await asyncio.sleep(2)
            await self.highrise.chat("🎺 IMPORTANT ANNOUNCEMENT INCOMING! 🎺")
            await asyncio.sleep(2)
            await self.highrise.chat(f"✨ {announcement_text} ✨")
            await asyncio.sleep(1)
            await self.highrise.chat("🎉 That concludes this special announcement! 🎉")

            # Send celebration emotes to everyone
            room_users = await self.highrise.get_room_users()
            for room_user, _ in room_users.content:
                try:
                    await self.highrise.react("clap", room_user.id)
                except:
                    pass

        except Exception as e:
            logger.error(f"Error in announcement: {str(e)}")
            await self.highrise.send_whisper(user.id, "Announcement failed!")

    async def update_welcome_message(self, user: User, message: str) -> None:
        """Update the welcome message."""
        new_message = message[11:].strip()  # Remove "-updatewelc "

        if not new_message:
            await self.highrise.send_whisper(user.id, f"Current welcome message:\n{self.welcome_message}")
            await self.highrise.send_whisper(user.id, "Usage: -updatewelc <new welcome message>")
            return

        try:
            self.welcome_message = new_message
            self.save_welcome_settings()
            await self.restart_welcome_loop()
            await self.highrise.send_whisper(user.id, "✅ Welcome message updated successfully!")
            await self.highrise.chat("📝 Welcome message has been updated!")

        except Exception as e:
            logger.error(f"Error updating welcome message: {str(e)}")
            await self.highrise.send_whisper(user.id, "❌ Failed to update welcome message!")

    async def update_message_loop_interval(self, user: User, message: str) -> None:
        """Update the message loop interval."""
        parts = message.split()

        if len(parts) != 2:
            current_minutes = self.welcome_loop_interval // 60
            await self.highrise.send_whisper(user.id, f"Current interval: {current_minutes} minutes ({self.welcome_loop_interval}s)")
            await self.highrise.send_whisper(user.id, "Usage: -msgloop <time>s (e.g., -msgloop 1800s for 30 minutes)")
            return

        time_str = parts[1]
        if not time_str.endswith('s'):
            await self.highrise.send_whisper(user.id, "Please specify time in seconds (e.g., 1800s)")
            return

        try:
            seconds = int(time_str[:-1])  # Remove 's' and convert to int

            if seconds < 60:
                await self.highrise.send_whisper(user.id, "Minimum interval is 60 seconds (1 minute)")
                return

            if seconds > 7200:  # 2 hours max
                await self.highrise.send_whisper(user.id, "Maximum interval is 7200 seconds (2 hours)")
                return

            self.welcome_loop_interval = seconds
            self.save_welcome_settings()
            await self.restart_welcome_loop()

            minutes = seconds // 60
            await self.highrise.send_whisper(user.id, f"✅ Message loop interval updated to {minutes} minutes ({seconds}s)")
            await self.highrise.chat(f"⏰ Welcome message interval updated to {minutes} minutes!")

        except ValueError:
            await self.highrise.send_whisper(user.id, "Please provide a valid number (e.g., -msgloop 1800s)")
        except Exception as e:
            logger.error(f"Error updating message loop interval: {str(e)}")
            await self.highrise.send_whisper(user.id, "❌ Failed to update message loop interval!")

    def load_floor_positions(self):
        """Load floor positions from file."""
        try:
            with open('floor_positions.json', 'r') as f:
                positions = json.load(f)
                if 'floor1' in positions:
                    pos = positions['floor1']
                    self.floor1_position = Position(pos['x'], pos['y'], pos['z'], facing=pos.get('facing', 'FrontRight'))
                if 'floor2' in positions:
                    pos = positions['floor2']
                    self.floor2_position = Position(pos['x'], pos['y'], pos['z'], facing=pos.get('facing', 'FrontRight'))
                if 'floor3' in positions:
                    pos = positions['floor3']
                    self.floor3_position = Position(pos['x'], pos['y'], pos['z'], facing=pos.get('facing', 'FrontRight'))
        except (FileNotFoundError, json.JSONDecodeError):
            # Use default positions if file doesn't exist or is invalid
            pass

    def save_floor_positions(self):
        """Save floor positions to file."""
        positions = {
            'floor1': {
                'x': self.floor1_position.x,
                'y': self.floor1_position.y,
                'z': self.floor1_position.z,
                'facing': self.floor1_position.facing
            },
            'floor2': {
                'x': self.floor2_position.x,
                'y': self.floor2_position.y,
                'z': self.floor2_position.z,
                'facing': self.floor2_position.facing
            },
            'floor3': {
                'x': self.floor3_position.x,
                'y': self.floor3_position.y,
                'z': self.floor3_position.z,
                'facing': self.floor3_position.facing
            }
        }
        with open('floor_positions.json', 'w') as f:
            json.dump(positions, f, indent=4)

    async def update_floor1_position(self, user: User) -> None:
        """Update the floor 1 position to the user's current location."""
        try:
            # Get the user's current position
            user_position = await self.get_user_position(user)
            if not user_position:
                await self.highrise.send_whisper(user.id, "Could not determine your position.")
                return

            # Update floor 1 position
            self.floor1_position = user_position
            self.save_floor_positions()

            await self.highrise.send_whisper(user.id, f"✅ Floor 1 position updated to ({user_position.x}, {user_position.y}, {user_position.z})")
            await self.highrise.chat(f"🏠 Floor 1 coordinates have been updated by @{user.username}!")

        except Exception as e:
            logger.error(f"Error updating floor 1 position: {str(e)}")
            await self.highrise.send_whisper(user.id, "❌ Failed to update floor 1 position!")

    async def update_floor2_position(self, user: User) -> None:
        """Update the floor 2 position to the user's current location."""
        try:
            # Get the user's current position
            user_position = await self.get_user_position(user)
            if not user_position:
                await self.highrise.send_whisper(user.id, "Could not determine your position.")
                return

            # Update floor 2 position
            self.floor2_position = user_position
            self.save_floor_positions()

            await self.highrise.send_whisper(user.id, f"✅ Floor 2 position updated to ({user_position.x}, {user_position.y}, {user_position.z})")
            await self.highrise.chat(f"🏠 Floor 2 coordinates have been updated by @{user.username}!")

        except Exception as e:
            logger.error(f"Error updating floor 2 position: {str(e)}")
            await self.highrise.send_whisper(user.id, "❌ Failed to update floor 2 position!")

    async def update_floor3_position(self, user: User) -> None:
        """Update the floor 3 position to the user's current location."""
        try:
            # Get the user's current position
            user_position = await self.get_user_position(user)
            if not user_position:
                await self.highrise.send_whisper(user.id, "Could not determine your position.")
                return

            # Update floor 3 position
            self.floor3_position = user_position
            self.save_floor_positions()

            await self.highrise.send_whisper(user.id, f"✅ Floor 3 position updated to ({user_position.x}, {user_position.y}, {user_position.z})")
            await self.highrise.chat(f"🏠 Floor 3 coordinates have been updated by @{user.username}!")

        except Exception as e:
            logger.error(f"Error updating floor 3 position: {str(e)}")
            await self.highrise.send_whisper(user.id, "❌ Failed to update floor 3 position!")

    async def update_vip_announcement(self, user: User, message: str) -> None:
        """Update the VIP announcement message."""
        new_message = message[10:].strip()  # Remove "-updatevip "

        if not new_message:
            await self.highrise.send_whisper(user.id, f"Current VIP announcement:\n{self.vip_announcement}")
            await self.highrise.send_whisper(user.id, "Usage: -updatevip <new VIP announcement>")
            return

        try:
            self.vip_announcement = new_message
            self.save_vip_announcement_settings()
            await self.restart_vip_announcement_loop()
            await self.highrise.send_whisper(user.id, "✅ VIP announcement updated successfully!")
            await self.highrise.chat("🌟 VIP announcement has been updated!")

        except Exception as e:
            logger.error(f"Error updating VIP announcement: {str(e)}")
            await self.highrise.send_whisper(user.id, "❌ Failed to update VIP announcement!")

    async def update_vip_announcement_interval(self, user: User, message: str) -> None:
        """Update the VIP announcement loop interval."""
        parts = message.split()

        if len(parts) != 2:
            current_minutes = self.vip_announcement_interval // 60
            await self.highrise.send_whisper(user.id, f"Current VIP interval: {current_minutes} minutes ({self.vip_announcement_interval}s)")
            await self.highrise.send_whisper(user.id, "Usage: -viploop <time>s (e.g., -viploop 300s for 5 minutes)")
            return

        time_str = parts[1]
        if not time_str.endswith('s'):
            await self.highrise.send_whisper(user.id, "Please specify time in seconds (e.g., 300s)")
            return

        try:
            seconds = int(time_str[:-1])  # Remove 's' and convert to int

            if seconds < 60:
                await self.highrise.send_whisper(user.id, "Minimum interval is 60 seconds (1 minute)")
                return

            if seconds > 1800:  # 30 minutes max
                await self.highrise.send_whisper(user.id, "Maximum interval is 1800 seconds (30 minutes)")
                return

            self.vip_announcement_interval = seconds
            self.save_vip_announcement_settings()
            await self.restart_vip_announcement_loop()

            minutes = seconds // 60
            await self.highrise.send_whisper(user.id, f"✅ VIP announcement interval updated to {minutes} minutes ({seconds}s)")
            await self.highrise.chat(f"⏰ VIP announcement interval updated to {minutes} minutes!")

        except ValueError:
            await self.highrise.send_whisper(user.id, "Please provide a valid number (e.g., -viploop 300s)")
        except Exception as e:
            logger.error(f"Error updating VIP announcement interval: {str(e)}")
            await self.highrise.send_whisper(user.id, "❌ Failed to update VIP announcement interval!")

    async def handle_flash_command(self, user: User, message: str) -> None:
        """Handle flash mode commands."""
        parts = message.split()

        if len(parts) == 1:  # Just "-flash"
            user_has_flash = user.id in self.flash_mode_users
            flash_count = len(self.flash_mode_users)
            personal_status = "✅ ENABLED" if user_has_flash else "❌ DISABLED"

            await self.highrise.send_whisper(user.id, f"⚡ Your flash mode: {personal_status}")
            await self.highrise.send_whisper(user.id, f"⚡ Total users with flash mode: {flash_count}")
            await self.highrise.send_whisper(user.id, "Commands:\n-flash on/off (personal)\n-flash status\n-flash list (mod)\n-flash stop (mod)")
            return

        command = parts[1].lower()

        if command == "on":
            if user.id not in self.flash_mode_users:
                self.flash_mode_users.add(user.id)
                await self.highrise.send_whisper(user.id, "⚡ Flash mode ENABLED for you! Click anywhere to teleport instantly.")
            else:
                await self.highrise.send_whisper(user.id, "⚡ Flash mode is already enabled for you!")

        elif command == "off":
            if user.id in self.flash_mode_users:
                self.flash_mode_users.remove(user.id)
                await self.highrise.send_whisper(user.id, "⚡ Flash mode DISABLED for you.")
            else:
                await self.highrise.send_whisper(user.id, "⚡ Flash mode is already disabled for you!")

        elif command == "status":
            user_has_flash = user.id in self.flash_mode_users
            flash_count = len(self.flash_mode_users)
            personal_status = "✅ ENABLED" if user_has_flash else "❌ DISABLED"
            await self.highrise.send_whisper(user.id, f"⚡ Your flash mode: {personal_status}")
            await self.highrise.send_whisper(user.id, f"⚡ Total users with flash mode: {flash_count}")

        elif command == "list":
            # Moderator only command
            if self.flash_mode_users:
                # Get usernames of users with flash mode
                room_users = await self.highrise.get_room_users()
                flash_usernames = []
                for room_user, _ in room_users.content:
                    if room_user.id in self.flash_mode_users and room_user.id != self.session_metadata.user_id:
                        flash_usernames.append(room_user.username)

                if flash_usernames:
                    users_list = ", ".join(flash_usernames)
                    await self.highrise.send_whisper(user.id, f"⚡ Users with flash mode: {users_list}")
                else:
                    await self.highrise.send_whisper(user.id, "⚡ No users currently have flash mode enabled.")
            else:
                await self.highrise.send_whisper(user.id, "⚡ No users currently have flash mode enabled.")

        elif command == "stop":
            # Moderator only command - Remove flash mode from all users
            disabled_count = len(self.flash_mode_users)
            self.flash_mode_users.clear()
            await self.highrise.send_whisper(user.id, f"⚡ Flash mode DISABLED for all users ({disabled_count} users affected)")
            await self.highrise.chat("⚡ Flash mode has been disabled for everyone by a moderator.")

        else:
            await self.highrise.send_whisper(user.id, "⚡ Flash Commands:\n-flash on/off (personal)\n-flash status\n-flash list (mod)\n-flash stop (mod)")



    async def match_emote(self, user: User, message: str) -> None:
        """Make both the command sender and target user perform the same emote simultaneously in a loop."""
        parts = message.split()
        if len(parts) < 3:
            await self.highrise.send_whisper(user.id, "Usage: -match <emote_name_or_number> @username")
            return

        emote_identifier = parts[1]
        target_username = parts[2][1:] if parts[2].startswith("@") else parts[2]

        # Find the target user in the room
        room_users = await self.highrise.get_room_users()
        target_user = None
        for room_user, _ in room_users.content:
            if room_user.username.lower() == target_username.lower():
                target_user = room_user
                break

        if not target_user:
            await self.highrise.send_whisper(user.id, f"User @{target_username} not found in the room.")
            return

        # Find the emote info
        emote_info = None
        found_emote_name = None

        # Check if it's a number
        if emote_identifier.isdigit():
            if emote_identifier in emote_list:
                emote_info = emote_list[emote_identifier]
                found_emote_name = emote_identifier
                # Find the name for this emote
                for name, data in emote_list.items():
                    if not name.isdigit() and data["id"] == emote_info["id"]:
                        found_emote_name = f"{emote_identifier}. {name.title()}"
                        break
        else:
            # Check if it's an emote name
            emote_key = emote_identifier.lower()
            if emote_key in emote_list:
                emote_info = emote_list[emote_key]
                found_emote_name = emote_key.title()
                # Find the number for this emote
                for num, data in emote_list.items():
                    if num.isdigit() and data["id"] == emote_info["id"]:
                        found_emote_name = f"{num}. {emote_key.title()}"
                        break
            else:
                # Try partial matching
                for name, data in emote_list.items():
                    if not name.isdigit() and emote_identifier.lower() in name.lower():
                        emote_info = data
                        found_emote_name = name.title()
                        # Find the number for this emote
                        for num, data_num in emote_list.items():
                            if num.isdigit() and data_num["id"] == emote_info["id"]:
                                found_emote_name = f"{num}. {name.title()}"
                                break
                        break

        if not emote_info:
            await self.highrise.send_whisper(user.id, f"Emote '{emote_identifier}' not found.")
            return

        emote_id = emote_info["id"]
        emote_duration = emote_info["duration"]

        # Create a unique match key for this pair
        match_key = f"{min(user.id, target_user.id)}_{max(user.id, target_user.id)}"

        # Stop any existing match loops for these users
        if hasattr(self, 'match_tasks') and match_key in self.match_tasks:
            self.match_tasks[match_key].cancel()

        # Initialize match_tasks if it doesn't exist
        if not hasattr(self, 'match_tasks'):
            self.match_tasks = {}

        # Create the match loop
        async def match_loop():
            try:
                # Initial announcement
                await self.highrise.send_whisper(user.id, f"💫 Started matching loop with @{target_username} using {found_emote_name}! Type 'stop' to end.")
                await self.highrise.send_whisper(target_user.id, f"💫 Started matching loop with @{user.username} using {found_emote_name}! Type 'stop' to end.")
                await self.highrise.chat(f"💫 @{user.username} and @{target_username} are now in a matching loop with {found_emote_name}!")

                while match_key in self.match_tasks:
                    try:
                        # Check if both users are still in the room
                        room_users = await self.highrise.get_room_users()
                        user_in_room = any(room_user.id == user.id for room_user, _ in room_users.content)
                        target_in_room = any(room_user.id == target_user.id for room_user, _ in room_users.content)

                        if not user_in_room or not target_in_room:
                            # Don't send whispers, just break the loop silently
                            logger.info(f"Match loop cancelled - user(s) left the room. User in room: {user_in_room}, Target in room: {target_in_room}")
                            break

                        # Send the emote to both users simultaneously
                        await asyncio.gather(
                            self.highrise.send_emote(emote_id, user.id),
                            self.highrise.send_emote(emote_id, target_user.id)
                        )

                        # Wait for the emote duration before next loop
                        await asyncio.sleep(emote_duration)

                    except Exception as emote_error:
                        error_msg = str(emote_error)
                        if "user has left the room" in error_msg.lower():
                            # Target user left, cancel silently
                            logger.info(f"Match loop cancelled - target user {target_username} left the room")
                            break
                        elif "not free or owned" in error_msg:
                            # Check if users are still in room before sending whispers
                            room_users = await self.highrise.get_room_users()
                            user_in_room = any(room_user.id == user.id for room_user, _ in room_users.content)
                            target_in_room = any(room_user.id == target_user.id for room_user, _ in room_users.content)

                            if user_in_room:
                                await self.highrise.send_whisper(user.id, f"Match loop stopped - emote '{found_emote_name}' not available.")
                            if target_in_room:
                                await self.highrise.send_whisper(target_user.id, f"Match loop stopped - emote '{found_emote_name}' not available.")
                        else:
                            # Check if users are still in room before sending error messages
                            room_users = await self.highrise.get_room_users()
                            user_in_room = any(room_user.id == user.id for room_user, _ in room_users.content)
                            target_in_room = any(room_user.id == target_user.id for room_user, _ in room_users.content)

                            if user_in_room:
                                await self.highrise.send_whisper(user.id, f"Match loop error: {error_msg}")
                            if target_in_room:
                                await self.highrise.send_whisper(target_user.id, f"Match loop error: {error_msg}")
                        logger.error(f"Error in match loop: {error_msg}")
                        break

            except asyncio.CancelledError:
                # Loop was cancelled - check if users are still in room before sending whispers
                try:
                    room_users = await self.highrise.get_room_users()
                    user_in_room = any(room_user.id == user.id for room_user, _ in room_users.content)
                    target_in_room = any(room_user.id == target_user.id for room_user, _ in room_users.content)

                    if user_in_room:
                        await self.highrise.send_whisper(user.id, f"💫 Match loop with @{target_username} stopped.")
                    if target_in_room:
                        await self.highrise.send_whisper(target_user.id, f"💫 Match loop with @{user.username} stopped.")

                    # Only send chat message if both users were in room when cancelled
                    if user_in_room and target_in_room:
                        await self.highrise.chat(f"💫 Match loop between @{user.username} and @{target_username} has ended.")
                except Exception as cleanup_error:
                    logger.error(f"Error during match loop cleanup: {str(cleanup_error)}")
            except Exception as e:
                error_msg = str(e)
                if "user has left the room" not in error_msg.lower():
                    logger.error(f"Fatal error in match loop: {error_msg}")
            finally:
                # Clean up the task
                if match_key in self.match_tasks:
                    del self.match_tasks[match_key]

        # Start the match loop
        self.match_tasks[match_key] = asyncio.create_task(match_loop())

    async def handle_automod_command(self, user: User, message: str) -> None:
        """Handle automod commands."""
        parts = message.split()

        if len(parts) == 1:  # Just "-automod"
            status = "🟢 ENABLED" if self.automod_enabled else "🔴 DISABLED"

            # Send status message
            status_text = f"AutoMod Status: {status}"
            await self.highrise.send_whisper(user.id, status_text)
            await asyncio.sleep(0.5)

            # Send settings message
            settings_text = f"""Settings:
• Min Account Age: {self.automod_settings['min_account_age_days']} days
• Auto-kick New Accounts: {'✅' if self.automod_settings['auto_kick_new_accounts'] else '❌'}
• Banned Words Filter: {'✅' if self.automod_settings['banned_words_kick'] else '❌'}
• Spam Protection: {'✅' if self.automod_settings['spam_protection'] else '❌'}
• Max Messages/Min: {self.automod_settings['max_messages_per_minute']}"""
            await self.highrise.send_whisper(user.id, settings_text)
            await asyncio.sleep(0.5)

            # Send commands message
            commands_text = """Commands:
-automod on/off
-automod minage <days>
-automod autokick on/off
-automod badwords on/off
-automod spam on/off
-automod addword <word>
-automod removeword <word>
-automod listwords"""
            await self.highrise.send_whisper(user.id, commands_text)
            return

        command = parts[1].lower()

        if command == "on":
            self.automod_enabled = True
            self.save_automod_settings()
            await self.highrise.send_whisper(user.id, "🟢 AutoMod has been ENABLED")
            await self.highrise.chat("🤖 AutoMod system is now active!")

        elif command == "off":
            self.automod_enabled = False
            self.save_automod_settings()
            await self.highrise.send_whisper(user.id, "🔴 AutoMod has been DISABLED")
            await self.highrise.chat("🤖 AutoMod system has been deactivated.")

        elif command == "minage" and len(parts) >= 3:
            try:
                days = int(parts[2])
                self.automod_settings["min_account_age_days"] = days
                self.save_automod_settings()
                await self.highrise.send_whisper(user.id, f"✅ Minimum account age set to {days} days")
            except ValueError:
                await self.highrise.send_whisper(user.id, "❌ Please provide a valid number of days")

        elif command == "autokick" and len(parts) >= 3:
            setting = parts[2].lower() == "on"
            self.automod_settings["auto_kick_new_accounts"] = setting
            self.save_automod_settings()
            status = "ENABLED" if setting else "DISABLED"
            await self.highrise.send_whisper(user.id, f"✅ Auto-kick new accounts: {status}")

        elif command == "badwords" and len(parts) >= 3:
            setting = parts[2].lower() == "on"
            self.automod_settings["banned_words_kick"] = setting
            self.save_automod_settings()
            status = "ENABLED" if setting else "DISABLED"
            await self.highrise.send_whisper(user.id, f"✅ Banned words filter: {status}")

        elif command == "spam" and len(parts) >= 3:
            setting = parts[2].lower() == "on"
            self.automod_settings["spam_protection"] = setting
            self.save_automod_settings()
            status = "ENABLED" if setting else "DISABLED"
            await self.highrise.send_whisper(user.id, f"✅ Spam protection: {status}")

        elif command == "addword" and len(parts) >= 3:
            word = parts[2].lower()
            if word not in self.banned_words:
                self.banned_words.append(word)
                self.save_automod_settings()
                await self.highrise.send_whisper(user.id, f"✅ Added '{word}' to banned words list")
            else:
                await self.highrise.send_whisper(user.id, f"❌ '{word}' is already in the banned words list")

        elif command == "removeword" and len(parts) >= 3:
            word = parts[2].lower()
            if word in self.banned_words:
                self.banned_words.remove(word)
                self.save_automod_settings()
                await self.highrise.send_whisper(user.id, f"✅ Removed '{word}' from banned words list")
            else:
                await self.highrise.send_whisper(user.id, f"❌ '{word}' is not in the banned words list")

        elif command == "listwords":
            if self.banned_words:
                words_list = ", ".join(self.banned_words)
                await self.highrise.send_whisper(user.id, f"Banned words: {words_list}")
            else:
                await self.highrise.send_whisper(user.id, "No banned words configured")

        else:
            await self.highrise.send_whisper(user.id, "❌ Invalid automod command. Use '-automod' to see available options.")





    async def swap_position(self, user: User, message: str) -> None:
        """Swap the position of the user with the specified target user and display both positions."""
        # Parse the target username from the message
        parts = message.split()
        if len(parts) < 2:
            await self.highrise.send_whisper(user.id, "Usage: -swap @username")
            return

        target_username = parts[1].lstrip('@')  # Remove @ if present

        # Get the current position of the user and the target user
        room_users = await self.highrise.get_room_users()
        target_user = None
        position_user = position_target = None

        for room_user, position in room_users.content:
            if room_user.username.lower() == user.username.lower():
                position_user = position
            elif room_user.username.lower() == target_username.lower():
                target_user = room_user
                position_target = position

        if target_user:
            # Inform both users' positions
            print(
                f"Your current position is: x={position_user.x}, y={position_user.y}, z={position_user.z}\n"
                f"Target user position is: x={position_target.x}, y={position_target.y}, z={position_target.z}")

            try:
                # Swap positions
                await self.highrise.teleport(user.id, position_target)
                await self.highrise.teleport(target_user.id, position_user)
                await self.highrise.send_whisper(user.id, 
                    f"Positions swapped successfully with @{target_username}!")
            except Exception as e:
                print("Error during position swap:", e)
                await self.highrise.send_whisper(user.id, 
                    "An error occurred while trying to swap positions.")
        else:
            await self.highrise.send_whisper(user.id, 
                f"User @{target_username} not found in the room.")



    def load_vip_users(self):
        if os.path.exists(self.vip_users_file):
            try:
                with open(self.vip_users_file, 'r') as f:
                    self.vip_users = set(json.load(f))
            except Exception:
                self.vip_users = set()
        else:
            self.vip_users = set()

    def save_vip_users(self):
        with open(self.vip_users_file, 'w') as f:
            json.dump(list(self.vip_users), f)

    def load_vip_expiry(self):
        """Load VIP expiration dates from JSON file."""
        if os.path.exists(self.vip_expiry_file):
            try:
                with open(self.vip_expiry_file, 'r') as f:
                    self.vip_expiry = json.load(f)
            except Exception:
                self.vip_expiry = {}
        else:
            self.vip_expiry = {}

    def save_vip_expiry(self):
        """Save VIP expiration dates to JSON file."""
        with open(self.vip_expiry_file, 'w') as f:
            json.dump(self.vip_expiry, f)

    def load_floor_toggle(self):
        """Load floor command toggle state from JSON file."""
        if os.path.exists(self.floor_toggle_file):
            try:
                with open(self.floor_toggle_file, 'r') as f:
                    data = json.load(f)
                    # Support both old format (single toggle) and new format (per-floor)
                    if isinstance(data, dict) and 'f1' in data:
                        self.floor_commands_enabled = {
                            'f1': data.get('f1', True),
                            'f2': data.get('f2', True),
                            'f3': data.get('f3', True)
                        }
                    else:
                        # Old format or empty - default to all enabled
                        enabled = data.get('enabled', True) if isinstance(data, dict) else True
                        self.floor_commands_enabled = {'f1': enabled, 'f2': enabled, 'f3': enabled}
            except Exception:
                self.floor_commands_enabled = {'f1': True, 'f2': True, 'f3': True}
        else:
            self.floor_commands_enabled = {'f1': True, 'f2': True, 'f3': True}

    def save_floor_toggle(self):
        """Save floor command toggle state to JSON file."""
        with open(self.floor_toggle_file, 'w') as f:
            json.dump(self.floor_commands_enabled, f, indent=4)

    def load_user_unlocks(self):
        """Load user unlocks from JSON file."""
        if os.path.exists(self.unlock_file):
            try:
                with open(self.unlock_file, 'r') as f:
                    self.user_unlocks = json.load(f)
            except Exception:
                self.user_unlocks = {}
        else:
            self.user_unlocks = {}

    def save_user_unlocks(self):
        """Save user unlocks to JSON file."""
        with open(self.unlock_file, 'w') as f:
            json.dump(self.user_unlocks, f)

    def check_unlock_eligibility(self, user_id: str):
        """Check and grant unlocks based on time spent in room."""
        if user_id not in self.user_data:
            return

        total_time = self.user_data[user_id].get("total_time", 0)
        hours_spent = total_time / 3600  # Convert seconds to hours

        # Unlock chart (hours needed: command, duration_days)
        unlock_chart = [
            (5, "summon", 2),      # 5 hours -> summon for 2 days
            (10, "clear", 3),      # 10 hours -> clear for 3 days
            (20, "goto", 5),       # 20 hours -> goto for 5 days
            (30, "loop", 7),       # 30 hours -> loop for 7 days
        ]

        if user_id not in self.user_unlocks:
            self.user_unlocks[user_id] = {}

        current_time = datetime.now(timezone.utc).timestamp()

        for hours_required, command, duration_days in unlock_chart:
            if hours_spent >= hours_required:
                # Check if command is already unlocked and not expired
                if command in self.user_unlocks[user_id]:
                    expiry = self.user_unlocks[user_id][command]
                    if current_time < expiry:
                        continue  # Still active

                # Grant new unlock
                expiry_time = current_time + (duration_days * 86400)
                self.user_unlocks[user_id][command] = expiry_time
                self.save_user_unlocks()

    def has_unlock(self, user_id: str, command: str) -> bool:
        """Check if user has an active unlock for a command."""
        if user_id not in self.user_unlocks:
            return False

        if command not in self.user_unlocks[user_id]:
            return False

        current_time = datetime.now(timezone.utc).timestamp()
        expiry = self.user_unlocks[user_id][command]

        if current_time > expiry:
            # Unlock expired
            del self.user_unlocks[user_id][command]
            self.save_user_unlocks()
            return False

        return True

    def check_vip_expiry(self, user_id: str) -> bool:
        """Check if user's VIP has expired and remove if needed."""
        if user_id in self.vip_expiry:
            expiry_time = self.vip_expiry[user_id]
            current_time = datetime.now(timezone.utc).timestamp()
            if current_time > expiry_time:
                # VIP expired, remove user
                self.vip_users.discard(user_id)
                del self.vip_expiry[user_id]
                self.save_vip_users()
                self.save_vip_expiry()
                return False
        return user_id in self.vip_users

    def grant_vip(self, user_id: str, duration_days: int = 30):
        """Grant VIP access to a user for specified days."""
        self.vip_users.add(user_id)
        expiry_time = datetime.now(timezone.utc) + timedelta(days=duration_days)
        self.vip_expiry[user_id] = expiry_time.timestamp()
        self.save_vip_users()
        self.save_vip_expiry()
        logger.info(f"Granted VIP to user {user_id} until {expiry_time}")

    # --- Add Emote Command (for emotes (1).json) ---
    async def add_emote(self, user: User, message: str) -> None:
        authorized_users = ["Mr__Sad", "Shinigami_souls", "CHIEF._"]
        if user.username not in authorized_users:
            await self.highrise.send_whisper(user.id, f"Sorry {user.username}, only the bot owner and creators can use this command.")
            return
        input_part = message[8:].strip()
        if not input_part:
            await self.highrise.send_whisper(user.id, "Usage: -addemo <emote_name> or -addemo <emote_link>")
            return
        # Extract emote ID and duration (default 5.0)
        emote_id = None
        emote_name = None
        duration = 5.0
        if " " in input_part:
            emote_name, emote_id = input_part.split(" ", 1)
        else:
            emote_name = input_part
            emote_id = input_part
        # Try to get duration from webapi if possible (optional, fallback to 5.0)
        # Load the emotes file as a list
        emote_file = 'emotes.json'
        try:
            with open(emote_file, 'r') as f:
                emote_data = json.load(f)
        except Exception:
            emote_data = []
        # Check for duplicates
        for entry in emote_data:
            if entry.get("command", "").lower() == emote_name.lower() or entry.get("emote", "") == emote_id:
                await self.highrise.send_whisper(user.id, f"Emote '{emote_name}' or ID '{emote_id}' already exists.")
                return
        # Add new emote
        emote_data.append({"command": emote_name, "emote": emote_id, "duration": duration})
        with open(emote_file, 'w') as f:
            json.dump(emote_data, f, indent=4)
        await self.highrise.send_whisper(user.id, f"✅ Successfully added emote '{emote_name}' with ID '{emote_id}'!")
        return
    # --- Remove Emote Command (for emotes (1).json) ---
    async def remove_emote(self, user: User, message: str) -> None:
        authorized_users = ["Mr__Sad", "Shinigami_souls", "CHIEF._"]
        if user.username not in authorized_users:
            await self.highrise.send_whisper(user.id, f"Sorry {user.username}, only the bot owner and creators can use this command.")
            return
        emote_identifier = message[8:].strip()
        if not emote_identifier:
            await self.highrise.send_whisper(user.id, "Usage: -rememo <emote_name_or_number>")
            return
        emote_file = 'emotes.json'
        try:
            with open(emote_file, 'r') as f:
                emote_data = json.load(f)
        except Exception:
            emote_data = []
        removed = False
        # Remove by number
        if emote_identifier.isdigit():
            idx = int(emote_identifier) - 1
            if 0 <= idx < len(emote_data):
                removed_emote = emote_data.pop(idx)
                removed = True
        else:
            # Remove by command name (case-insensitive)
            for i, entry in enumerate(emote_data):
                if entry.get("command", "").lower() == emote_identifier.lower():
                    removed_emote = emote_data.pop(i)
                    removed = True
                    break
        if removed:
            with open(emote_file, 'w') as f:
                json.dump(emote_data, f, indent=4)
            await self.highrise.send_whisper(user.id, f"Successfully removed emote '{emote_identifier}'.")
        else:
            await self.highrise.send_whisper(user.id, f"Emote '{emote_identifier}' not found.")
        return

    async def start_emote_dance_loop(self) -> None:
        """Start continuous emote loop with configurable emotes"""
        # Wait for bot to fully initialize
        await asyncio.sleep(1)

        # Configurable emote list - try each emote until one works
        emote_list = [
            ("dance-floss", 24),      # Floating emote
            ("sit-idle-cute", 15),   # Don't start now dance
            ("idle-space", 22),        # Bow emote
        ]

        working_emote = None
        working_duration = 1

        logger.info("🕺 Starting bot emote loop - testing available emotes...")

        # Test which emotes work for this bot
        for emote_name, duration in emote_list:
            try:
                await self.highrise.send_emote(emote_name)
                working_emote = emote_name
                working_duration = duration
                logger.info(f"✅ Found working emote: {emote_name} ({duration}s duration)")
                break
            except Exception as e:
                logger.debug(f"❌ Emote '{emote_name}' not available: {e}")
                continue

        if not working_emote:
            logger.warning("⚠️ No working emotes found - skipping emote loop")
            return

        # Start continuous loop with working emote
        while True:
            try:
                await self.highrise.send_emote(working_emote)
                logger.debug(f"🕺 Bot performed {working_emote} emote")
                await asyncio.sleep(working_duration)

            except Exception as e:
                logger.error(f"❌ Error in emote loop: {e}")
                await asyncio.sleep(10)
    async def run(self):
        bot_definition = __main__.BotDefinition(self, self.room_id, self.token)
        await __main__.main([bot_definition])


if __name__ == "__main__":
    room_id = "6947f7b6e5af272866bf0b77"  # Replace with your room ID
    token = "b099991eb68aa0170765b4dba136511a4972d76d66f9a17af0dfa20dc8842f91"
    bot = MyBot(room_id, token)
    asyncio.run(bot.run())  # Run the bot