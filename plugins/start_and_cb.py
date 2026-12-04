import random, asyncio, datetime, pytz, time, psutil, shutil

from pyrogram import Client, filters
from pyrogram.errors import MessageNotModified, FloodWait
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, ForceReply, CallbackQuery

from helper import ui  # noqa: F401  (small caps + coloured buttons layer)
from helper.database import unrated_coder
from config import Config, Txt
from helper.utils import humanbytes
from plugins import __version__ as _bot_version_
from plugins.file_rename import upload_doc, RUNNING_JOBS, USER_QUEUES

image_counter = 0

UPDATE_CHANNEL = "https://t.me/Unrated_Coder"

# colours: primary = blue | success = green | danger = red
B = InlineKeyboardButton


def start_markup(client):
    rows = [
        [B("about", callback_data="about", style="primary"),
         B("help", callback_data="help", style="primary")],
        [B("join update channel", url=UPDATE_CHANNEL, style="success")],
    ]
    if getattr(client, "premium", True):
        rows.append([B("upgrade to premium", callback_data="upgrade", style="success")])
    return InlineKeyboardMarkup(rows)


def help_markup():
    return InlineKeyboardMarkup([
        [B("thumbnail", callback_data="thumbnail", style="primary"),
         B("caption", callback_data="caption", style="success")],
        [B("prefix & suffix", callback_data="custom_file_name", style="primary")],
        [B("metadata", callback_data="digital_meta_data", style="success")],
        [B("back", callback_data="start", style="danger")],
    ])


def about_markup():
    return InlineKeyboardMarkup([
        [B("source code", callback_data="dev", style="success")],
        [B("back", callback_data="start", style="danger"),
         B("status", callback_data="bot_status", style="primary")],
    ])


def back_markup(to):
    return InlineKeyboardMarkup([[B("back", callback_data=to, style="danger")]])


upgrade_button = InlineKeyboardMarkup([
    [B("claim 12h free trial", callback_data="give_trial", style="success")],
    [B("back", callback_data="start", style="danger"),
     B("close", callback_data="close", style="danger")],
])
upgrade_trial_button = upgrade_button


async def _edit(query, text, markup):
    """edit the menu message - works for both photo (caption) and text messages."""
    msg = query.message
    try:
        if msg.photo or msg.video or msg.document or msg.animation:
            await msg.edit_caption(caption=text, reply_markup=markup)
        else:
            await msg.edit_text(text, reply_markup=markup, disable_web_page_preview=True)
    except MessageNotModified:
        pass


@Client.on_message(filters.private & filters.command("start"))
async def start(client, message):
    global image_counter
    user = message.from_user
    await unrated_coder.add_user(client, message)

    markup = start_markup(client)
    if Config.IMAGE_URL and len(Config.IMAGE_URL) > 0:
        pic = Config.IMAGE_URL[image_counter % len(Config.IMAGE_URL)]
        image_counter += 1
        await message.reply_photo(pic, caption=Txt.START_TXT.format(user.mention), reply_markup=markup)
    else:
        await message.reply_text(text=Txt.START_TXT.format(user.mention), reply_markup=markup, disable_web_page_preview=True)


@Client.on_message(filters.private & filters.command("myplan"))
async def myplan(client, message):
    if not client.premium:
        return await message.reply_text(Txt.PREMIUM_FREE, quote=True)

    user_id = message.from_user.id
    user = message.from_user.mention
    
    if await unrated_coder.has_premium_access(user_id):
        data = await unrated_coder.get_user(user_id)
        expiry = data.get("expiry_time")
        if isinstance(expiry, datetime.datetime):
            time_left = expiry - datetime.datetime.now()
            days = time_left.days
            hours, remainder = divmod(time_left.seconds, 3600)
            minutes, seconds = divmod(remainder, 60)
            time_left_str = f"{days} days, {hours} hrs, {minutes} mins"
            expiry_str_in_ist = expiry.strftime("%d-%m-%Y %I:%M:%S %p")
        else:
            time_left_str = "N/A"
            expiry_str_in_ist = str(expiry)

        text = f"☞ <b><u>𝑈𝑠𝑒𝑟 𝐷𝑒𝑡𝑎𝑖𝑙𝑠 —</u></b>\n<blockquote><b>• 𝑈𝑠𝑒𝑟 : {user}\n• 𝑈𝑠𝑒𝑟 𝐼𝐷 : <code>{user_id}</code>\n"

        if client.uploadlimit:
            await unrated_coder.reset_uploadlimit_access(user_id)
            user_data = await unrated_coder.get_user_data(user_id)
            limit = user_data.get('uploadlimit', 0)
            used = user_data.get('used_limit', 0)
            remain = int(limit) - int(used)
            if remain < 0:
                remain = 0
            usertype = user_data.get('usertype', "Free")

            text += f"• 𝑃𝑙𝑎𝑛 : {usertype}\n• 𝐷𝑎𝑖𝑙𝑦 𝐿𝑖𝑚𝑖𝑡 : {humanbytes(limit)}\n• 𝑈𝑠𝑒𝑑 𝑇𝑜𝑑𝑎𝑦 : {humanbytes(used)}\n• 𝑅𝑒𝑚𝑎𝑖𝑛𝑖𝑛𝑔 : {humanbytes(remain)}\n"

        text += f"• 𝑇𝑖𝑚𝑒 𝐿𝑒𝑓𝑡 : {time_left_str}\n• 𝐸𝑥𝑝𝑖𝑟𝑦 𝐷𝑎𝑡𝑒 : {expiry_str_in_ist}</b></blockquote>"

        await message.reply_text(text, quote=True)

    else:
        if client.uploadlimit:
            user_data = await unrated_coder.get_user_data(user_id)
            limit = user_data.get('uploadlimit', 0)
            used = user_data.get('used_limit', 0)
            remain = int(limit) - int(used)
            type = user_data.get('usertype', "Free")

            text = f"<blockquote><b>𝑈𝑠𝑒𝑟: {user}\n𝑈𝑠𝑒𝑟 𝐼𝐷: <code>{user_id}</code>\n𝑃𝑙𝑎𝑛: {type}\n𝐷𝑎𝑖𝑙𝑦 𝑢𝑝𝑙𝑜𝑎𝑑 𝑙𝑖𝑚𝑖𝑡: {humanbytes(limit)}\n𝑇𝑜𝑑𝑎𝑦 𝑢𝑠𝑒𝑑: {humanbytes(used)}\n𝑅𝑒𝑚𝑎𝑖𝑛: {humanbytes(remain)}\n𝐸𝑥𝑝𝑖𝑟𝑒𝑑 𝑑𝑎𝑡𝑒: 𝑙𝑖𝑓𝑒𝑡𝑖𝑚𝑒</b></blockquote>\n• 𝐼𝑓 𝑦𝑜𝑢 𝑤𝑎𝑛𝑡 𝑡𝑜 𝑡𝑎𝑘𝑒 𝑝𝑟𝑒𝑚𝑖𝑢𝑚 𝑡ℎ𝑒𝑛 𝑐𝑙𝑖𝑐𝑘 𝑜𝑛 𝑏𝑒𝑙𝑜𝑤 𝑏𝑢𝑡𝑡𝑜𝑛 👇"

            await message.reply_text(text, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("💸 ᴄʜᴇᴄᴋᴏᴜᴛ ᴘʀᴇᴍɪᴜᴍ ᴘʟᴀɴꜱ 💸", callback_data='upgrade')]]), quote=True)

        else:
            m=await message.reply_sticker("CAACAgIAAxkBAAIBTGVjQbHuhOiboQsDm35brLGyLQ28AAJ-GgACglXYSXgCrotQHjibHgQ")
            await message.reply_text(f"ʜᴇʏ {user},\n\nʏᴏᴜ ᴅᴏ ɴᴏᴛ ʜᴀᴠᴇ ᴀɴʏ ᴀᴄᴛɪᴠᴇ ᴘʀᴇᴍɪᴜᴍ ᴘʟᴀɴs, ɪꜰ ʏᴏᴜ ᴡᴀɴᴛ ᴛᴏ ᴛᴀᴋᴇ ᴘʀᴇᴍɪᴜᴍ ᴛʜᴇɴ ᴄʟɪᴄᴋ ᴏɴ ʙᴇʟᴏᴡ ʙᴜᴛᴛᴏɴ 👇",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("💸 ᴄʜᴇᴄᴋᴏᴜᴛ ᴘʀᴇᴍɪᴜᴍ ᴘʟᴀɴꜱ 💸", callback_data='upgrade')]]))			 
            await asyncio.sleep(2)
            await m.delete()

@Client.on_message(filters.private & filters.command("plans"))
async def plans(client, message):
    if not client.premium:
        return await message.reply_text(Txt.PREMIUM_FREE, quote=True)

    user = message.from_user
    upgrade_msg = Txt.UPGRADE_PLAN.format(user.mention) if client.uploadlimit else Txt.UPGRADE_PREMIUM.format(user.mention)
    await message.reply_text(text=upgrade_msg, reply_markup=upgrade_button, disable_web_page_preview=True)


@Client.on_callback_query()
async def cb_handler(client, query: CallbackQuery):
    data = query.data
    try:
        await query.answer()
    except Exception:
        pass

    if data == "start":
        await _edit(query, Txt.START_TXT.format(query.from_user.mention), start_markup(client))

    elif data == "help":
        await _edit(query, Txt.HELP_TXT, help_markup())

    elif data == "about":
        await _edit(query, Txt.ABOUT_TXT.format(botname=client.mention, version=_bot_version_), about_markup())

    elif data in ("upgrade", "plans"):
        if not client.premium:
            return await _edit(query, Txt.PREMIUM_FREE, back_markup("start"))
        user = query.from_user
        upgrade_msg = Txt.UPGRADE_PLAN.format(user.mention) if client.uploadlimit else Txt.UPGRADE_PREMIUM.format(user.mention)
        await _edit(query, upgrade_msg, upgrade_button)

    elif data == "give_trial":
        if not client.premium:
            return await _edit(query, Txt.PREMIUM_FREE, back_markup("start"))
        await query.message.delete()
        free_trial_status = await unrated_coder.get_free_trial_status(query.from_user.id)
        if not free_trial_status:
            await unrated_coder.give_free_trial(query.from_user.id)
            new_text = "**your premium trial has been added for 12 hours.\n\nyou can use free trial for 12 hours from now 😀**"
        else:
            new_text = "**🤣 you already used free trial, no more free trial. please buy subscription here are our 👉 /plans**"
        await client.send_message(query.from_user.id, text=new_text)

    elif data == "thumbnail":
        await _edit(query, Txt.THUMBNAIL, back_markup("help"))

    elif data == "caption":
        await _edit(query, Txt.CAPTION, back_markup("help"))

    elif data == "custom_file_name":
        await _edit(query, Txt.CUSTOM_FILE_NAME, back_markup("help"))

    elif data == "digital_meta_data":
        await _edit(query, Txt.METADATA, back_markup("help"))

    elif data == "dev":
        await _edit(query, Txt.DEV_TXT, back_markup("about"))

    elif data == "bot_status":
        total_users = await unrated_coder.total_users_count()
        if client.premium:
            total_premium_users = await unrated_coder.total_premium_users_count()
        else:
            total_premium_users = "disabled ✅"

        uptime = time.strftime("%Hh%Mm%Ss", time.gmtime(time.time() - client.uptime))
        sent = humanbytes(psutil.net_io_counters().bytes_sent)
        recv = humanbytes(psutil.net_io_counters().bytes_recv)
        await _edit(query, Txt.BOT_STATUS.format(uptime, total_users, total_premium_users, sent, recv),
                    back_markup("about"))

    elif data.startswith("upload"):
        await upload_doc(client, query)
            
    elif data == "close":
        user_id = query.from_user.id
        msg_id = query.message.id

        # cancel ONLY the job that belongs to the message whose button was pressed.
        # (old / finished messages must never stop another running task)
        task = RUNNING_JOBS.get((user_id, msg_id))
        if task and not task.done():
            task.cancel()

        # drop this message's entry from the user's waiting queue (keep the others)
        queue = USER_QUEUES.get(user_id)
        if queue:
            keep, removed = [], False
            while not queue.empty():
                try:
                    item = queue.get_nowait()
                    queue.task_done()
                except Exception:
                    break
                if getattr(getattr(item, "message", None), "id", None) == msg_id:
                    removed = True
                else:
                    keep.append(item)
            for item in keep:
                queue.put_nowait(item)

        try:
            await query.message.delete()
            if query.message.reply_to_message:
                await query.message.reply_to_message.delete()
        except Exception:
            try:
                await query.message.delete()
            except Exception:
                pass
    else:
        await query.continue_propagation()
