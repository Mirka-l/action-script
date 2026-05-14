import json
import os
import re
from datetime import datetime

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib

import discord
from discord.ext import commands
from discord import app_commands

CONFIG_FILE = "config.toml"

DEFAULT_CONFIG = {
    "bot_prefix": "/",
    "data_file": "pins.json",
    "page_size": 5,
    "discord_token": "",
    "token_env_var": "DISCORD_BOT_TOKEN"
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


def find_pin_all(data, pin_id):
    pin_id = normalize_id(pin_id)
    for status in ("active", "success", "denied"):
        if pin_id in data.get(status, {}):
            return status, data[status][pin_id]
    return None, None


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


def build_list_embed(items, title, page):
    lines = []
    for pin in items:
        link_part = f" | [ссылка]({pin['message_link']})" if pin.get("message_link") else ""
        lines.append(f"**{pin['id']}** lvl {pin['level']} {link_part} — {pin['title'][:80]}")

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



@bot.tree.command(name="help", description="Краткая справка по командам")
async def help_command(interaction: discord.Interaction):
    text = (
        "**Команды пинов:**\n\n"
        "`/pin` - закрепить пин на ответное сообщение\n"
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
    text = """**📋 ПОЛНАЯ СПРАВКА ПО КОМАНДАМ**

**1. СОЗДАНИЕ ПИНОВ**
`/pin id:<id> lvl:<1-10> [note:<текст>]`
  • Создает новый пин
  • **Параметры:**
    - `id` (обязательный) - уникальный ID пина
    - `lvl` (обязательный) - уровень важности 1-10
    - `note` (опциональный) - комментарий к пину
  •  Пин хранится только с текстом заметки, без привязки к сообщению

**2. ПРОСМОТР ПИНОВ**
`/pin-list [page:<n>]` - активные пины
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
    note="Комментарий к пину (опционально)"
)
async def pin_command(
    interaction: discord.Interaction,
    id: str,
    lvl: int,
    note: str = None
):
    if not 1 <= lvl <= 10:
        await interaction.response.send_message("Уровень должен быть от 1 до 10.", ephemeral=True)
        return

    data = load_pins()
    pin_id = normalize_id(id)
    
    if not re.match(r"^[A-Za-z0-9_-]+$", pin_id):
        await interaction.response.send_message("ID может содержать только буквы, цифры, подчеркивание и дефис.", ephemeral=True)
        return

    if find_pin_all(data, pin_id)[0] is not None:
        await interaction.response.send_message(f"Пин с ID `{pin_id}` уже существует.", ephemeral=True)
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
@app_commands.describe(page="Номер страницы (по умолчанию 1)")
async def pin_list_command(interaction: discord.Interaction, page: int = 1):
    data = load_pins()
    pins = list(data.get("active", {}).values())
    pins.sort(key=lambda p: p["level"])
    
    page = max(1, page)
    embed = build_list_embed(pins, "Активные пины", page)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="pin-id", description="Показать информацию о пине")
@app_commands.describe(id="ID пина")
async def pin_id_command(interaction: discord.Interaction, id: str):
    data = load_pins()
    status, pin = find_pin_all(data, id)
    if not pin:
        await interaction.response.send_message(f"Пин `{id}` не найден.", ephemeral=True)
        return
    embed = discord.Embed(title=f"Пин {pin['id']}", description=format_pin(pin), color=0x00FFAA)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="unpin", description="Удалить активный пин")
@app_commands.describe(id="ID пина для удаления")
async def unpin_command(interaction: discord.Interaction, id: str):
    data = load_pins()
    status, pin = find_pin_all(data, id)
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
    data = load_pins()
    status, pin = find_pin_all(data, id)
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
    data = load_pins()
    pins = list(data.get("success", {}).values())
    pins.sort(key=lambda p: (p.get("updated_at", ""), p["level"]))
    
    page = max(1, page)
    embed = build_list_embed(pins, "Выполненные пины", page)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="pin-denied-list", description="Список проваленных пинов")
@app_commands.describe(page="Номер страницы (по умолчанию 1)")
async def pin_denied_list_command(interaction: discord.Interaction, page: int = 1):
    data = load_pins()
    pins = list(data.get("denied", {}).values())
    pins.sort(key=lambda p: (p.get("updated_at", ""), p["level"]))
    
    page = max(1, page)
    embed = build_list_embed(pins, "Проваленные пины", page)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="pin-level", description="Изменить уровень важности пина")
@app_commands.describe(
    id="ID пина",
    lvl="Новый уровень важности (1-10)"
)
async def pin_level_command(interaction: discord.Interaction, id: str, lvl: int):
    if not 1 <= lvl <= 10:
        await interaction.response.send_message("Уровень должен быть от 1 до 10.", ephemeral=True)
        return
    
    data = load_pins()
    status, pin = find_pin_all(data, id)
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
    data = load_pins()
    status, pin = find_pin_all(data, id)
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


if __name__ == "__main__":
    TOKEN = CONFIG.get("discord_token") or os.environ.get(CONFIG.get("token_env_var", "DISCORD_BOT_TOKEN"))
    if not TOKEN:
        print(
            "Установите токен в config.toml (discord_token) или переменную окружения "
            f"{CONFIG.get('token_env_var', 'DISCORD_BOT_TOKEN')}"
        )
    else:
        bot.run(TOKEN)
