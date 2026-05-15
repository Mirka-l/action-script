import json
import os
import re
from datetime import datetime
import time

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib

import discord
from discord.ext import commands
from discord import app_commands
import subprocess
import shutil
import sys
import asyncio
import shlex

CONFIG_FILE = "config.toml"

DEFAULT_CONFIG = {
    "bot_prefix": "/",
    "data_file": "pins.json",
    "page_size": 5,
    "discord_token": "",
    "token_env_var": "DISCORD_BOT_TOKEN",
    "bot_owner_id": ""
}


def default_config_toml():
    lines = []
    for key, value in DEFAULT_CONFIG.items():
        if isinstance(value, str):
            lines.append(f'{key} = "{value}"')
        else:
            lines.append(f"{key} = {value}")
    return "\n".join(lines) + "\n"


def load_config():
    if not os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            f.write(default_config_toml())
        return DEFAULT_CONFIG.copy()
    with open(CONFIG_FILE, "rb") as f:
        config = tomllib.load(f)
    merged = DEFAULT_CONFIG.copy()
    merged.update(config)
    return merged


CONFIG = load_config()
DATA_FILE = CONFIG["data_file"]
PAGE_SIZE = CONFIG["page_size"]
BOT_PREFIX = CONFIG["bot_prefix"]
INTENTS = discord.Intents.default()
INTENTS.message_content = True

bot = commands.Bot(command_prefix=BOT_PREFIX, intents=INTENTS, help_command=None)

# Track bot session stats
bot_start_time = time.time()
commands_executed = 0


def load_pins():
    if not os.path.exists(DATA_FILE):
        return {"active": {}, "success": {}, "denied": {}}
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_pins(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def normalize_id(pin_id: str):
    return pin_id.strip()


def get_guild_key(interaction: discord.Interaction):
    if interaction.guild:
        return str(interaction.guild.id)
    return f"dm-{interaction.user.id}"


def find_pin_all(data, pin_id, guild_id=None):
    pin_id = normalize_id(pin_id)
    for status in ("active", "success", "denied"):
        pin = data.get(status, {}).get(pin_id)
        if not pin:
            continue
        if guild_id is None or pin.get("guild_id") == guild_id:
            return status, pin
    return None, None


def filter_pins(data, guild_id=None, head=None, all_status=False):
    statuses = ("active", "success", "denied") if all_status else ("active",)
    result = []
    for status in statuses:
        for pin in data.get(status, {}).values():
            if guild_id and pin.get("guild_id") != guild_id:
                continue
            if head and pin.get("head", "").lower() != head.lower():
                continue
            result.append(pin)
    return result


def sort_pins(pins, all_status=False):
    if all_status:
        order = {"active": 0, "success": 1, "denied": 2}
        return sorted(pins, key=lambda p: (p.get("head", "").lower(), order.get(p.get("status"), 3), -p["level"], p["id"]))
    return sorted(pins, key=lambda p: (p.get("head", "").lower(), -p["level"], p["id"]))


def format_pin(pin):
    status = pin["status"]
    created = pin.get("created_at")
    level = pin["level"]
    title = pin.get("title", "[без текста]")
    link = pin.get("message_link")
    note = pin.get("note", "")
    success_at = pin.get("success_at")
    denied_at = pin.get("denied_at")

    result = f"ID: {pin['id']} | lvl {level} | {status}\n{title}"
    if link:
        result += f"\nСсылка: {link}"
    if note:
        result += f"\nКомментарий: {note}"
    if created:
        result += f"\nСоздан: {created}"
    if success_at:
        result += f"\nВыполнен: {success_at}"
    if denied_at:
        result += f"\nПровален: {denied_at}"
    result += f"\nАвтор: {pin['author_name']}"
    return result


def build_list_embed(items, title, page, all_status=False):
    lines = []
    for pin in items:
        head_part = f"[{pin['head']}] " if pin.get("head") else ""
        status_part = f"[{pin['status']}] " if all_status else ""
        link_part = f" | [ссылка]({pin['message_link']})" if pin.get("message_link") else ""
        lines.append(f"**{pin['id']}** {head_part}{status_part}lvl {pin['level']} {link_part}— {pin['title'][:80]}")

    if not lines:
        lines = ["Список пуст."]

    start = (page - 1) * PAGE_SIZE
    end = start + PAGE_SIZE
    page_content = lines[start:end]
    total_pages = max(1, (len(lines) + PAGE_SIZE - 1) // PAGE_SIZE)
    description = "\n".join(page_content)
    footer = f"Страница {page}/{total_pages} | Всего пинов: {len(lines)}"

    embed = discord.Embed(title=title, description=description, color=0x00AAFF)
    embed.set_footer(text=footer)
    return embed


def build_message_link(guild_id, channel_id, message_id):
    return f"https://discord.com/channels/{guild_id}/{channel_id}/{message_id}"


@bot.event
async def on_ready():
    print(f" Бот готов: {bot.user}")
    print(f" Синхронизация slash команд...")
    try:
        synced = await bot.tree.sync()
        print(f" Синхронизировано {len(synced)} slash команд.")
    except Exception as e:
        print(f" Ошибка синхронизации команд: {e}")
    print(f" Серверов: {len(bot.guilds)}")


@bot.event
async def on_message(message):
    """Обработчик для всех сообщений"""
    if message.author == bot.user:
        return


@bot.tree.command(name="status", description="Показать статус бота")
async def status_command(interaction: discord.Interaction):
    """Show bot status: uptime and command count."""
    global bot_start_time, commands_executed
    commands_executed += 1
    
    uptime_seconds = int(time.time() - bot_start_time)
    hours = uptime_seconds // 3600
    minutes = (uptime_seconds % 3600) // 60
    seconds = uptime_seconds % 60
    
    uptime_str = f"{hours}ч {minutes}м {seconds}с"
    
    embed = discord.Embed(
        title="Статус бота",
        color=0x00AA00
    )
    embed.add_field(name="Статус", value="Бот запущен", inline=False)
    embed.add_field(name="Время в сессии", value=uptime_str, inline=False)
    embed.add_field(name="Команд выполнено", value=str(commands_executed), inline=False)
    embed.set_footer(text=f"Версия discord.py: {discord.__version__}")
    
    await interaction.response.send_message(embed=embed)



@bot.tree.command(name="help", description="Краткая справка по командам")
async def help_command(interaction: discord.Interaction):
    global commands_executed
    commands_executed += 1
    text = (
        "**Команды пинов:**\n\n"
        "`/pin` - создать пин\n"
        "`/pin-list` - список активных пинов\n"
        "`/pin-id` - показать конкретный пин\n"
        "`/unpin` - удалить активный пин\n"
        "`/pin-success` - пометить пин выполненным\n"
        "`/pin-denied` - пометить пин проваленным\n"
        "`/pin-success-list` - список выполненных пинов\n"
        "`/pin-denied-list` - список проваленных пинов\n"
        "`/pin-level` - изменить уровень важности пина\n"
        "`/pin-reverse` - вернуть пин в активные\n"
        "`/pin-info` - подробная справка\n"
    )
    await interaction.response.send_message(text, ephemeral=False)


@bot.tree.command(name="pin-info", description="Подробная справка по всем командам")
async def pin_info_command(interaction: discord.Interaction):
    global commands_executed
    commands_executed += 1
    text = """**📋 ПОЛНАЯ СПРАВКА ПО КОМАНДАМ**

**1. СОЗДАНИЕ ПИНОВ**
`/pin id:<id> lvl:<1-10> [note:<текст>] [head:<раздел>]`
  • Создает новый пин
  • **Параметры:**
    - `id` (обязательный) - уникальный ID пина
    - `lvl` (обязательный) - уровень важности 1-10
    - `note` (опциональный) - комментарий к пину
    - `head` (опциональный) - раздел или хед для фильтрации

**2. ПРОСМОТР ПИНОВ**
`/pin-list [page:<n>] [head:<раздел>] [all:<true|false>]` - активные пины или все статусы
`/pin-note <id> note:<текст>` - изменить заметку пина

`/pin-id <id>` - информация о пине
`/pin-success-list [page:<n>]` - выполненные пины
`/pin-denied-list [page:<n>]` - проваленные пины

**3. ИЗМЕНЕНИЕ СТАТУСА**
`/pin-success <id>` - пометить как выполненный
`/pin-denied <id>` - пометить как проваленный
`/pin-reverse <id>` - вернуть в активные

**4. РЕДАКТИРОВАНИЕ**
`/pin-level <id> lvl:<1-10>` - изменить важность
`/unpin <id>` - удалить пин
"""
    await interaction.response.send_message(text, ephemeral=False)



@bot.tree.command(name="pin", description="Создать новый пин")
@app_commands.describe(
    id="Уникальный ID пина",
    lvl="Уровень важности (1-10)",
    note="Комментарий к пину (опционально)",
    head="Раздел или хед для пина (опционально)"
)
async def pin_command(
    interaction: discord.Interaction,
    id: str,
    lvl: int,
    note: str = None,
    head: str = None
):
    global commands_executed
    commands_executed += 1
    if not 1 <= lvl <= 10:
        await interaction.response.send_message("Уровень должен быть от 1 до 10.", ephemeral=True)
        return

    data = load_pins()
    pin_id = normalize_id(id)
    guild_id = get_guild_key(interaction)

    if not re.match(r"^[A-Za-z0-9_-]+$", pin_id):
        await interaction.response.send_message("ID может содержать только буквы, цифры, подчеркивание и дефис.", ephemeral=True)
        return

    if find_pin_all(data, pin_id, guild_id=guild_id)[0] is not None:
        await interaction.response.send_message(f"Пин с ID `{pin_id}` уже существует в этом сервере.", ephemeral=True)
        return

    title = note or "[без текста]"
    message_link = None

    now = datetime.utcnow().isoformat(timespec="seconds") + "Z"
    pin = {
        "id": pin_id,
        "level": lvl,
        "status": "active",
        "created_at": now,
        "updated_at": now,
        "success_at": None,
        "denied_at": None,
        "author_id": str(interaction.user.id),
        "author_name": interaction.user.display_name,
        "guild_id": guild_id,
        "head": head or "",
        "title": title,
        "message_link": message_link,
        "note": note or "",
    }

    data["active"][pin_id] = pin
    save_pins(data)
    await interaction.response.send_message(
        f"Пин `{pin_id}` создан. Уровень: {lvl}, Автор: {interaction.user.display_name}",
        ephemeral=False
    )


@bot.tree.command(name="pin-list", description="Список активных пинов")
@app_commands.describe(
    page="Номер страницы (по умолчанию 1)",
    head="Фильтр по хэду",
    all_="Показать все статусы"
)
@app_commands.rename(all_="all")
async def pin_list_command(interaction: discord.Interaction, page: int = 1, head: str = None, all_: bool = False):
    global commands_executed
    commands_executed += 1
    data = load_pins()
    guild_id = get_guild_key(interaction)
    pins = filter_pins(data, guild_id=guild_id, head=head, all_status=all_)
    pins = sort_pins(pins, all_status=all_)

    page = max(1, page)
    title = "Все пины" if all_ else "Активные пины"
    if head:
        title = f"{title} — {head}"
    embed = build_list_embed(pins, title, page, all_status=all_)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="pin-id", description="Показать информацию о пине")
@app_commands.describe(id="ID пина")
async def pin_id_command(interaction: discord.Interaction, id: str):
    global commands_executed
    commands_executed += 1
    data = load_pins()
    guild_id = get_guild_key(interaction)
    status, pin = find_pin_all(data, id, guild_id=guild_id)
    if not pin:
        await interaction.response.send_message(f"Пин `{id}` не найден.", ephemeral=True)
        return
    embed = discord.Embed(title=f"Пин {pin['id']}", description=format_pin(pin), color=0x00FFAA)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="unpin", description="Удалить активный пин")
@app_commands.describe(id="ID пина для удаления")
async def unpin_command(interaction: discord.Interaction, id: str):
    global commands_executed
    commands_executed += 1
    data = load_pins()
    guild_id = get_guild_key(interaction)
    status, pin = find_pin_all(data, id, guild_id=guild_id)
    if not pin:
        await interaction.response.send_message(f"Пин `{id}` не найден.", ephemeral=True)
        return
    if status != "active":
        await interaction.response.send_message("Можно удалить только активный пин.", ephemeral=True)
        return
    del data["active"][id]
    save_pins(data)
    await interaction.response.send_message(f"Пин `{id}` удален.", ephemeral=False)


@bot.tree.command(name="pin-success", description="Пометить пин как выполненный")
@app_commands.describe(id="ID пина")
async def pin_success_command(interaction: discord.Interaction, id: str):
    global commands_executed
    commands_executed += 1
    data = load_pins()
    guild_id = get_guild_key(interaction)
    status, pin = find_pin_all(data, id, guild_id=guild_id)
    if not pin:
        await interaction.response.send_message(f"Пин `{id}` не найден.", ephemeral=True)
        return
    if status != "active":
        await interaction.response.send_message("Только активный пин можно пометить как выполненный.", ephemeral=True)
        return
    now = datetime.utcnow().isoformat(timespec="seconds") + "Z"
    pin["status"] = "success"
    pin["updated_at"] = now
    if not pin.get("success_at"):
        pin["success_at"] = now
    data["success"][id] = pin
    del data["active"][id]
    save_pins(data)
    await interaction.response.send_message(f"Пин `{id}` помечен как выполненный.", ephemeral=False)


@bot.tree.command(name="pin-denied", description="Пометить пин как проваленный")
@app_commands.describe(id="ID пина")
async def pin_denied_command(interaction: discord.Interaction, id: str):
    global commands_executed
    commands_executed += 1
    data = load_pins()
    status, pin = find_pin_all(data, id)
    if not pin:
        await interaction.response.send_message(f"Пин `{id}` не найден.", ephemeral=True)
        return
    if status != "active":
        await interaction.response.send_message("Только активный пин можно пометить как проваленный.", ephemeral=True)
        return
    now = datetime.utcnow().isoformat(timespec="seconds") + "Z"
    pin["status"] = "denied"
    pin["updated_at"] = now
    if not pin.get("denied_at"):
        pin["denied_at"] = now
    data["denied"][id] = pin
    del data["active"][id]
    save_pins(data)
    await interaction.response.send_message(f"Пин `{id}` помечен как проваленный.", ephemeral=False)


@bot.tree.command(name="pin-success-list", description="Список выполненных пинов")
@app_commands.describe(page="Номер страницы (по умолчанию 1)")
async def pin_success_list_command(interaction: discord.Interaction, page: int = 1):
    global commands_executed
    commands_executed += 1
    data = load_pins()
    guild_id = get_guild_key(interaction)
    pins = filter_pins(data, guild_id=guild_id, all_status=True)
    pins = [pin for pin in pins if pin.get("status") == "success"]
    pins = sort_pins(pins, all_status=False)
    
    page = max(1, page)
    embed = build_list_embed(pins, "Выполненные пины", page)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="pin-denied-list", description="Список проваленных пинов")
@app_commands.describe(page="Номер страницы (по умолчанию 1)")
async def pin_denied_list_command(interaction: discord.Interaction, page: int = 1):
    global commands_executed
    commands_executed += 1
    data = load_pins()
    guild_id = get_guild_key(interaction)
    pins = filter_pins(data, guild_id=guild_id, all_status=True)
    pins = [pin for pin in pins if pin.get("status") == "denied"]
    pins = sort_pins(pins, all_status=False)
    
    page = max(1, page)
    embed = build_list_embed(pins, "Проваленные пины", page)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="pin-note", description="Изменить текст заметки пина")
@app_commands.describe(
    id="ID пина",
    note="Новый текст заметки"
)
async def pin_note_command(interaction: discord.Interaction, id: str, note: str):
    global commands_executed
    commands_executed += 1
    data = load_pins()
    guild_id = get_guild_key(interaction)
    status, pin = find_pin_all(data, id, guild_id=guild_id)
    if not pin:
        await interaction.response.send_message(f"Пин `{id}` не найден.", ephemeral=True)
        return
    pin["note"] = note
    pin["title"] = note or pin.get("title", "[без текста]")
    pin["updated_at"] = datetime.utcnow().isoformat(timespec="seconds") + "Z"
    data[status][id] = pin
    save_pins(data)
    await interaction.response.send_message(f"Заметка пина `{id}` обновлена.", ephemeral=False)


@bot.tree.command(name="pin-level", description="Изменить уровень важности пина")
@app_commands.describe(
    id="ID пина",
    lvl="Новый уровень важности (1-10)"
)
async def pin_level_command(interaction: discord.Interaction, id: str, lvl: int):
    global commands_executed
    commands_executed += 1
    if not 1 <= lvl <= 10:
        await interaction.response.send_message("Уровень должен быть от 1 до 10.", ephemeral=True)
        return
    
    data = load_pins()
    guild_id = get_guild_key(interaction)
    status, pin = find_pin_all(data, id, guild_id=guild_id)
    if not pin:
        await interaction.response.send_message(f"Пин `{id}` не найден.", ephemeral=True)
        return
    if status != "active":
        await interaction.response.send_message("Уровень можно менять только для активных пинов.", ephemeral=True)
        return
    
    pin["level"] = lvl
    pin["updated_at"] = datetime.utcnow().isoformat(timespec="seconds") + "Z"
    data["active"][id] = pin
    save_pins(data)
    await interaction.response.send_message(f"Уровень пина `{id}` изменен на {lvl}.", ephemeral=False)


@bot.tree.command(name="pin-reverse", description="Вернуть пин в активные")
@app_commands.describe(id="ID пина для возврата")
async def pin_reverse_command(interaction: discord.Interaction, id: str):
    global commands_executed
    commands_executed += 1
    data = load_pins()
    guild_id = get_guild_key(interaction)
    status, pin = find_pin_all(data, id, guild_id=guild_id)
    if not pin:
        await interaction.response.send_message(f"Пин `{id}` не найден.", ephemeral=True)
        return
    if status == "active":
        await interaction.response.send_message("Пин уже находится в активном списке.", ephemeral=True)
        return
    
    pin["status"] = "active"
    pin["updated_at"] = datetime.utcnow().isoformat(timespec="seconds") + "Z"
    data["active"][id] = pin
    del data[status][id]
    save_pins(data)
    await interaction.response.send_message(f"Пин `{id}` возвращен в активные.", ephemeral=False)


@bot.tree.command(name="update", description="Обновить репозиторий и перезапустить бота")
async def update_command(interaction: discord.Interaction):
    """Run update.sh, then attempt to restart the service or the bot process."""
    global commands_executed
    commands_executed += 1
    
    # Permission check: require administrator in guild or BOT_OWNER_ID config match
    allowed = False
    owner_cfg = CONFIG.get("bot_owner_id")
    try:
        if owner_cfg and str(interaction.user.id) == str(owner_cfg):
            allowed = True
    except Exception:
        pass

    if interaction.guild:
        perms = interaction.user.guild_permissions
        if getattr(perms, "administrator", False):
            allowed = True

    if not allowed:
        await interaction.response.send_message("Недостаточно прав для выполнения этой команды.", ephemeral=True)
        return

    await interaction.response.defer(ephemeral=True)
    await interaction.followup.send("Запускаю обновление репозитория...")

    repo_dir = os.path.dirname(__file__)
    update_script = os.path.join(repo_dir, "update.sh")

    if not os.path.exists(update_script):
        await interaction.followup.send("Скрипт update.sh не найден в репозитории.", ephemeral=True)
        return

    # Run update script
    try:
        # use bash to run the script to preserve behavior from update.sh
        proc = await asyncio.create_subprocess_shell(
            f"bash {shlex.quote(update_script)}",
            cwd=repo_dir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        stdout, _ = await proc.communicate()
        out = stdout.decode(errors="ignore") if stdout else ""
    except Exception as e:
        await interaction.followup.send(f"Ошибка при выполнении update.sh: {e}", ephemeral=True)
        return

    # Try to restart systemd service if available
    if shutil.which("systemctl"):
        try:
            res = subprocess.run(["systemctl", "restart", "pin_bot.service"], cwd=repo_dir, capture_output=True, text=True, timeout=30)
            if res.returncode == 0:
                await interaction.followup.send("Обновление выполнено, systemd-сервис перезапущен.\nВывод:\n" + (out[:1800] or "(без вывода)"))
                return
            else:
                await interaction.followup.send("Обновление выполнено, но перезапустить systemd-сервис не удалось:\n" + (res.stderr or str(res)) + "\nВывод update:\n" + (out[:1200] or "(без вывода)"))
        except Exception as e:
            await interaction.followup.send(f"Ошибка при попытке вызвать systemctl: {e}\nВывод update:\n" + (out[:1200] or "(без вывода)"))

    # Fallback: restart the running Python process (in-process restart)
    await interaction.followup.send("Обновление выполнено. Перезапускаю процесс бота (fallback).\nВывод update:\n" + (out[:1600] or "(без вывода)"))
    await asyncio.sleep(1)
    try:
        os.execv(sys.executable, [sys.executable] + sys.argv)
    except Exception as e:
        # If execv fails, just exit and hope an external service restarts it
        await interaction.followup.send(f"Не удалось выполнить execv: {e}. Выхожу из процесса.")
        sys.exit(0)


if __name__ == "__main__":
    TOKEN = CONFIG.get("discord_token") or os.environ.get(CONFIG.get("token_env_var", "DISCORD_BOT_TOKEN"))
    if not TOKEN:
        print(
            "Установите токен в config.toml (discord_token) или переменную окружения "
            f"{CONFIG.get('token_env_var', 'DISCORD_BOT_TOKEN')}"
        )
    else:
        bot.run(TOKEN)
