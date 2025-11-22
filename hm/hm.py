import discord
from discord.ext import commands, tasks
import json
from datetime import datetime
import asyncio
import os
import random

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.guilds = True
intents.presences = True

bot = commands.Bot(command_prefix=",", intents=intents)

with open("data.json", "r") as f:
    config = json.load(f)

ALLOWED_SERVER = config["Allowed_Server"]
TOKEN = config["Token"]

vc_start_times = {}
cam_start_times = {}
stream_start_times = {}
custom_vcs = {}
muted_users = {}
banned_users = {}
locked_channels = {}
idle_timers = {}
sticky_cooldowns = {}
vc_join_cooldowns = {}
vc_creation_queue = []
vc_queue_processing = False


async def load_cogs():
    cogs_dir = "cogs"
    if not os.path.exists(cogs_dir):
        print(f"Cogs directory '{cogs_dir}' not found")
        return
    
    for filename in os.listdir(cogs_dir):
        if filename.endswith(".py") and not filename.startswith("_"):
            cog_name = f"{cogs_dir}.{filename[:-3]}"
            try:
                await bot.load_extension(cog_name)
                print(f"Loaded cog: {cog_name}")
            except Exception as e:
                print(f"Failed to load cog {cog_name}: {e}")


async def send_vc_announcement(guild, voice_channel):
    vc_setup = load_json("server_data/vc_setup.json")
    vc_messages_data = vc_setup.get("vc_messages", {})
    
    messages = vc_messages_data.get("messages", [])
    channel_id = vc_messages_data.get("channel_id")
    
    if not messages or not channel_id:
        return
    
    text_channel = guild.get_channel(channel_id)
    if not text_channel:
        return
    
    random_message = random.choice(messages)
    vc_link = f"https://discord.com/channels/{guild.id}/{voice_channel.id}"
    
    final_message = f"{random_message} {vc_link}"
    
    try:
        sent_message = await text_channel.send(final_message)
        await asyncio.sleep(10)
        await sent_message.delete()
    except:
        pass


async def process_vc_creation_queue():
    global vc_queue_processing
    
    if vc_queue_processing:
        return
    
    vc_queue_processing = True
    
    while vc_creation_queue:
        task = vc_creation_queue.pop(0)
        member = task["member"]
        guild = task["guild"]
        vc_type = task["type"]
        
        try:
            if vc_type == "public":
                vc_setup = load_json("server_data/vc_setup.json")
                public_category_id = vc_setup["categories"].get("public_vcs", {}).get("id")
                public_category = guild.get_channel(public_category_id)
                
                if public_category:
                    display_name = member.display_name
                    channel_name = f"{display_name} public"
                    new_channel = await guild.create_voice_channel(channel_name, category=public_category)
                    custom_vcs[new_channel.id] = {"owner_id": member.id, "type": "public"}
                    
                    if member.voice and member.voice.channel:
                        await member.move_to(new_channel)
                    
                    asyncio.create_task(send_vc_announcement(guild, new_channel))
            
            elif vc_type == "private":
                vc_setup = load_json("server_data/vc_setup.json")
                private_category_id = vc_setup["categories"].get("private_vcs", {}).get("id")
                private_category = guild.get_channel(private_category_id)
                
                if private_category:
                    display_name = member.display_name
                    channel_name = f"{display_name} private"
                    new_channel = await guild.create_voice_channel(channel_name, category=private_category)
                    custom_vcs[new_channel.id] = {"owner_id": member.id, "type": "private"}
                    
                    overwrites = new_channel.overwrites_for(guild.default_role)
                    overwrites.connect = False
                    await new_channel.set_permissions(guild.default_role, overwrite=overwrites)
                    
                    if member.voice and member.voice.channel:
                        await member.move_to(new_channel)
            
            elif vc_type == "random":
                vc_setup = load_json("server_data/vc_setup.json")
                public_category_id = vc_setup["categories"].get("public_vcs", {}).get("id")
                public_category = guild.get_channel(public_category_id)
                
                if public_category:
                    available_channels = []
                    for channel in public_category.channels:
                        if isinstance(channel, discord.VoiceChannel) and channel.id in custom_vcs:
                            available_channels.append(channel)
                    
                    if available_channels:
                        random_channel = random.choice(available_channels)
                        if member.voice and member.voice.channel:
                            await member.move_to(random_channel)
                    else:
                        display_name = member.display_name
                        channel_name = f"{display_name} public"
                        new_channel = await guild.create_voice_channel(channel_name, category=public_category)
                        custom_vcs[new_channel.id] = {"owner_id": member.id, "type": "public"}
                        
                        if member.voice and member.voice.channel:
                            await member.move_to(new_channel)
                        
                        asyncio.create_task(send_vc_announcement(guild, new_channel))
        
        except Exception as e:
            print(f"Error processing VC creation: {e}")
        
        await asyncio.sleep(2)
    
    vc_queue_processing = False


def load_json(file_path):
    try:
        with open(file_path, "r") as f:
            data = json.load(f)
            return data if data else {}
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_json(file_path, data):
    with open(file_path, "w") as f:
        json.dump(data, f, indent=4)


@tasks.loop(minutes=1)
async def update_tracking():
    guild = bot.get_guild(ALLOWED_SERVER)
    if not guild:
        return
    
    vc_minutes = load_json("server_data/vc_minutes.json")
    cam_minutes = load_json("server_data/cam_minutes.json")
    stream_minutes = load_json("server_data/stream_minutes.json")
    vc_roles = load_json("server_data/vc_roles.json")
    vc_setup = load_json("server_data/vc_setup.json")
    
    public_category_id = vc_setup.get("categories", {}).get("public_vcs", {}).get("id")
    private_category_id = vc_setup.get("categories", {}).get("private_vcs", {}).get("id")
    
    channels_to_delete = []
    for channel_id in list(custom_vcs.keys()):
        channel = guild.get_channel(channel_id)
        if channel and len(channel.members) == 0:
            channels_to_delete.append(channel_id)
    
    for channel_id in channels_to_delete:
        channel = guild.get_channel(channel_id)
        if channel:
            try:
                await channel.delete()
                if channel_id in custom_vcs:
                    del custom_vcs[channel_id]
                if channel_id in idle_timers:
                    del idle_timers[channel_id]
                if channel_id in locked_channels:
                    del locked_channels[channel_id]
            except:
                pass
    
    for channel_id in list(custom_vcs.keys()):
        channel = guild.get_channel(channel_id)
        if not channel:
            continue
        
        if channel.category and channel.category.id == public_category_id:
            if len(channel.members) == 1:
                owner_id = custom_vcs[channel_id]["owner_id"]
                owner = guild.get_member(owner_id)
                
                if owner and owner in channel.members:
                    if channel_id not in idle_timers:
                        idle_timers[channel_id] = 1
                    else:
                        idle_timers[channel_id] += 1
                    
                    if idle_timers[channel_id] >= 5:
                        try:
                            private_category = guild.get_channel(private_category_id)
                            owner_member = guild.get_member(owner_id)
                            new_name = f"{owner_member.display_name} private"
                            await channel.edit(name=new_name, category=private_category)
                            
                            overwrites = channel.overwrites_for(guild.default_role)
                            overwrites.connect = False
                            await channel.set_permissions(guild.default_role, overwrite=overwrites)
                            
                            locked_channels[channel_id] = True
                            del idle_timers[channel_id]
                            
                            try:
                                embed = discord.Embed(
                                    description="**🕛 | Seems that you are away or sleeping, come back and run command `,vc unlock` to reopen your voice channel**",
                                    color=discord.Color.from_str("#202024")
                                )
                                await owner.send(embed=embed)
                            except:
                                pass
                        except:
                            pass
            else:
                if channel_id in idle_timers:
                    del idle_timers[channel_id]
        else:
            if channel_id in idle_timers:
                del idle_timers[channel_id]
    
    for member in guild.members:
        if member.bot:
            continue
        
        user_id = str(member.id)
        
        if member.voice and member.voice.channel:
            if user_id not in vc_minutes:
                vc_minutes[user_id] = 0
            
            vanity_role_id = vc_setup.get("vanity", {}).get("role_id")
            vanity_role = guild.get_role(vanity_role_id) if vanity_role_id else None
            
            if vanity_role and vanity_role in member.roles:
                vc_minutes[user_id] += 2
            else:
                vc_minutes[user_id] += 1
        
        if member.voice and member.voice.self_video:
            if user_id not in cam_minutes:
                cam_minutes[user_id] = 0
            cam_minutes[user_id] += 1
        
        if member.voice and member.voice.self_stream:
            if user_id not in stream_minutes:
                stream_minutes[user_id] = 0
            stream_minutes[user_id] += 1
        
        if user_id in vc_minutes and vc_roles.get("time_milestones"):
            user_minutes = vc_minutes[user_id]
            for milestone in vc_roles["time_milestones"]:
                milestone_hours = milestone["time_hours"]
                milestone_role_id = milestone["role_id"]
                milestone_role = guild.get_role(milestone_role_id)
                
                if milestone_role and user_minutes >= milestone_hours * 60:
                    if milestone_role not in member.roles:
                        try:
                            await member.add_roles(milestone_role)
                        except:
                            pass
    
    save_json("server_data/vc_minutes.json", vc_minutes)
    save_json("server_data/cam_minutes.json", cam_minutes)
    save_json("server_data/stream_minutes.json", stream_minutes)


@update_tracking.before_loop
async def before_update_tracking():
    await bot.wait_until_ready()


@tasks.loop(seconds=20)
async def vc_checkup():
    guild = bot.get_guild(ALLOWED_SERVER)
    if not guild:
        return
    
    vc_setup = load_json("server_data/vc_setup.json")
    exotic_category_id = vc_setup.get("categories", {}).get("exotic_vcs", {}).get("id")
    public_category_id = vc_setup.get("categories", {}).get("public_vcs", {}).get("id")
    exotic_category = guild.get_channel(exotic_category_id) if exotic_category_id else None
    public_category = guild.get_channel(public_category_id) if public_category_id else None
    
    channels_to_delete = []
    for channel_id in list(custom_vcs.keys()):
        channel = guild.get_channel(channel_id)
        if not channel:
            continue
        
        if len(channel.members) == 0:
            channels_to_delete.append(channel_id)
        else:
            cam_count = sum(1 for member in channel.members if member.voice and member.voice.self_video)
            total_members = len(channel.members)
            
            if channel.category.id == exotic_category_id:
                should_stay_exotic = (cam_count >= 5) or (total_members >= 10)
                if not should_stay_exotic and public_category:
                    try:
                        await channel.edit(category=public_category)
                    except:
                        pass
            else:
                if exotic_category and channel.category.id != exotic_category_id:
                    should_move_exotic = (cam_count >= 5) or (total_members >= 10)
                    if should_move_exotic:
                        try:
                            await channel.edit(category=exotic_category)
                        except:
                            pass
    
    for channel_id in channels_to_delete:
        channel = guild.get_channel(channel_id)
        if channel:
            try:
                await channel.delete()
                del custom_vcs[channel_id]
                if channel_id in idle_timers:
                    del idle_timers[channel_id]
                if channel_id in locked_channels:
                    del locked_channels[channel_id]
                if channel_id in muted_users:
                    del muted_users[channel_id]
                if channel_id in banned_users:
                    del banned_users[channel_id]
            except:
                pass


@vc_checkup.before_loop
async def before_vc_checkup():
    await bot.wait_until_ready()


@bot.event
async def on_ready():
    print(f"Bot logged in as {bot.user}")
    
    await load_cogs()
    
    guild = bot.get_guild(ALLOWED_SERVER)
    vc_setup = load_json("server_data/vc_setup.json")
    
    if guild and vc_setup.get("categories", {}).get("join_me", {}).get("channels"):
        join_public_id = vc_setup["categories"]["join_me"]["channels"].get("join_public")
        join_private_id = vc_setup["categories"]["join_me"]["channels"].get("join_private")
        
        public_category_id = vc_setup["categories"].get("public_vcs", {}).get("id")
        private_category_id = vc_setup["categories"].get("private_vcs", {}).get("id")
        
        if public_category_id:
            public_category = guild.get_channel(public_category_id)
            if public_category:
                for channel in public_category.channels:
                    if isinstance(channel, discord.VoiceChannel):
                        try:
                            await channel.delete()
                        except:
                            pass
        
        if private_category_id:
            private_category = guild.get_channel(private_category_id)
            if private_category:
                for channel in private_category.channels:
                    if isinstance(channel, discord.VoiceChannel):
                        try:
                            await channel.delete()
                        except:
                            pass
        
        custom_vcs.clear()
    
    guilds_to_leave = []
    for guild in bot.guilds:
        if guild.id != ALLOWED_SERVER:
            guilds_to_leave.append(guild)
    
    for guild in guilds_to_leave:
        print(f"Leaving server: {guild.name} (ID: {guild.id})")
        await guild.leave()
    
    print(f"Now only in allowed server: {ALLOWED_SERVER}")
    update_tracking.start()
    vc_checkup.start()
    
    if vc_setup.get("leaderboard", {}).get("channel_id"):
        if not update_leaderboard.is_running():
            update_leaderboard.start()
    
    if vc_setup.get("vanity", {}).get("channel_id"):
        if not check_vanity_rep.is_running():
            check_vanity_rep.start()
    
    auto_delete_data = load_json("server_data/auto_delete.json")
    if auto_delete_data:
        await process_auto_deletes()
        if not auto_delete_task.is_running():
            auto_delete_task.start()


@bot.command(name='reset')
@commands.has_permissions(administrator=True)
async def reset_command(ctx, category, target):
    valid_categories = ['cam', 'msg', 'stream', 'vc']
    
    if category.lower() not in valid_categories:
        await ctx.send(f"Invalid category. Use: {', '.join(valid_categories)}")
        return
    
    category_map = {
        'cam': 'server_data/cam_minutes.json',
        'msg': 'server_data/messages.json',
        'stream': 'server_data/stream_minutes.json',
        'vc': 'server_data/vc_minutes.json'
    }
    
    file_path = category_map[category.lower()]
    data = load_json(file_path)
    
    if target.lower() == 'all':
        for user_id in data:
            data[user_id] = 0
        save_json(file_path, data)
        await ctx.send(f"✓ Reset all {category} data to 0")
    else:
        try:
            user = await commands.UserConverter().convert(ctx, target)
            user_id = str(user.id)
            
            if user_id in data:
                data[user_id] = 0
                save_json(file_path, data)
                await ctx.send(f"✓ Reset {category} data for {user.mention} to 0")
            else:
                await ctx.send(f"No data found for {user.mention}")
        except commands.BadArgument:
            await ctx.send("Invalid user mention or ID")


@bot.event
async def on_message(message):
    if message.author.bot:
        return
    
    if message.guild.id != ALLOWED_SERVER:
        return
    
    user_id = str(message.author.id)
    messages_data = load_json("server_data/messages.json")
    
    if user_id not in messages_data:
        messages_data[user_id] = 0
    
    messages_data[user_id] += 1
    save_json("server_data/messages.json", messages_data)
    
    message_dump = load_json("db/message_dump.json")
    
    if user_id not in message_dump:
        message_dump[user_id] = []
    
    message_dump[user_id].append({
        "message_id": message.id,
        "content": message.content
    })
    save_json("db/message_dump.json", message_dump)
    
    sticky_data = load_json("server_data/sticky_reactions.json")
    channel_id = str(message.channel.id)
    
    if channel_id in sticky_data:
        current_time = datetime.now()
        
        if channel_id in sticky_cooldowns:
            time_diff = (current_time - sticky_cooldowns[channel_id]).total_seconds()
            if time_diff < 2:
                await bot.process_commands(message)
                return
        
        sticky_info = sticky_data[channel_id]
        message_after = sticky_info.get("message_after")
        
        if message_after:
            sticky_info["message_count"] = sticky_info.get("message_count", 0) + 1
            
            if sticky_info["message_count"] >= message_after:
                try:
                    old_msg_id = sticky_info.get("message_id")
                    if old_msg_id:
                        try:
                            old_msg = await message.channel.fetch_message(old_msg_id)
                            await old_msg.delete()
                        except:
                            pass
                    
                    await asyncio.sleep(0.5)
                    new_msg = await message.channel.send(sticky_info["message"])
                    await new_msg.add_reaction("😭")
                    sticky_info["message_id"] = new_msg.id
                    sticky_info["message_count"] = 0
                    
                    sticky_data[channel_id] = sticky_info
                    save_json("server_data/sticky_reactions.json", sticky_data)
                    sticky_cooldowns[channel_id] = current_time
                except:
                    pass
            else:
                save_json("server_data/sticky_reactions.json", sticky_data)
        else:
            try:
                old_msg_id = sticky_info.get("message_id")
                if old_msg_id:
                    try:
                        old_msg = await message.channel.fetch_message(old_msg_id)
                        await old_msg.delete()
                    except:
                        pass
                
                await asyncio.sleep(0.5)
                new_msg = await message.channel.send(sticky_info["message"])
                await new_msg.add_reaction("😭")
                sticky_info["message_id"] = new_msg.id
                
                sticky_data[channel_id] = sticky_info
                save_json("server_data/sticky_reactions.json", sticky_data)
                sticky_cooldowns[channel_id] = current_time
            except:
                pass
    
    await bot.process_commands(message)


@bot.event
async def on_voice_state_update(member, before, after):
    if member.bot:
        return
    
    if member.guild.id != ALLOWED_SERVER:
        return
    
    guild = member.guild
    user_id = str(member.id)
    
    if before.channel and not after.channel:
        for gw_id, gw_data in list(active_giveaways.items()):
            if gw_data.get("must_vc"):
                try:
                    channel = guild.get_channel(gw_data["channel_id"])
                    if channel:
                        message = await channel.fetch_message(gw_id)
                        for reaction in message.reactions:
                            if str(reaction.emoji) == "🎉":
                                await reaction.remove(member)
                except:
                    pass
    
    vc_setup = load_json("server_data/vc_setup.json")
    
    join_public_id = vc_setup.get("categories", {}).get("join_me", {}).get("channels", {}).get("join_public")
    join_private_id = vc_setup.get("categories", {}).get("join_me", {}).get("channels", {}).get("join_private")
    join_random_id = vc_setup.get("categories", {}).get("join_me", {}).get("channels", {}).get("join_random")
    public_category_id = vc_setup.get("categories", {}).get("public_vcs", {}).get("id")
    private_category_id = vc_setup.get("categories", {}).get("private_vcs", {}).get("id")
    
    if before.channel is None and after.channel is not None:
        vc_roles = load_json("server_data/vc_roles.json")
        if vc_roles.get("join"):
            join_role = guild.get_role(vc_roles["join"])
            if join_role:
                try:
                    await member.add_roles(join_role)
                except:
                    pass
    
    if before.channel != after.channel and after.channel:
        current_time = datetime.now()
        user_id = str(member.id)
        
        if user_id in vc_join_cooldowns:
            time_diff = (current_time - vc_join_cooldowns[user_id]).total_seconds()
            if time_diff < 3:
                return
        
        vc_join_cooldowns[user_id] = current_time
        
        if after.channel.id == join_public_id:
            vc_creation_queue.append({
                "member": member,
                "guild": guild,
                "type": "public"
            })
            asyncio.create_task(process_vc_creation_queue())
        
        elif after.channel.id == join_private_id:
            vc_creation_queue.append({
                "member": member,
                "guild": guild,
                "type": "private"
            })
            asyncio.create_task(process_vc_creation_queue())
        
        elif after.channel.id == join_random_id:
            vc_creation_queue.append({
                "member": member,
                "guild": guild,
                "type": "random"
            })
            asyncio.create_task(process_vc_creation_queue())
    
    if before.channel and (after.channel is None or before.channel.id != after.channel.id):
        if before.channel.id in muted_users and member.id in muted_users[before.channel.id]:
            try:
                await member.edit(mute=False)
            except:
                pass
    
    if after.channel and (before.channel is None or before.channel.id != after.channel.id):
        if after.channel.id in muted_users and member.id in muted_users[after.channel.id]:
            try:
                await member.edit(mute=True)
            except:
                pass
    
    if before.channel is not None and after.channel is None:
        if user_id in vc_start_times:
            del vc_start_times[user_id]
        
        if before.channel.id in custom_vcs:
            if len(before.channel.members) == 0:
                try:
                    await before.channel.delete()
                    del custom_vcs[before.channel.id]
                except:
                    pass
    
    if not before.self_video and after.self_video:
        cam_minutes = load_json("server_data/cam_minutes.json")
        if user_id not in cam_minutes:
            cam_minutes[user_id] = 0
        save_json("server_data/cam_minutes.json", cam_minutes)
    
    if before.self_video and not after.self_video:
        if user_id in cam_start_times:
            del cam_start_times[user_id]
    
    if not before.self_stream and after.self_stream:
        stream_minutes = load_json("server_data/stream_minutes.json")
        if user_id not in stream_minutes:
            stream_minutes[user_id] = 0
        save_json("server_data/stream_minutes.json", stream_minutes)
    
    if before.self_stream and not after.self_stream:
        if user_id in stream_start_times:
            del stream_start_times[user_id]


@bot.group(name='vc', invoke_without_command=True)
async def vc_group(ctx):
    if not ctx.author.voice or not ctx.author.voice.channel:
        await ctx.send("You are not in a voice channel")
        return
    
    channel_id = ctx.author.voice.channel.id
    
    if channel_id not in custom_vcs:
        await ctx.send("You are not in a custom voice channel")
        return
    
    vc_data = custom_vcs[channel_id]
    owner_id = vc_data["owner_id"]
    
    try:
        owner = await bot.fetch_user(owner_id)
        embed = discord.Embed(
            description=f"**<:security:1430277640052412437> | You are in {owner.mention} custom vc**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)
    except:
        await ctx.send("Could not fetch owner information")


@vc_group.command(name='mute')
async def vc_mute(ctx, member: discord.Member):
    if not ctx.author.voice or not ctx.author.voice.channel:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You are not in a voice channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    channel_id = ctx.author.voice.channel.id
    
    if channel_id not in custom_vcs:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You are not in a custom voice channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    if custom_vcs[channel_id]["owner_id"] != ctx.author.id:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You do not own this channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    if channel_id not in muted_users:
        muted_users[channel_id] = []
    
    if member.id not in muted_users[channel_id]:
        muted_users[channel_id].append(member.id)
        try:
            await member.edit(mute=True)
            embed = discord.Embed(description=f"<:muted:1430336582635753486> | **Muted {member.mention}**", color=discord.Color.from_str("#202024"))
            await ctx.send(embed=embed)
        except:
            embed = discord.Embed(description=f"<:timeout:1430277526848012449> | Could not mute {member.mention}!**", color=discord.Color.from_str("#202024"))
            await ctx.send(embed=embed)
    else:
        embed = discord.Embed(description=f"<:timeout:1430277526848012449> | {member.mention} is already muted!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)


@vc_group.command(name='unmute')
async def vc_unmute(ctx, member: discord.Member):
    if not ctx.author.voice or not ctx.author.voice.channel:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You are not in a voice channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    channel_id = ctx.author.voice.channel.id
    
    if channel_id not in custom_vcs:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You are not in a custom voice channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    if custom_vcs[channel_id]["owner_id"] != ctx.author.id:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You do not own this channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    if channel_id in muted_users and member.id in muted_users[channel_id]:
        muted_users[channel_id].remove(member.id)
        try:
            await member.edit(mute=False)
            embed = discord.Embed(description=f"<:unmute:1430277393171615965> | **Unmuted {member.mention}**", color=discord.Color.from_str("#202024"))
            await ctx.send(embed=embed)
        except:
            embed = discord.Embed(description=f"<:timeout:1430277526848012449> | Could not unmute {member.mention}!**", color=discord.Color.from_str("#202024"))
            await ctx.send(embed=embed)
    else:
        embed = discord.Embed(description=f"<:timeout:1430277526848012449> | {member.mention} is not muted!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)


@vc_group.command(name='kick')
async def vc_kick(ctx, member: discord.Member):
    if not ctx.author.voice or not ctx.author.voice.channel:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You are not in a voice channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    channel_id = ctx.author.voice.channel.id
    
    if channel_id not in custom_vcs:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You are not in a custom voice channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    if custom_vcs[channel_id]["owner_id"] != ctx.author.id:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You do not own this channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    if member.voice and member.voice.channel and member.voice.channel.id == channel_id:
        try:
            await member.move_to(None)
            embed = discord.Embed(description=f"<:ban:1430277617533059295> | **Kicked {member.mention}**", color=discord.Color.from_str("#202024"))
            await ctx.send(embed=embed)
        except:
            embed = discord.Embed(description=f"<:timeout:1430277526848012449> | Could not kick {member.mention}!**", color=discord.Color.from_str("#202024"))
            await ctx.send(embed=embed)
    else:
        embed = discord.Embed(description=f"<:timeout:1430277526848012449> | {member.mention} is not in this VC", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)


@vc_group.command(name='ban')
async def vc_ban(ctx, member: discord.Member):
    if not ctx.author.voice or not ctx.author.voice.channel:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You are not in a voice channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    channel_id = ctx.author.voice.channel.id
    
    if channel_id not in custom_vcs:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You are not in a custom voice channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    if custom_vcs[channel_id]["owner_id"] != ctx.author.id:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You do not own this channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    channel = ctx.guild.get_channel(channel_id)
    
    if channel_id not in banned_users:
        banned_users[channel_id] = []
    
    if member.id not in banned_users[channel_id]:
        banned_users[channel_id].append(member.id)
        
        overwrites = channel.overwrites_for(member)
        overwrites.connect = False
        try:
            await channel.set_permissions(member, overwrite=overwrites)
            if member.voice and member.voice.channel and member.voice.channel.id == channel_id:
                await member.move_to(None)
            embed = discord.Embed(description=f"<:ban:1430277617533059295> | **Banned {member.mention}**", color=discord.Color.from_str("#202024"))
            await ctx.send(embed=embed)
        except:
            embed = discord.Embed(description=f"<:timeout:1430277526848012449> | Could not ban {member.mention}!**", color=discord.Color.from_str("#202024"))
            await ctx.send(embed=embed)
    else:
        embed = discord.Embed(description=f"<:timeout:1430277526848012449> | {member.mention} is already banned!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)


@vc_group.command(name='unban')
async def vc_unban(ctx, member: discord.Member):
    if not ctx.author.voice or not ctx.author.voice.channel:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You are not in a voice channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    channel_id = ctx.author.voice.channel.id
    
    if channel_id not in custom_vcs:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You are not in a custom voice channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    if custom_vcs[channel_id]["owner_id"] != ctx.author.id:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You do not own this channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    if channel_id in banned_users and member.id in banned_users[channel_id]:
        banned_users[channel_id].remove(member.id)
        
        channel = ctx.guild.get_channel(channel_id)
        try:
            await channel.set_permissions(member, overwrite=None)
            embed = discord.Embed(description=f"<:reset:1430277355259170981> | **Unbanned {member.mention}**", color=discord.Color.from_str("#202024"))
            await ctx.send(embed=embed)
        except:
            embed = discord.Embed(description=f"<:timeout:1430277526848012449> | Could not unban {member.mention}!**", color=discord.Color.from_str("#202024"))
            await ctx.send(embed=embed)
    else:
        embed = discord.Embed(description=f"<:timeout:1430277526848012449> | {member.mention} is not banned!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)


@vc_group.command(name='transfer')
async def vc_transfer(ctx, member: discord.Member):
    if not ctx.author.voice or not ctx.author.voice.channel:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You are not in a voice channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    channel_id = ctx.author.voice.channel.id
    
    if channel_id not in custom_vcs:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You are not in a custom voice channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    if custom_vcs[channel_id]["owner_id"] != ctx.author.id:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You do not own this channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    if member.voice and member.voice.channel and member.voice.channel.id == channel_id:
        channel = ctx.guild.get_channel(channel_id)
        vc_type = custom_vcs[channel_id]["type"]
        new_name = f"{member.display_name} {vc_type}"
        try:
            await channel.edit(name=new_name)
            custom_vcs[channel_id]["owner_id"] = member.id
            embed = discord.Embed(description=f"<:add:1430277268357255309> | **Transferred ownership to {member.mention}**", color=discord.Color.from_str("#202024"))
            await ctx.send(embed=embed)
        except:
            embed = discord.Embed(description=f"<:timeout:1430277526848012449> | Could not transfer ownership!**", color=discord.Color.from_str("#202024"))
            await ctx.send(embed=embed)
    else:
        embed = discord.Embed(description=f"<:timeout:1430277526848012449> | {member.mention} is not in this VC", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)


@bot.group(name='vcrole', invoke_without_command=True)
@commands.has_permissions(administrator=True)
async def vcrole_group(ctx):
    await ctx.send("Use `;vcrole set join <@role>` or `;vcrole set time <@role> <hours>`")


@vcrole_group.command(name='set')
@commands.has_permissions(administrator=True)
async def vcrole_set(ctx, subcommand, role: discord.Role, time_hours: int = None):
    vc_roles = load_json("server_data/vc_roles.json")
    
    if not vc_roles:
        vc_roles = {"join": None, "time_milestones": []}
    
    if subcommand.lower() == 'join':
        vc_roles["join"] = role.id
        save_json("server_data/vc_roles.json", vc_roles)
        await ctx.send(f"✓ Set join role to {role.mention}")
    
    elif subcommand.lower() == 'time':
        if time_hours is None:
            await ctx.send("Please provide time in hours: `;vcrole set time <@role> <hours>`")
            return
        
        if not vc_roles.get("time_milestones"):
            vc_roles["time_milestones"] = []
        
        existing_index = None
        for i, milestone in enumerate(vc_roles["time_milestones"]):
            if milestone["time_hours"] == time_hours:
                existing_index = i
                break
        
        if existing_index is not None:
            vc_roles["time_milestones"][existing_index]["role_id"] = role.id
            await ctx.send(f"✓ Updated {time_hours}h milestone to {role.mention}")
        else:
            vc_roles["time_milestones"].append({"time_hours": time_hours, "role_id": role.id})
            vc_roles["time_milestones"].sort(key=lambda x: x["time_hours"])
            await ctx.send(f"✓ Added {time_hours}h milestone with {role.mention}")
        
        save_json("server_data/vc_roles.json", vc_roles)
    
    else:
        await ctx.send("Invalid subcommand. Use `join` or `time`")


@bot.command(name='vcmessage')
@commands.has_permissions(administrator=True)
async def vcmessage(ctx, *, args):
    parts = args.split('--channel')
    
    if len(parts) < 1:
        embed = discord.Embed(
            description="**<:timeout:1430277526848012449> | Usage: `,vcmessage <message> --channel <#channel>`**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)
        return
    
    message = parts[0].strip()
    
    if not message:
        embed = discord.Embed(
            description="**<:timeout:1430277526848012449> | Please provide a message!**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)
        return
    
    vc_setup = load_json("server_data/vc_setup.json")
    
    if "vc_messages" not in vc_setup:
        vc_setup["vc_messages"] = {
            "messages": [],
            "channel_id": None
        }
    
    channel_id = None
    if len(parts) > 1:
        channel_mention = parts[1].strip()
        try:
            channel = await commands.TextChannelConverter().convert(ctx, channel_mention)
            channel_id = channel.id
            vc_setup["vc_messages"]["channel_id"] = channel_id
        except:
            embed = discord.Embed(
                description="**<:timeout:1430277526848012449> | Invalid channel mention!**",
                color=discord.Color.from_str("#202024")
            )
            await ctx.send(embed=embed)
            return
    
    vc_setup["vc_messages"]["messages"].append(message)
    save_json("server_data/vc_setup.json", vc_setup)
    
    total_messages = len(vc_setup["vc_messages"]["messages"])
    channel_info = f" in {ctx.guild.get_channel(channel_id).mention}" if channel_id else ""
    
    embed = discord.Embed(
        description=f"<:add:1430277268357255309> | **Message added!**\n**Total messages:** {total_messages}{channel_info}",
        color=discord.Color.from_str("#202024")
    )
    await ctx.send(embed=embed)


@bot.command(name='vcsetup')
@commands.has_permissions(administrator=True)
async def vcsetup(ctx):
    guild = ctx.guild
    vc_setup = load_json("server_data/vc_setup.json")
    
    if not vc_setup:
        vc_setup = {"categories": {}}
    
    everyone_role = guild.default_role
    
    categories_config = {
        "join_me": "Join me",
        "exotic_vcs": "Exotic VCs",
        "public_vcs": "Public VCs",
        "private_vcs": "Private VCs"
    }
    
    try:
        for cat_key, cat_name in categories_config.items():
            overwrites = {
                everyone_role: discord.PermissionOverwrite(connect=True, send_messages=False)
            }
            
            category = await guild.create_category(cat_name, overwrites=overwrites)
            
            vc_setup["categories"][cat_key] = {
                "id": category.id,
                "name": cat_name
            }
            
            if cat_key == "join_me":
                channels_config = {
                    "join_public": "Join to Create Public",
                    "join_private": "Join to Create Private",
                    "join_random": "Join a Random Vc"
                }
                
                vc_setup["categories"][cat_key]["channels"] = {}
                
                for ch_key, ch_name in channels_config.items():
                    channel = await guild.create_voice_channel(ch_name, category=category)
                    vc_setup["categories"][cat_key]["channels"][ch_key] = channel.id
        
        save_json("server_data/vc_setup.json", vc_setup)
        await ctx.send("✓ VC setup complete! Created 4 categories with 3 voice channels in 'Join me'")
    
    except Exception as e:
        await ctx.send(f"❌ Error: {str(e)}")


@vc_group.command(name='permit')
async def vc_permit(ctx, member: discord.Member):
    if not ctx.author.voice or not ctx.author.voice.channel:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You are not in a voice channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    channel_id = ctx.author.voice.channel.id
    
    if channel_id not in custom_vcs:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You are not in a custom voice channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    if custom_vcs[channel_id]["owner_id"] != ctx.author.id:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You do not own this channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    channel = ctx.guild.get_channel(channel_id)
    try:
        overwrites = channel.overwrites_for(member)
        overwrites.connect = True
        await channel.set_permissions(member, overwrite=overwrites)
        embed = discord.Embed(description=f"<:add:1430277268357255309> | **Allowed {member.mention} to join**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
    except:
        embed = discord.Embed(description=f"<:timeout:1430277526848012449> | Could not allow {member.mention}!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)


@vc_group.command(name='lock')
async def vc_lock(ctx):
    if not ctx.author.voice or not ctx.author.voice.channel:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You are not in a voice channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    channel_id = ctx.author.voice.channel.id
    
    if channel_id not in custom_vcs:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You are not in a custom voice channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    if custom_vcs[channel_id]["owner_id"] != ctx.author.id:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You do not own this channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    guild = ctx.guild
    channel = guild.get_channel(channel_id)
    vc_setup = load_json("server_data/vc_setup.json")
    private_category_id = vc_setup.get("categories", {}).get("private_vcs", {}).get("id")
    private_category = guild.get_channel(private_category_id)
    
    try:
        new_name = f"{ctx.author.display_name} private"
        await channel.edit(name=new_name, category=private_category)
        
        overwrites = channel.overwrites_for(guild.default_role)
        overwrites.connect = False
        await channel.set_permissions(guild.default_role, overwrite=overwrites)
        
        locked_channels[channel_id] = True
        if channel_id in idle_timers:
            del idle_timers[channel_id]
        
        embed = discord.Embed(description="<:vclock:1430277500075900988> | **Your channel is now locked**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
    except:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | Could not lock channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)


@vc_group.command(name='unlock')
async def vc_unlock(ctx):
    if not ctx.author.voice or not ctx.author.voice.channel:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You are not in a voice channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    channel_id = ctx.author.voice.channel.id
    
    if channel_id not in custom_vcs:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You are not in a custom voice channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    if custom_vcs[channel_id]["owner_id"] != ctx.author.id:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | You do not own this channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
        return
    
    guild = ctx.guild
    channel = guild.get_channel(channel_id)
    vc_setup = load_json("server_data/vc_setup.json")
    public_category_id = vc_setup.get("categories", {}).get("public_vcs", {}).get("id")
    public_category = guild.get_channel(public_category_id)
    
    try:
        new_name = f"{ctx.author.display_name} public"
        await channel.edit(name=new_name, category=public_category)
        
        overwrites = channel.overwrites_for(guild.default_role)
        overwrites.connect = True
        await channel.set_permissions(guild.default_role, overwrite=overwrites)
        
        if channel_id in locked_channels:
            del locked_channels[channel_id]
        
        embed = discord.Embed(description="<:vcunlock:1430277433860427777> | **Your channel is now unlocked**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)
    except:
        embed = discord.Embed(description="**<:timeout:1430277526848012449> | Could not unlock channel!**", color=discord.Color.from_str("#202024"))
        await ctx.send(embed=embed)


@bot.group(name='lb', invoke_without_command=True)
async def lb_group(ctx):
    await ctx.send("Use `,lb set <#channel>`")


@lb_group.command(name='set')
@commands.has_permissions(administrator=True)
async def lb_set(ctx, channel: discord.TextChannel):
    vc_setup = load_json("server_data/vc_setup.json")
    
    if "leaderboard" not in vc_setup:
        vc_setup["leaderboard"] = {}
    
    vc_setup["leaderboard"]["channel_id"] = channel.id
    vc_setup["leaderboard"]["message_id"] = None
    
    save_json("server_data/vc_setup.json", vc_setup)
    
    embed = discord.Embed(
        description="<:add:1430277268357255309> | **Leaderboard channel set**",
        color=discord.Color.from_str("#202024")
    )
    await ctx.send(embed=embed)
    
    if not update_leaderboard.is_running():
        update_leaderboard.start()


@tasks.loop(minutes=1)
async def update_leaderboard():
    guild = bot.get_guild(ALLOWED_SERVER)
    if not guild:
        return
    
    vc_setup = load_json("server_data/vc_setup.json")
    lb_data = vc_setup.get("leaderboard", {})
    
    if not lb_data.get("channel_id"):
        return
    
    channel = guild.get_channel(lb_data["channel_id"])
    if not channel:
        return
    
    vc_minutes = load_json("server_data/vc_minutes.json")
    cam_minutes = load_json("server_data/cam_minutes.json")
    stream_minutes = load_json("server_data/stream_minutes.json")
    
    sorted_vc = sorted(vc_minutes.items(), key=lambda x: x[1], reverse=True)[:15]
    sorted_cam = sorted(cam_minutes.items(), key=lambda x: x[1], reverse=True)[:15]
    sorted_stream = sorted(stream_minutes.items(), key=lambda x: x[1], reverse=True)[:15]
    
    vc_embed = discord.Embed(title="Voice Channel Leaderboard", color=discord.Color.from_str("#202024"))
    vc_text = ""
    for idx, (user_id, minutes) in enumerate(sorted_vc, 1):
        try:
            user = await bot.fetch_user(int(user_id))
            hours = minutes / 60
            vc_text += f"{idx}. {user.mention} — {hours:.2f} hours\n"
        except:
            vc_text += f"{idx}. <@{user_id}> — {minutes / 60:.2f} hours\n"
    
    vc_embed.description = vc_text if vc_text else "No data yet"
    
    cam_embed = discord.Embed(title="Camera Leaderboard", color=discord.Color.from_str("#202024"))
    cam_text = ""
    for idx, (user_id, minutes) in enumerate(sorted_cam, 1):
        try:
            user = await bot.fetch_user(int(user_id))
            hours = minutes / 60
            cam_text += f"{idx}. {user.mention} — {hours:.2f} hours\n"
        except:
            cam_text += f"{idx}. <@{user_id}> — {minutes / 60:.2f} hours\n"
    
    cam_embed.description = cam_text if cam_text else "No data yet"
    
    stream_embed = discord.Embed(title="Stream Leaderboard", color=discord.Color.from_str("#202024"))
    stream_text = ""
    for idx, (user_id, minutes) in enumerate(sorted_stream, 1):
        try:
            user = await bot.fetch_user(int(user_id))
            hours = minutes / 60
            stream_text += f"{idx}. {user.mention} — {hours:.2f} hours\n"
        except:
            stream_text += f"{idx}. <@{user_id}> — {minutes / 60:.2f} hours\n"
    
    stream_embed.description = stream_text if stream_text else "No data yet"
    
    message_id = lb_data.get("message_id")
    
    if message_id:
        try:
            message = await channel.fetch_message(message_id)
            await message.edit(embeds=[vc_embed, cam_embed, stream_embed])
        except:
            msg = await channel.send(embeds=[vc_embed, cam_embed, stream_embed])
            vc_setup["leaderboard"]["message_id"] = msg.id
            save_json("server_data/vc_setup.json", vc_setup)
    else:
        msg = await channel.send(embeds=[vc_embed, cam_embed, stream_embed])
        vc_setup["leaderboard"]["message_id"] = msg.id
        save_json("server_data/vc_setup.json", vc_setup)


@update_leaderboard.before_loop
async def before_update_leaderboard():
    await bot.wait_until_ready()


vanity_reps = {}


@bot.group(name='vanity', invoke_without_command=True)
async def vanity_group(ctx):
    await ctx.send("Use `,vanity set <#channel> <@role> <substring>`")


@vanity_group.command(name='set')
@commands.has_permissions(administrator=True)
async def vanity_set(ctx, channel: discord.TextChannel = None, role: discord.Role = None, substring: str = None):
    if not channel or not role or not substring:
        embed = discord.Embed(
            description="**<:timeout:1430277526848012449> | Usage: `,vanity set <#channel> <@role> <substring>`**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)
        return
    
    vc_setup = load_json("server_data/vc_setup.json")
    
    if "vanity" not in vc_setup:
        vc_setup["vanity"] = {}
    
    vc_setup["vanity"]["channel_id"] = channel.id
    vc_setup["vanity"]["role_id"] = role.id
    vc_setup["vanity"]["substring"] = substring
    vc_setup["vanity"]["total_reps"] = vc_setup["vanity"].get("total_reps", 0)
    
    save_json("server_data/vc_setup.json", vc_setup)
    
    embed = discord.Embed(
        description=f"<:add:1430277268357255309> | **Vanity set to {channel.mention} with {role.mention} role**\n**Substring:** {substring}",
        color=discord.Color.from_str("#202024")
    )
    await ctx.send(embed=embed)
    
    if not check_vanity_rep.is_running():
        check_vanity_rep.start()


@tasks.loop(seconds=2)
async def check_vanity_rep():
    guild = bot.get_guild(ALLOWED_SERVER)
    if not guild:
        return
    
    vc_setup = load_json("server_data/vc_setup.json")
    vanity_data = vc_setup.get("vanity", {})
    
    if not vanity_data.get("channel_id") or not vanity_data.get("role_id"):
        return
    
    channel = guild.get_channel(vanity_data["channel_id"])
    role = guild.get_role(vanity_data["role_id"])
    substring = vanity_data.get("substring", "")
    
    if not channel or not role or not substring:
        return
    
    vc_minutes = load_json("server_data/vc_minutes.json")
    
    for member in guild.members:
        if member.bot:
            continue
        
        user_id = str(member.id)
        has_substring = False
        
        for activity in member.activities:
            if activity.type == discord.ActivityType.custom:
                if activity.state and substring.lower() in activity.state.lower():
                    has_substring = True
                    break
        
        has_role = role in member.roles
        
        if has_substring and not has_role:
            try:
                await member.add_roles(role)
                
                vc_setup["vanity"]["total_reps"] = vc_setup["vanity"].get("total_reps", 0) + 1
                save_json("server_data/vc_setup.json", vc_setup)
                
                current_reps = len([m for m in guild.members if role in m.roles and not m.bot])
                
                embed = discord.Embed(
                    title="**Status rep added**",
                    description=f"> {member.mention} you were awarded with the {role.mention} role\n> from adding {substring} to your status\n\n**Role Perks**\n↳ Stream / Cam Perms\n↳ Doubled voice channel time",
                    color=discord.Color.from_str("#202024")
                )
                embed.set_thumbnail(url=member.display_avatar.url)
                embed.set_footer(text=f"Current Reps: {current_reps}", icon_url=guild.icon.url if guild.icon else None)
                
                await channel.send(embed=embed)
                vanity_reps[user_id] = True
            except Exception as e:
                print(f"Error adding vanity role for {member.id}: {e}")
        
        elif not has_substring and has_role:
            try:
                await member.remove_roles(role)
                if user_id in vanity_reps:
                    del vanity_reps[user_id]
            except Exception as e:
                print(f"Error removing vanity role for {member.id}: {e}")


@check_vanity_rep.before_loop
async def before_check_vanity_rep():
    await bot.wait_until_ready()

def parse_time(time_str):
    if time_str[-1] == 's':
        return int(time_str[:-1])
    elif time_str[-1] == 'm':
        return int(time_str[:-1]) * 60
    elif time_str[-1] == 'h':
        return int(time_str[:-1]) * 3600
    elif time_str[-1] == 'd':
        return int(time_str[:-1]) * 86400
    return None


active_giveaways = {}
giveaway_warnings = {}


async def end_giveaway(message, winners_count, prize):
    try:
        guild = message.guild
        reactions = message.reactions
        participants = []
        
        for reaction in reactions:
            if str(reaction.emoji) == "🎉":
                async for user in reaction.users():
                    if not user.bot:
                        participants.append(user)
        
        if not participants:
            embed = discord.Embed(
                title=prize,
                description=f"**Ended:** <t:{int(datetime.now().timestamp())}:R>\n**Entries:** 0\n**Hosted by:** {message.embeds[0].footer.text.split(': ')[1] if message.embeds and message.embeds[0].footer else 'Unknown'}\n\n**Winners**\n> No valid entries",
                color=discord.Color.from_str("#2b2d31")
            )
            embed.set_author(name=guild.name, icon_url=guild.icon.url if guild.icon else None)
            embed.set_footer(text=f"Hosted by: {message.embeds[0].footer.text.split(': ')[1] if message.embeds and message.embeds[0].footer else 'Unknown'}")
            embed.timestamp = message.created_at
            await message.edit(embed=embed)
            return
        
        winners = random.sample(participants, min(winners_count, len(participants)))
        
        hosted_by = message.embeds[0].footer.text.split(': ')[1] if message.embeds and message.embeds[0].footer else 'Unknown'
        
        winners_text = "\n".join([f"> {winner.mention}" for winner in winners])
        
        embed = discord.Embed(
            title=prize,
            description=f"**Ended:** <t:{int(datetime.now().timestamp())}:R>\n**Entries:** {len(participants)}\n**Hosted by:** {hosted_by}\n\n**Winners**\n{winners_text}",
            color=discord.Color.from_str("#2b2d31")
        )
        embed.set_author(name=guild.name, icon_url=guild.icon.url if guild.icon else None)
        embed.set_footer(text=f"Hosted by: {hosted_by}")
        embed.timestamp = message.created_at
        await message.edit(embed=embed)
        
        for winner in winners:
            try:
                await message.reply(f"{winner.mention} has won **{prize}**!")
            except:
                pass
        
        if message.id in active_giveaways:
            del active_giveaways[message.id]
    
    except Exception as e:
        print(f"Error ending giveaway: {e}")


@bot.group(name='gws', invoke_without_command=True)
async def gws_group(ctx):
    await ctx.send("Use `,gws start <time> <winners> <prize>` or `,gws end <message_link>`")


@gws_group.command(name='start')
@commands.has_permissions(administrator=True)
async def gws_start(ctx, time: str, winners: int, *, args: str):
    must_vc = "--must_vc" in args
    min_vc_time = None
    min_msg_count = None
    
    prize = args
    
    if "--min_vc" in args:
        try:
            min_vc_parts = args.split("--min_vc")[1].strip().split()[0]
            min_vc_seconds = parse_time(min_vc_parts)
            if min_vc_seconds:
                min_vc_time = min_vc_seconds // 60
                prize = args.replace(f"--min_vc {min_vc_parts}", "").strip()
        except:
            pass
    
    if "--min_msg" in args:
        try:
            min_msg_parts = args.split("--min_msg")[1].strip().split()[0]
            min_msg_count = int(min_msg_parts)
            prize = prize.replace(f"--min_msg {min_msg_parts}", "").strip()
        except:
            pass
    
    if must_vc:
        prize = prize.replace("--must_vc", "").strip()
    
    time_seconds = parse_time(time)
    if time_seconds is None:
        embed = discord.Embed(
            description="**<:timeout:1430277526848012449> | Invalid time format. Use s/m/h/d**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)
        return
    
    end_timestamp = int((datetime.now().timestamp() + time_seconds))
    
    description = f"React with 🎉 to enter the giveaway.\n**Ends:** <t:{end_timestamp}:R>\n**Winners:** {winners}\n**Hosted by:** {ctx.author.mention}"
    
    notes = []
    if must_vc:
        notes.append("**must be in a __voice channel__ to enter**")
    if min_vc_time:
        hours = min_vc_time / 60
        if hours >= 1:
            notes.append(f"**minimum __{hours:.0f}h__ voice time required**")
        else:
            notes.append(f"**minimum __{min_vc_time:.0f}m__ voice time required**")
    if min_msg_count:
        notes.append(f"**minimum __{min_msg_count}__ messages required**")
    
    if notes:
        description += "\n\n**Note:** " + ", ".join(notes)
    
    embed = discord.Embed(
        title=prize,
        description=description,
        color=discord.Color.from_str("#2b2d31")
    )
    embed.set_footer(text=f"Hosted by: {ctx.author.name}")
    embed.timestamp = datetime.now()
    
    gw_message = await ctx.send(embed=embed)
    await gw_message.add_reaction("🎉")
    
    active_giveaways[gw_message.id] = {
        "channel_id": ctx.channel.id,
        "winners": winners,
        "end_time": end_timestamp,
        "prize": prize,
        "must_vc": must_vc,
        "min_vc_time": min_vc_time,
        "min_msg_count": min_msg_count
    }
    
    await asyncio.sleep(time_seconds)
    
    if gw_message.id in active_giveaways:
        try:
            gw_message = await ctx.channel.fetch_message(gw_message.id)
            await end_giveaway(gw_message, winners, prize)
        except:
            pass


@gws_group.command(name='end')
@commands.has_permissions(administrator=True)
async def gws_end(ctx, message_link: str):
    try:
        parts = message_link.split('/')
        channel_id = int(parts[-2])
        message_id = int(parts[-1])
        
        channel = ctx.guild.get_channel(channel_id)
        if not channel:
            embed = discord.Embed(
                description="**<:timeout:1430277526848012449> | Channel not found**",
                color=discord.Color.from_str("#202024")
            )
            await ctx.send(embed=embed)
            return
        
        message = await channel.fetch_message(message_id)
        
        if message_id not in active_giveaways:
            embed = discord.Embed(
                description="**<:timeout:1430277526848012449> | That message is not an active giveaway**",
                color=discord.Color.from_str("#202024")
            )
            await ctx.send(embed=embed)
            return
        
        winners_count = active_giveaways[message_id]["winners"]
        prize = active_giveaways[message_id]["prize"]
        await end_giveaway(message, winners_count, prize)
        
        embed = discord.Embed(
            description="<:add:1430277268357255309> | **Giveaway ended**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)
    
    except Exception as e:
        embed = discord.Embed(
            description=f"**<:timeout:1430277526848012449> | Error: {str(e)}**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)


@bot.event
async def on_reaction_add(reaction, user):
    if user.bot:
        return
    
    auto_react_emojis = ["😭", "☠️"]
    if str(reaction.emoji) in auto_react_emojis:
        try:
            await reaction.message.add_reaction(reaction.emoji)
        except:
            pass
    
    if reaction.message.id in active_giveaways:
        gw_data = active_giveaways[reaction.message.id]
        if str(reaction.emoji) == "🎉":
            member = reaction.message.guild.get_member(user.id)
            user_id_str = str(user.id)
            
            if gw_data.get("must_vc"):
                if member and (not member.voice or not member.voice.channel):
                    try:
                        await reaction.remove(user)
                        
                        warning_key = f"{reaction.message.id}_{user.id}"
                        warning_count = giveaway_warnings.get(warning_key, 0)
                        
                        if warning_count < 2:
                            warning_msg = await reaction.message.channel.send(f"**You __must__ be in a voice channel before you enter** {user.mention}")
                            giveaway_warnings[warning_key] = warning_count + 1
                            await asyncio.sleep(3)
                            try:
                                await warning_msg.delete()
                            except:
                                pass
                    except:
                        pass
                    return
            
            if gw_data.get("min_vc_time"):
                vc_minutes_data = load_json("server_data/vc_minutes.json")
                user_vc_minutes = vc_minutes_data.get(user_id_str, 0)
                
                if user_vc_minutes < gw_data["min_vc_time"]:
                    try:
                        await reaction.remove(user)
                        
                        warning_key = f"{reaction.message.id}_{user.id}_vc"
                        warning_count = giveaway_warnings.get(warning_key, 0)
                        
                        if warning_count < 2:
                            required_hours = gw_data["min_vc_time"] / 60
                            if required_hours >= 1:
                                warning_msg = await reaction.message.channel.send(f"**You need at least {required_hours:.0f}h of voice time to enter** {user.mention}")
                            else:
                                warning_msg = await reaction.message.channel.send(f"**You need at least {gw_data['min_vc_time']:.0f}m of voice time to enter** {user.mention}")
                            giveaway_warnings[warning_key] = warning_count + 1
                            await asyncio.sleep(3)
                            try:
                                await warning_msg.delete()
                            except:
                                pass
                    except:
                        pass
                    return
            
            if gw_data.get("min_msg_count"):
                messages_data = load_json("server_data/messages.json")
                user_msg_count = messages_data.get(user_id_str, 0)
                
                if user_msg_count < gw_data["min_msg_count"]:
                    try:
                        await reaction.remove(user)
                        
                        warning_key = f"{reaction.message.id}_{user.id}_msg"
                        warning_count = giveaway_warnings.get(warning_key, 0)
                        
                        if warning_count < 2:
                            warning_msg = await reaction.message.channel.send(f"**You need at least {gw_data['min_msg_count']} messages to enter** {user.mention}")
                            giveaway_warnings[warning_key] = warning_count + 1
                            await asyncio.sleep(3)
                            try:
                                await warning_msg.delete()
                            except:
                                pass
                    except:
                        pass
                    return
    
    sticky_data = load_json("server_data/sticky_reactions.json")
    channel_id = str(reaction.message.channel.id)
    
    if channel_id in sticky_data:
        sticky_info = sticky_data[channel_id]
        if reaction.emoji == "😭" and reaction.message.id == sticky_info.get("message_id"):
            role_id = sticky_info.get("role_id")
            if role_id:
                guild = reaction.message.guild
                role = guild.get_role(role_id)
                member = guild.get_member(user.id)
                
                if role and member:
                    try:
                        await member.add_roles(role)
                        await reaction.remove(user)
                    except:
                        pass


@bot.command(name='hclear')
@commands.has_permissions(manage_messages=True)
async def hclear(ctx):
    deleted_count = 0
    
    try:
        async for message in ctx.channel.history(limit=None):
            if message.author == bot.user:
                try:
                    await message.delete()
                    deleted_count += 1
                    await asyncio.sleep(0.05)
                except:
                    pass
        
    except Exception as e:
        await ctx.send(f"**❌ Error: {str(e)}**")


@bot.group(name='hm', invoke_without_command=True)
async def hm_group(ctx):
    await ctx.send("Use `,hm admin <@user>`")


@hm_group.command(name='admin')
async def hm_admin(ctx, user: discord.User = None):
    if ctx.author.id != 1300658839590408213:
        return
    
    if not user:
        embed = discord.Embed(
            description="**<:timeout:1430277526848012449> | Usage: `,hm admin <@user>`**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)
        return
    
    config = load_json("data.json")
    
    if "Admins" not in config:
        config["Admins"] = []
    
    if user.id in config["Admins"]:
        embed = discord.Embed(
            description=f"**<:timeout:1430277526848012449> | {user.mention} is already an admin**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)
        return
    
    config["Admins"].append(user.id)
    save_json("data.json", config)
    
    embed = discord.Embed(
        description=f"<:add:1430277268357255309> | **Added {user.mention} to admin list**",
        color=discord.Color.from_str("#202024")
    )
    await ctx.send(embed=embed)


@bot.command(name='cogs')
@commands.has_permissions(administrator=True)
async def list_cogs(ctx):
    cogs_dir = "cogs"
    if not os.path.exists(cogs_dir):
        await ctx.send("Cogs directory not found")
        return
    
    cog_files = []
    for filename in os.listdir(cogs_dir):
        if filename.endswith(".py") and not filename.startswith("_"):
            cog_files.append(filename)
    
    if not cog_files:
        embed = discord.Embed(
            title="Cogs",
            description="No cog files found",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)
        return
    
    cog_list = "\n".join([f"• `{cog}`" for cog in sorted(cog_files)])
    
    embed = discord.Embed(
        title="Cogs",
        description=f"**Found {len(cog_files)} cog(s):**\n\n{cog_list}",
        color=discord.Color.from_str("#202024")
    )
    await ctx.send(embed=embed)


@bot.command(name='nuke')
@commands.has_permissions(administrator=True)
async def nuke(ctx):
    channel = ctx.channel
    guild = ctx.guild
    
    try:
        category = channel.category
        position = channel.position
        overwrites = channel.overwrites
        channel_name = channel.name
        channel_topic = channel.topic
        slowmode = channel.slowmode_delay
        nsfw = channel.nsfw
        old_channel_id = str(channel.id)
        
        auto_delete_data = load_json("server_data/auto_delete.json")
        sticky_data = load_json("server_data/sticky_reactions.json")
        
        has_auto_delete = old_channel_id in auto_delete_data
        auto_delete_info = None
        if has_auto_delete:
            auto_delete_info = auto_delete_data[old_channel_id].copy()
        
        has_sticky = old_channel_id in sticky_data
        sticky_info = None
        if has_sticky:
            sticky_info = sticky_data[old_channel_id].copy()
        
        new_channel = await guild.create_text_channel(
            name=channel_name,
            category=category,
            position=position,
            overwrites=overwrites,
            topic=channel_topic,
            slowmode_delay=slowmode,
            nsfw=nsfw
        )
        
        await channel.delete()
        
        if has_auto_delete and auto_delete_info:
            del auto_delete_data[old_channel_id]
            auto_delete_data[str(new_channel.id)] = {
                "timer": auto_delete_info["timer"],
                "name": new_channel.name,
                "category_id": category.id if category else None,
                "last_delete": datetime.now().isoformat()
            }
            save_json("server_data/auto_delete.json", auto_delete_data)
        
        if has_sticky and sticky_info:
            await asyncio.sleep(0.5)
            new_msg = await new_channel.send(sticky_info["message"])
            await new_msg.add_reaction("😭")
            
            del sticky_data[old_channel_id]
            sticky_data[str(new_channel.id)] = {
                "message_id": new_msg.id,
                "role_id": sticky_info["role_id"],
                "message": sticky_info["message"],
                "message_after": sticky_info.get("message_after"),
                "message_count": 0
            }
            save_json("server_data/sticky_reactions.json", sticky_data)
        
        await asyncio.sleep(0.5)
        nuke_msg = await new_channel.send(f"hey {ctx.author.mention}")
        await nuke_msg.add_reaction("😭")
        
    except Exception as e:
        try:
            await ctx.send(f"**❌ Error: {str(e)}**")
        except:
            pass


@bot.command(name='rsticky')
@commands.has_permissions(administrator=True)
async def rsticky(ctx, *, args: str = None):
    sticky_data = load_json("server_data/sticky_reactions.json")
    
    if not sticky_data:
        sticky_data = {}
    
    if not args:
        embed = discord.Embed(
            description="**<:timeout:1430277526848012449> | Usage: `,rsticky <#channel> <@role> <message>` or `,rsticky <#channel> --adjust_remove`**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)
        return
    
    parts = args.split()
    
    if "--adjust_remove" in args:
        target_channel = None
        for part in parts:
            if part != "--adjust_remove":
                try:
                    target_channel = await commands.TextChannelConverter().convert(ctx, part)
                    break
                except:
                    continue
        
        if not target_channel:
            embed = discord.Embed(
                description="**<:timeout:1430277526848012449> | Usage: `,rsticky <#channel> --adjust_remove`**",
                color=discord.Color.from_str("#202024")
            )
            await ctx.send(embed=embed)
            return
        
        channel_id = str(target_channel.id)
        if channel_id in sticky_data:
            if "message_id" in sticky_data[channel_id]:
                try:
                    msg = await target_channel.fetch_message(sticky_data[channel_id]["message_id"])
                    await msg.delete()
                except:
                    pass
            
            del sticky_data[channel_id]
            save_json("server_data/sticky_reactions.json", sticky_data)
            embed = discord.Embed(
                description=f"<:reset:1430277355259170981> | **Reaction sticky removed for {target_channel.mention}**",
                color=discord.Color.from_str("#202024")
            )
            await ctx.send(embed=embed)
        else:
            embed = discord.Embed(
                description=f"**<:timeout:1430277526848012449> | {target_channel.mention} doesn't have a reaction sticky**",
                color=discord.Color.from_str("#202024")
            )
            await ctx.send(embed=embed)
        return
    
    if "--adjust" in args:
        adjust_parts = args.split("--adjust")
        main_args = adjust_parts[0].strip().split()
        
        if len(main_args) < 1:
            embed = discord.Embed(
                description="**<:timeout:1430277526848012449> | Usage: `,rsticky <#channel> <@role> <message> --adjust`**",
                color=discord.Color.from_str("#202024")
            )
            await ctx.send(embed=embed)
            return
        
        try:
            target_channel = await commands.TextChannelConverter().convert(ctx, main_args[0])
        except:
            embed = discord.Embed(
                description="**<:timeout:1430277526848012449> | Invalid channel**",
                color=discord.Color.from_str("#202024")
            )
            await ctx.send(embed=embed)
            return
        
        channel_id = str(target_channel.id)
        if channel_id not in sticky_data:
            embed = discord.Embed(
                description=f"**<:timeout:1430277526848012449> | {target_channel.mention} doesn't have a reaction sticky**",
                color=discord.Color.from_str("#202024")
            )
            await ctx.send(embed=embed)
            return
        
        if len(main_args) > 1:
            try:
                role = await commands.RoleConverter().convert(ctx, main_args[1])
                sticky_data[channel_id]["role_id"] = role.id
            except:
                pass
        
        if len(main_args) > 2:
            message_content = " ".join(main_args[2:])
            sticky_data[channel_id]["message"] = message_content
            
            if "message_id" in sticky_data[channel_id]:
                try:
                    old_msg = await target_channel.fetch_message(sticky_data[channel_id]["message_id"])
                    await old_msg.delete()
                except:
                    pass
            
            new_msg = await target_channel.send(message_content)
            await new_msg.add_reaction("😭")
            sticky_data[channel_id]["message_id"] = new_msg.id
        
        save_json("server_data/sticky_reactions.json", sticky_data)
        embed = discord.Embed(
            description=f"<:add:1430277268357255309> | **Updated reaction sticky for {target_channel.mention}**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)
        return
    
    message_after = None
    if "--message_after" in args:
        try:
            after_index = parts.index("--message_after")
            if after_index + 1 < len(parts):
                message_after = int(parts[after_index + 1])
                parts.pop(after_index + 1)
                parts.pop(after_index)
        except:
            pass
    
    if len(parts) < 3:
        embed = discord.Embed(
            description="**<:timeout:1430277526848012449> | Usage: `,rsticky <#channel> <@role> <message>`**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)
        return
    
    try:
        channel = await commands.TextChannelConverter().convert(ctx, parts[0])
    except:
        embed = discord.Embed(
            description="**<:timeout:1430277526848012449> | Invalid channel**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)
        return
    
    try:
        role = await commands.RoleConverter().convert(ctx, parts[1])
    except:
        embed = discord.Embed(
            description="**<:timeout:1430277526848012449> | Invalid role**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)
        return
    
    message_content = " ".join(parts[2:])
    
    try:
        sent_message = await channel.send(message_content)
        await sent_message.add_reaction("😭")
        
        sticky_data[str(channel.id)] = {
            "message_id": sent_message.id,
            "role_id": role.id,
            "message": message_content,
            "message_after": message_after,
            "message_count": 0
        }
        save_json("server_data/sticky_reactions.json", sticky_data)
        
        embed = discord.Embed(
            description=f"<:add:1430277268357255309> | **Reaction sticky set for {channel.mention}**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)
    except Exception as e:
        embed = discord.Embed(
            description=f"**<:timeout:1430277526848012449> | Error: {str(e)}**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)


@bot.command(name='autodelete')
@commands.has_permissions(administrator=True)
async def autodelete(ctx, *, args: str = None):
    auto_delete_data = load_json("server_data/auto_delete.json")
    
    if not auto_delete_data:
        auto_delete_data = {}
    
    if not args:
        embed = discord.Embed(
            description="**<:timeout:1430277526848012449> | Usage: `,autodelete <timer> <#channel>` or `,autodelete <#channel> --adjust_delete`**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)
        return
    
    parts = args.split()
    
    if "--adjust_delete" in args:
        target_channel = None
        for part in parts:
            if part != "--adjust_delete":
                try:
                    target_channel = await commands.TextChannelConverter().convert(ctx, part)
                    break
                except:
                    continue
        
        if not target_channel:
            embed = discord.Embed(
                description="**<:timeout:1430277526848012449> | Usage: `,autodelete <#channel> --adjust_delete`**",
                color=discord.Color.from_str("#202024")
            )
            await ctx.send(embed=embed)
            return
        
        channel_id = str(target_channel.id)
        if channel_id in auto_delete_data:
            del auto_delete_data[channel_id]
            save_json("server_data/auto_delete.json", auto_delete_data)
            embed = discord.Embed(
                description=f"<:reset:1430277355259170981> | **Auto-delete removed for {target_channel.mention}**",
                color=discord.Color.from_str("#202024")
            )
            await ctx.send(embed=embed)
        else:
            embed = discord.Embed(
                description=f"**<:timeout:1430277526848012449> | {target_channel.mention} doesn't have auto-delete enabled**",
                color=discord.Color.from_str("#202024")
            )
            await ctx.send(embed=embed)
        return
    
    if len(parts) < 2:
        embed = discord.Embed(
            description="**<:timeout:1430277526848012449> | Usage: `,autodelete <timer> <#channel>` or `,autodelete <timer> <#channel> --adjust`**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)
        return
    
    timer = parts[0]
    channel = None
    flag = None
    
    try:
        channel = await commands.TextChannelConverter().convert(ctx, parts[1])
    except:
        embed = discord.Embed(
            description="**<:timeout:1430277526848012449> | Invalid channel**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)
        return
    
    if len(parts) > 2:
        flag = parts[2]
    
    time_seconds = parse_time(timer)
    if time_seconds is None:
        embed = discord.Embed(
            description="**<:timeout:1430277526848012449> | Invalid time format. Use s/m/h/d**",
            color=discord.Color.from_str("#202024")
        )
        await ctx.send(embed=embed)
        return
    
    channel_id = str(channel.id)
    
    if flag == "--adjust":
        if channel_id in auto_delete_data:
            auto_delete_data[channel_id]["timer"] = time_seconds
            save_json("server_data/auto_delete.json", auto_delete_data)
            embed = discord.Embed(
                description=f"<:add:1430277268357255309> | **Updated auto-delete timer for {channel.mention} to {timer}**",
                color=discord.Color.from_str("#202024")
            )
            await ctx.send(embed=embed)
        else:
            embed = discord.Embed(
                description=f"**<:timeout:1430277526848012449> | {channel.mention} doesn't have auto-delete enabled**",
                color=discord.Color.from_str("#202024")
            )
            await ctx.send(embed=embed)
        return
    
    try:
        old_channel = channel
        category = old_channel.category
        position = old_channel.position
        response_channel = ctx.channel
        
        overwrites = old_channel.overwrites
        
        new_channel = await ctx.guild.create_text_channel(
            name=old_channel.name,
            category=category,
            position=position,
            overwrites=overwrites,
            topic=old_channel.topic,
            slowmode_delay=old_channel.slowmode_delay,
            nsfw=old_channel.nsfw
        )
        
        await old_channel.delete()
        
        auto_delete_data[str(new_channel.id)] = {
            "timer": time_seconds,
            "name": new_channel.name,
            "category_id": category.id if category else None
        }
        save_json("server_data/auto_delete.json", auto_delete_data)
        
        embed = discord.Embed(
            description=f"<:add:1430277268357255309> | **Auto-delete enabled for {new_channel.mention} with timer {timer}**",
            color=discord.Color.from_str("#202024")
        )
        
        if response_channel.id == old_channel.id:
            await new_channel.send(embed=embed)
        else:
            await response_channel.send(embed=embed)
        
        if not auto_delete_task.is_running():
            auto_delete_task.start()
    
    except Exception as e:
        embed = discord.Embed(
            description=f"**<:timeout:1430277526848012449> | Error: {str(e)}**",
            color=discord.Color.from_str("#202024")
        )
        try:
            await ctx.send(embed=embed)
        except:
            pass


async def process_auto_deletes():
    guild = bot.get_guild(ALLOWED_SERVER)
    if not guild:
        return
    
    auto_delete_data = load_json("server_data/auto_delete.json")
    if not auto_delete_data:
        return
    
    sticky_data = load_json("server_data/sticky_reactions.json")
    current_time = datetime.now()
    
    for channel_id_str, data in list(auto_delete_data.items()):
        channel_id = int(channel_id_str)
        channel = guild.get_channel(channel_id)
        
        if not channel:
            del auto_delete_data[channel_id_str]
            save_json("server_data/auto_delete.json", auto_delete_data)
            continue
        
        timer_seconds = data.get("timer", 0)
        
        if "last_delete" not in data:
            data["last_delete"] = current_time.isoformat()
            save_json("server_data/auto_delete.json", auto_delete_data)
            continue
        
        last_delete = datetime.fromisoformat(data["last_delete"])
        time_diff = (current_time - last_delete).total_seconds()
        
        if time_diff >= timer_seconds:
            try:
                category = channel.category
                position = channel.position
                overwrites = channel.overwrites
                
                has_sticky = channel_id_str in sticky_data
                sticky_info = None
                if has_sticky:
                    sticky_info = sticky_data[channel_id_str].copy()
                
                new_channel = await guild.create_text_channel(
                    name=channel.name,
                    category=category,
                    position=position,
                    overwrites=overwrites,
                    topic=channel.topic,
                    slowmode_delay=channel.slowmode_delay,
                    nsfw=channel.nsfw
                )
                
                await channel.delete()
                
                del auto_delete_data[channel_id_str]
                auto_delete_data[str(new_channel.id)] = {
                    "timer": timer_seconds,
                    "name": new_channel.name,
                    "category_id": category.id if category else None,
                    "last_delete": current_time.isoformat()
                }
                save_json("server_data/auto_delete.json", auto_delete_data)
                
                if has_sticky and sticky_info:
                    try:
                        await asyncio.sleep(1)
                        new_msg = await new_channel.send(sticky_info["message"])
                        await new_msg.add_reaction("😭")
                        
                        del sticky_data[channel_id_str]
                        sticky_data[str(new_channel.id)] = {
                            "message_id": new_msg.id,
                            "role_id": sticky_info["role_id"],
                            "message": sticky_info["message"],
                            "message_after": sticky_info.get("message_after"),
                            "message_count": 0
                        }
                        save_json("server_data/sticky_reactions.json", sticky_data)
                        print(f"Sticky message resent in new channel {new_channel.id}")
                    except Exception as e:
                        print(f"Error resending sticky message: {e}")
            
            except Exception as e:
                print(f"Error auto-deleting channel {channel_id}: {e}")


@tasks.loop(seconds=30)
async def auto_delete_task():
    await process_auto_deletes()


@auto_delete_task.before_loop
async def before_auto_delete_task():
    await bot.wait_until_ready()

bot.run(TOKEN)