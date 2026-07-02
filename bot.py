import logging
import asyncio
import httpx
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
import os
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

# 1. SETUP CREDENTIALS
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
HERO_SMS_API_KEY = os.getenv("HERO_SMS_API_KEY")
BASE_URL = "https://hero-sms.com/stubs/handler_api.php"

# 2. FIXED SYSTEM FILTERS
UK_COUNTRY_CODE = "16"       
INSTAGRAM_SERVICE = "ig"     
MAX_PRICE_ALLOWED = "0.06"   

# 3. TEXT INSTRUCTIONS TEMPLATE
# This string will be reused whenever someone opens the bot or chats with it.
WELCOME_TEXT = (
    "👋 **Welcome to the Premium Threads Bot!**\n\n"
    "This bot allows you to request temporary UK phone numbers to verify Instagram or Threads accounts.\n\n"
    "⚙️ **How to Use:**\n"
    "1️⃣ Type `/buy ig` to automatically request a UK number.\n"
    "2️⃣ The bot will find the cheapest number available (Max $0.06).\n"
    "3️⃣ Copy the number, paste it into Instagram, and send the SMS code.\n"
    "4️⃣ Wait right here! The bot will automatically display your code as soon as it arrives.\n\n"
    "👉 **Available Commands:**\n"
    "• `/buy ig` - Order a new UK Instagram number\n"
    "• `/start` - Show these instructions again"
)


async def poll_for_sms(activation_id: str, update: Update):
    """Checks every 7 seconds for the Instagram SMS code up to 5 minutes."""
    params = {
        "api_key": HERO_SMS_API_KEY,
        "action": "getStatus",
        "id": activation_id
    }
    async with httpx.AsyncClient() as client:
        for attempt in range(40):
            await asyncio.sleep(7)
            try:
                response = await client.get(BASE_URL, params=params)
                status_text = response.text
                if "STATUS_OK" in status_text:
                    sms_code = status_text.split(":")[1]
                    await update.message.reply_text(
                        f"📩 **Instagram/Threads Code Received!**\n\nCode: `{sms_code}`", 
                        parse_mode="Markdown"
                    )
                    return
                elif "STATUS_CANCEL" in status_text:
                    await update.message.reply_text("❌ This activation transaction was cancelled.")
                    return
            except Exception as e:
                logging.error(f"Polling error: {e}")
                
        await update.message.reply_text("⏳ Timeout: No Instagram verification SMS arrived. The number session has closed.")


# NEW / UPDATE: Handler for /start command
async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Triggers when a user sends /start"""
    await update.message.reply_text(WELCOME_TEXT, parse_mode="Markdown")


# NEW: Handler for any regular chat/text message
async def unknown_message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Triggers when a user types anything else (reminds them of the instructions)"""
    await update.message.reply_text(
        "⚠️ I didn't recognize that command.\n\n" + WELCOME_TEXT, 
        parse_mode="Markdown"
    )


async def buy_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Triggers when a user types /buy, retrying up to 3 times if stock vanishes."""
    await update.message.reply_text("Searching for available UK numbers for Instagram...")

    buy_params = {
        "api_key": HERO_SMS_API_KEY,
        "action": "getNumber",
        "service": INSTAGRAM_SERVICE,
        "country": UK_COUNTRY_CODE,
        "maxPrice": MAX_PRICE_ALLOWED  
    }
    
    max_retries = 3
    async with httpx.AsyncClient() as client:
        for attempt in range(max_retries):
            try:
                response = await client.get(BASE_URL, params=buy_params)
                response_text = response.text
                
                if "ACCESS_NUMBER" in response_text:
                    parts = response_text.split(":")
                    activation_id = parts[1]
                    phone_number = parts[2]
                    
                    await update.message.reply_text(
                        f"✅ **UK Instagram Number Allocated!** (Attempt {attempt + 1})\n\n"
                        f"📞 **Phone Number:** `+{phone_number}`\n\n"
                        f"Standing by for the verification code...", 
                        parse_mode="Markdown"
                    )
                    
                    asyncio.create_task(poll_for_sms(activation_id, update))
                    return 
                
                elif "NO_NUMBERS" in response_text or "WRONG_MAX_PRICE" in response_text:
                    if attempt < max_retries - 1:
                        await asyncio.sleep(2)  
                        continue
                    else:
                        await update.message.reply_text(
                            f"❌ No UK Instagram numbers available under ${MAX_PRICE_ALLOWED} right now. Please try again in a moment."
                        )
                        return
                else:
                    await update.message.reply_text(f"❌ Server rejected transaction: {response_text}")
                    return
            except Exception as e:
                logging.error(f"Connection Error: {e}")
                if attempt == max_retries - 1:
                    await update.message.reply_text("❌ System connection error. Please try again.")

def main():
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    
    # Register commands
    app.add_handler(CommandHandler('start', start_command))
    app.add_handler(CommandHandler('buy', buy_command))
    
    # NEW: Catch-all message handler for any regular text that isn't a command
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, unknown_message_handler))
    
    print("Instagram/Threads UK Activation Bot Running with Guide Instructions...")
    app.run_polling()

if __name__ == '__main__':
    main()