from __future__ import annotations

import asyncio
import json
import threading
import time
from pathlib import Path

from core import confirm
from memory.config_manager import load_api_keys

RULES_PATH = Path(__file__).resolve().parent.parent / "config" / "discord_rules.json"

_client = None
_loop = None
_ready = threading.Event()
_lock = threading.Lock()
_last_reply: dict = {}


def _rules() -> dict:
    try:
        return json.loads(RULES_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"enabled": False, "rules": {}}


def _save(data: dict) -> None:
    RULES_PATH.parent.mkdir(parents=True, exist_ok=True)
    RULES_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _start() -> None:
    global _client, _loop
    with _lock:
        if _client is not None and not _client.is_closed() and _ready.is_set():
            return
        import discord

        token = str(load_api_keys().get("discord_bot_token") or "").strip()
        if not token:
            raise RuntimeError("add discord_bot_token and discord_guild_id to config/api_keys.json")
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        client = discord.Client(intents=intents, allowed_mentions=discord.AllowedMentions.none())
        _ready.clear()
        failure = []

        @client.event
        async def on_ready():
            _ready.set()

        @client.event
        async def on_message(msg):
            data = _rules()
            if msg.author.bot or not data["enabled"]:
                return
            if msg.guild and client.user not in msg.mentions:
                return
            if time.time() - _last_reply.get(msg.author.id, 0) < 10:
                return
            text = msg.content.casefold()
            answer = next((a for k, a in data["rules"].items() if k != "*" and k in text), data["rules"].get("*"))
            if answer:
                _last_reply[msg.author.id] = time.time()
                await msg.reply(answer)

        def run():
            global _loop
            _loop = asyncio.new_event_loop()
            asyncio.set_event_loop(_loop)
            try:
                _loop.run_until_complete(client.start(token))
            except Exception as e:
                failure.append(e)
                _ready.set()

        _client = client
        threading.Thread(target=run, daemon=True, name="discord-bot").start()
        if not _ready.wait(25) or failure:
            _ready.clear()
            _client = None
            raise RuntimeError(str(failure[0]) if failure else "Discord did not answer in time")


def _call(coro_fn) -> str:
    try:
        _start()
        gid = int(load_api_keys().get("discord_guild_id") or 0)
        guild = _client.get_guild(gid)
        if guild is None:
            return "Discord: the bot is not in that server, check discord_guild_id."
        return asyncio.run_coroutine_threadsafe(coro_fn(guild), _loop).result(20)
    except Exception as e:
        return f"Discord error: {e}"


def _image_path(value: str) -> Path:
    """A full path, or a bare file name looked up in the usual folders."""
    path = Path(value).expanduser()
    if not path.is_file() and value and path.name == value:
        for folder in ("Downloads", "Pictures", "Desktop"):
            if (Path.home() / folder / value).is_file():
                path = Path.home() / folder / value
                break
    if path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".gif") or not path.is_file():
        raise ValueError(f"no PNG, JPG or GIF image found at '{value}'")
    if path.stat().st_size > 8 * 1024 * 1024:
        raise ValueError("the image is larger than 8 MB")
    return path


def _find(items, name: str, kind: str):
    key = name.strip().lstrip("#@").casefold()
    hits = [i for i in items if key in {str(getattr(i, a, "") or "").casefold() for a in ("name", "display_name", "global_name")}]
    if len(hits) != 1:
        raise ValueError(f"{len(hits)} {kind}s match '{name}', give the exact name")
    return hits[0]


async def _do(g, action: str, name: str, new: str, text: str, user: str) -> str:
    import discord

    if action == "list":
        chans = ", ".join(c.name for c in g.channels if not isinstance(c, discord.CategoryChannel))
        roles = ", ".join(r.name for r in g.roles if not r.is_default())
        return f"Channels: {chans}\nRoles: {roles or 'none'}"
    if action == "create_channel":
        await g.create_text_channel(name)
    elif action == "create_voice":
        await g.create_voice_channel(name)
    elif action == "rename_channel":
        await _find(g.channels, name, "channel").edit(name=new)
    elif action == "delete_channel":
        await _find(g.channels, name, "channel").delete()
    elif action == "set_server_icon":
        await g.edit(icon=_image_path(name).read_bytes())
    elif action == "create_role":
        await g.create_role(name=name, permissions=discord.Permissions.none())
    elif action == "delete_role":
        await _find(g.roles, name, "role").delete()
    elif action in ("give_role", "take_role"):
        member = _find(g.members, user, "member")
        role = _find(g.roles, name, "role")
        await (member.add_roles if action == "give_role" else member.remove_roles)(role)
    elif action == "say":
        await _find(g.text_channels, name, "channel").send(text)
    elif action == "bot_dm":
        await _find(g.members, user, "member").send(text)
    else:
        return f"Unknown Discord action: {action}"
    return f"Discord: {action} done."


def discord_control(parameters: dict, player=None) -> str:
    p = {k: str(parameters.get(k) or "").strip() for k in ("action", "name", "new_name", "text", "user")}
    action = p["action"].lower()

    if action.startswith("autoreply"):
        data = _rules()
        if action == "autoreply_add" and p["text"]:
            data["rules"][p["name"].casefold() or "*"] = p["text"]
            _save(data)
            return "Auto-reply rule saved. Turn auto-reply on to use it."
        if action == "autoreply_remove":
            data["rules"].pop(p["name"].casefold() or "*", None)
            _save(data)
            return "Auto-reply rule removed."
        if action in ("autoreply_on", "autoreply_off"):
            data["enabled"] = action == "autoreply_on"
            _save(data)
            if data["enabled"]:
                return _call(lambda g: asyncio.sleep(0, "Auto-reply is on."))
            return "Auto-reply is off."
        return json.dumps(data, ensure_ascii=False)

    def run() -> str:
        return _call(lambda g: _do(g, action, p["name"], p["new_name"], p["text"], p["user"]))

    if action == "set_server_icon":
        try:
            p["name"] = str(_image_path(p["name"]))
        except ValueError as e:
            return f"Discord error: {e}"

    if action in ("set_server_icon", "delete_channel", "delete_role", "give_role", "say", "bot_dm"):
        detail = " | ".join(v for v in (p["name"], p["user"], p["text"]) if v)
        return confirm.request(key="discord_control", title=f"Discord: {action}?", detail=detail, run=run)
    return run()


TOOL = {
    "name": "discord_control",
    "description": "Manages the user's own Discord server through their bot: server icon, channels, roles, posting, bot DMs and auto-replies. To message a friend from the user's own account use send_message with platform Discord instead.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "list | set_server_icon | create_channel | create_voice | rename_channel | delete_channel | create_role | delete_role | give_role | take_role | say | bot_dm | autoreply_add | autoreply_remove | autoreply_on | autoreply_off | autoreply_list"},
            "name": {"type": "STRING", "description": "Channel or role name; for set_server_icon the image path or file name; for autoreply the trigger word, empty means any message"},
            "new_name": {"type": "STRING", "description": "New channel name"},
            "text": {"type": "STRING", "description": "Message or auto-reply text"},
            "user": {"type": "STRING", "description": "Exact Discord username"},
        },
        "required": ["action"],
    },
    "handler": discord_control,
}

#by ASDcuber
