import time
import firebase_admin
from firebase_admin import credentials, db
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes, CallbackQueryHandler

# ---------------- CONFIG ----------------
BOT_TOKEN = "8335385877:AAFtL0x8596BmDvBHe4IpaOLDHEfBKUx2-Q"
FIREBASE_DB_URL = "https://pixelfrog-5eddd-default-rtdb.firebaseio.com"
REFERRAL_EARNING_AMOUNT = 50
DAILY_BONUS = 100
MIN_WITHDRAW = 20000
BOT_USERNAME = "PXFCoinBot"
BANNER_URL = "https://i.postimg.cc/13QCPsD1/Chat-GPT-Image-Aug-21-2025-08-15-37-AM-640x360.png"

# Optional: admin chat id to notify about withdrawals (set to None if not used)
ADMIN_CHAT_ID = None  # Example: "123456789"

# ---------------- FIREBASE INIT ----------------
cred = credentials.Certificate("serviceAccountKey.json")
firebase_admin.initialize_app(cred, {'databaseURL': FIREBASE_DB_URL})
users_ref = db.reference("users")
withdrawals_ref = db.reference("withdrawals")

# ---------------- HELPERS ----------------
def get_user(chat_id: str):
    return users_ref.child(chat_id).get()

def update_user(chat_id: str, data: dict):
    users_ref.child(chat_id).update(data)

def set_user(chat_id: str, data: dict):
    users_ref.child(chat_id).set(data)

def referral_link(chat_id: str):
    return f"https://t.me/{BOT_USERNAME}?start={chat_id}"

def number_format(num):
    try:
        return f"{int(num):,}"
    except Exception:
        return "0"

def get_top_users(limit=10):
    all_users = users_ref.get() or {}
    # all_users is a dict keyed by chatId
    sorted_users = sorted(all_users.values(), key=lambda x: x.get("balance", 0), reverse=True)
    return sorted_users[:limit]

def daily_bonus():
    top3 = get_top_users(3)
    for user in top3:
        new_balance = user.get("balance", 0) + DAILY_BONUS
        update_user(user["chatId"], {"balance": new_balance})

# ---------------- COMMANDS ----------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.effective_chat.id)
    args = context.args
    referred_by = args[0] if args else None

    user = get_user(chat_id)
    username = update.effective_user.username or update.effective_user.first_name

    if not user:
        user = {
            "chatId": chat_id,
            "username": username,
            "balance": 0,
            "referrals": 0,
            "referredBy": None,
            "wallet": None,
            "lastWithdrawal": 0,
            "joinedAt": int(time.time()*1000)
        }
        set_user(chat_id, user)
    else:
        update_user(chat_id, {"username": username})

    # ---------------- REFERRAL BONUS (Instant Add) ----------------
    # If user was started with a referral (start <referrer_chat_id>)
    try:
        if referred_by and referred_by != chat_id:
            # Ensure this user hasn't already been marked as referred
            if not user.get("referredBy"):
                ref_user = get_user(referred_by)
                if ref_user:
                    # Update referrer's balance and referral count
                    new_balance = ref_user.get("balance", 0) + REFERRAL_EARNING_AMOUNT
                    update_user(referred_by, {
                        "balance": new_balance,
                        "referrals": ref_user.get("referrals", 0) + 1
                    })
                    # Mark this user as referred
                    update_user(chat_id, {"referredBy": referred_by})

                    # Send pro notification to referrer
                    ref_msg = (
                        f"🎉 <b>Referral Joined!</b>\n\n"
                        f"👤 User: {('@' + username) if username else 'New User'}\n"
                        f"💰 You earned: <b>{REFERRAL_EARNING_AMOUNT} PXF</b>\n"
                        f"🏦 New Balance: {number_format(new_balance)} PXF"
                    )
                    try:
                        await context.bot.send_message(ref_user["chatId"], ref_msg, parse_mode="HTML")
                    except Exception:
                        # ignore send errors (user may have blocked bot)
                        pass
    except Exception:
        # keep going if referral logic fails for some reason
        pass

    # Welcome message with buttons
    keyboard = [
        [InlineKeyboardButton("▶ Play", url=f"http://t.me/{BOT_USERNAME}/App")],
        [InlineKeyboardButton("🌐 Community", url="https://t.me/pixelfrog_pxf")],
        [InlineKeyboardButton("📊 Main Menu", callback_data="main_menu")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    welcome_text = (
        f"🐸 Welcome to <b>PXF</b>, @{username}!\n\n"
        f"Earn and play with PXF coins!\n\n"
        f"Invite friends using your referral link:\n{referral_link(chat_id)}"
    )
    try:
        await context.bot.send_photo(chat_id=chat_id, photo=BANNER_URL, caption=welcome_text, parse_mode="HTML", reply_markup=reply_markup)
    except Exception:
        # fallback to text if photo fails
        await context.bot.send_message(chat_id=chat_id, text=welcome_text, parse_mode="HTML", reply_markup=reply_markup)

# ---------------- ADDITIONAL COMMANDS ----------------
async def profile_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.effective_chat.id)
    user = get_user(chat_id)
    if not user:
        return await update.message.reply_text("❌ Please /start first.")
    text = (
        f"👤 User: @{user.get('username','N/A')}\n"
        f"🆔 ID: {user.get('chatId', chat_id)}\n\n"
        f"💰 Balance: {number_format(user.get('balance', 0))} PXF\n"
        f"🤝 Referrals: {number_format(user.get('referrals', 0))}\n\n"
        f"🔗 Referral Link:\n{referral_link(chat_id)}"
    )
    await update.message.reply_text(text)

async def refer_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.effective_chat.id)
    text = f"📣 Invite friends and earn {REFERRAL_EARNING_AMOUNT} PXF!\nYour link: {referral_link(chat_id)}"
    await update.message.reply_text(text)

# ---------------- MAIN MENU ----------------
async def main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # This function supports both callback and command triggers
    if update.callback_query:
        chat_id = str(update.callback_query.message.chat.id)
        send_method = update.callback_query.message.edit_text
    else:
        chat_id = str(update.effective_chat.id)
        send_method = context.bot.send_message

    keyboard = [
        [InlineKeyboardButton("👤 Profile", callback_data="profile")],
        [InlineKeyboardButton("💸 Withdraw", callback_data="withdraw")],
        [InlineKeyboardButton("📣 Refer", callback_data="refer")],
        [InlineKeyboardButton("🏆 Leaderboard", callback_data="leaderboard")]
    ]
    await send_method("🔹 Main Menu:", reply_markup=InlineKeyboardMarkup(keyboard))

# ---------------- CALLBACK HANDLER ----------------
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    chat_id = str(query.message.chat.id)
    user = get_user(chat_id) or {"chatId": chat_id, "username": "N/A", "balance": 0, "referrals": 0}
    data = query.data

    if data == "main_menu":
        await main_menu(update, context)

    elif data == "profile":
        text = (
            f"👤 User: @{user.get('username', 'N/A')}\n"
            f"🆔 ID: {user.get('chatId', chat_id)}\n\n"
            f"💰 Balance: {number_format(user.get('balance', 0))} PXF\n"
            f"🤝 Referrals: {number_format(user.get('referrals', 0))}\n\n"
            f"🔗 Referral Link:\n{referral_link(chat_id)}"
        )
        keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="main_menu")]]
        await query.message.edit_text(text, reply_markup=InlineKeyboardMarkup(keyboard))

    elif data == "withdraw":
        if not user.get("wallet"):
            await query.message.edit_text("❌ Please set your wallet first using /withdraw <wallet>")
        else:
            text = f"💸 Withdraw\nCurrent Balance: {number_format(user.get('balance',0))} PXF\nMinimum Withdraw: {MIN_WITHDRAW} PXF\nSend /withdraw <amount> to withdraw."
            keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="main_menu")]]
            await query.message.edit_text(text, reply_markup=InlineKeyboardMarkup(keyboard))

    elif data == "history":
        history = withdrawals_ref.order_by_child("chatId").equal_to(chat_id).get() or {}
        if not history:
            msg = "📜 No withdrawal history found."
        else:
            msg = "📜 Withdraw History:\n\n"
            sorted_history = sorted(history.values(), key=lambda x: x.get("timestamp", 0), reverse=True)
            for h in sorted_history[:10]:
                status_icon = "✅" if h.get("status") == "COMPLETED" else "⏳"
                msg += f"{status_icon} {h.get('amount')} PXF → {h.get('wallet')}\n"
        keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="main_menu")]]
        await query.message.edit_text(msg, reply_markup=InlineKeyboardMarkup(keyboard))

    elif data == "refer":
        text = f"📣 Invite friends and earn {REFERRAL_EARNING_AMOUNT} PXF!\nYour link: {referral_link(chat_id)}"
        keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="main_menu")]]
        await query.message.edit_text(text, reply_markup=InlineKeyboardMarkup(keyboard))

    elif data == "leaderboard":
        top_users = get_top_users(10)
        msg = "🏆 Leaderboard Top 10:\n\n"
        for i, u in enumerate(top_users, 1):
            msg += f"{i}. @{u.get('username','N/A')} - {number_format(u.get('balance',0))} PXF\n"
        keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="main_menu")]]
        await query.message.edit_text(msg, reply_markup=InlineKeyboardMarkup(keyboard))

# ---------------- /WITHDRAW COMMAND ----------------
async def withdraw_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.effective_chat.id)
    user = get_user(chat_id)
    if not user:
        return await update.message.reply_text("❌ Please /start first.")
    if not context.args:
        return await update.message.reply_text("❌ Usage: /withdraw <wallet>  or /withdraw <amount>")

    arg = context.args[0]

    # If arg looks like wallet id (UQ.. or EQ..)
    if arg.upper().startswith("UQ") or arg.upper().startswith("EQ"):
        update_user(chat_id, {"wallet": arg})
        return await update.message.reply_text(f"✅ Wallet set to: {arg}")

    # Otherwise treat as amount
    try:
        amount = int(arg)
    except ValueError:
        return await update.message.reply_text("❌ Invalid input. Use wallet id (UQ/EQ...) or amount as integer.")

    if amount < MIN_WITHDRAW:
        return await update.message.reply_text(f"❌ Minimum withdraw is {MIN_WITHDRAW} PXF.")
    if amount > user.get("balance", 0):
        return await update.message.reply_text("❌ Insufficient balance.")
    if not user.get("wallet"):
        return await update.message.reply_text("❌ Set wallet first using /withdraw <wallet>")

    # Deduct balance & add withdrawal record
    new_balance = user.get("balance", 0) - amount
    update_user(chat_id, {"balance": new_balance, "lastWithdrawal": int(time.time()*1000)})
    wid = f"W_{chat_id}_{int(time.time())}"
    withdrawals_ref.child(wid).set({
        "chatId": chat_id,
        "username": user.get("username"),
        "amount": amount,
        "wallet": user.get("wallet"),
        "status": "PENDING",
        "timestamp": int(time.time()*1000)
    })

    # Notify user
    await update.message.reply_text(
        f"💸 Withdrawal submitted!\nAmount: {amount} PXF\nWallet: {user['wallet']}\nStatus: PENDING"
    )

    # Optional: notify admin about withdrawal
    if ADMIN_CHAT_ID:
        try:
            await context.bot.send_message(
                ADMIN_CHAT_ID,
                f"📥 New Withdrawal Request\nUser: @{user.get('username')}\nAmount: {amount} PXF\nWallet: {user.get('wallet')}\nUserID: {chat_id}\nWid: {wid}"
            )
        except Exception:
            pass

# ---------------- /HELP COMMAND ----------------
async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🐸 Pixel Frog Commands:\n"
        "/start - Start bot with welcome\n"
        "/profile - Show profile\n"
        "/refer - Get referral link\n"
        "/withdraw <amount|wallet> - Withdraw PXF or set wallet\n"
        "/help - Show this help\n"
    )

# ---------------- APP INIT ----------------
if __name__ == "__main__":
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("withdraw", withdraw_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("profile", profile_cmd))
    app.add_handler(CommandHandler("refer", refer_cmd))
    app.add_handler(CallbackQueryHandler(button_handler))

    print("🚀 Pixel Frog Bot is running...")
    app.run_polling()
