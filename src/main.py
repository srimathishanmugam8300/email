import os
import time
import logging
import schedule
from pathlib import Path
from dotenv import load_dotenv

from email_client import EmailClient
from ai_engine import AIEngine
from database import Database
from utils import setup_logging, load_company_data_from_excel


# =========================
# FORCE LOAD .env FROM PROJECT ROOT
# =========================

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"

if not ENV_PATH.exists():
    print(f"ERROR: .env file not found at {ENV_PATH}")
    exit(1)

load_dotenv(dotenv_path=ENV_PATH)


# =========================
# SETUP LOGGING
# =========================

setup_logging()

logger = logging.getLogger(__name__)

logger.info(f".env loaded from: {ENV_PATH}")


# =========================
# READ ENV VARIABLES
# =========================

IMAP_SERVER = os.getenv("IMAP_SERVER")
IMAP_PORT = int(os.getenv("IMAP_PORT", 993))
IMAP_USER = os.getenv("IMAP_USER")
IMAP_PASS = os.getenv("IMAP_PASSWORD")

SMTP_SERVER = os.getenv("SMTP_SERVER")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
SMTP_USER = os.getenv("SMTP_USER")
SMTP_PASS = os.getenv("SMTP_PASSWORD")

OPENROUTER_KEY = os.getenv("OPENROUTER_API_KEY")

CHECK_INTERVAL = int(os.getenv("CHECK_INTERVAL_SECONDS", 60))
DB_PATH = os.getenv("DB_PATH", "email_agent.db")
COMPANY_DATA_XLSX = os.getenv("COMPANY_DATA_XLSX", "company_data.xlsx")


# =========================
# DEBUG CHECK
# =========================

logger.info(f"IMAP_USER loaded: {IMAP_USER}")
logger.info(f"SMTP_USER loaded: {SMTP_USER}")


# =========================
# VALIDATE CONFIG
# =========================

if not IMAP_USER or not IMAP_PASS:
    logger.error("IMAP credentials missing. Check .env file.")
    exit(1)

if not SMTP_USER or not SMTP_PASS:
    logger.error("SMTP credentials missing. Check .env file.")
    exit(1)

if not OPENROUTER_KEY:
    logger.warning("OpenRouter API key missing. AI replies may fail.")


# =========================
# INITIALIZE COMPONENTS
# =========================

logger.info("Initializing database...")
db = Database(DB_PATH)

logger.info("Initializing email client...")
email_client = EmailClient(
    IMAP_SERVER,
    IMAP_PORT,
    IMAP_USER,
    IMAP_PASS,
    SMTP_SERVER,
    SMTP_PORT,
    SMTP_USER,
    SMTP_PASS
)

logger.info("Initializing AI engine...")
company_data_path = BASE_DIR / COMPANY_DATA_XLSX
company_data_text = load_company_data_from_excel(str(company_data_path))
if company_data_text:
    logger.info(f"Loaded company data from Excel: {company_data_path}")
else:
    logger.info(f"No Excel data loaded. Checked: {company_data_path}")

ai_engine = AIEngine(OPENROUTER_KEY, company_data_text=company_data_text)


# =========================
# EMAIL FILTER
# =========================

def filter_email(email_data):

    sender = email_data["sender"].lower()
    subject = email_data["subject"].lower()
    body = email_data["body"].lower()

    # Skip automated senders
    auto_senders = ["no-reply", "noreply", "donotreply"]

    if any(x in sender for x in auto_senders):
        logger.info(f"Filtered automated email: {sender}")
        return False


    # Skip OTP / Security emails
    otp_keywords = [
        "otp",
        "verification code",
        "password reset",
        "security alert",
        "login attempt",
    ]

    if any(x in subject for x in otp_keywords) or any(x in body for x in otp_keywords):
        logger.info(f"Filtered OTP email: {subject}")
        return False


    # Skip social media notifications
    social_keywords = [
        "linkedin",
        "facebook",
        "twitter",
        "liked your",
        "commented on",
        "new connection",
    ]

    if any(x in subject for x in social_keywords):
        logger.info(f"Filtered social email: {subject}")
        return False


    # Skip newsletters
    if "unsubscribe" in body and len(body) > 2000:
        logger.info(f"Filtered newsletter: {subject}")
        return False


    return True


# =========================
# PROCESS EMAILS
# =========================

def process_emails():

    logger.info("Checking inbox for new emails...")

    try:

        unread_emails = email_client.fetch_unread_emails()

        logger.info(f"Unread emails found: {len(unread_emails)}")

        for email_data in unread_emails:

            email_id = email_data["id"]
            sender = email_data["sender"]
            subject = email_data["subject"]

            # Skip if already processed
            if db.is_email_processed(email_id):

                logger.info(f"Already processed: {subject}")

                email_client.mark_email_read(email_id)

                continue


            # Apply filter
            if not filter_email(email_data):

                db.mark_email_processed(
                    email_data,
                    "",
                    status="IGNORED"
                )

                email_client.mark_email_read(email_id)

                continue


            # Safe logging to avoid Unicode errors
            safe_subject = subject.encode('ascii', 'ignore').decode('ascii')


            # SPAM DETECTION
            if ai_engine.detect_spam(email_data["body"], sender):
                logger.info(f"SPAM_DETECTED: {safe_subject}")
                
                db.mark_email_processed(
                    email_data,
                    "SPAM_DETECTED",
                    status="SPAM"
                )
                
                email_client.mark_email_read(email_id)
                continue


            logger.info(f"Generating reply for: {safe_subject}")


            # Context placeholder
            context = "Previous email context unavailable."


            reply = ai_engine.generate_reply(
                email_data["body"],
                sender,
                context
            )


            if not reply:
                logger.error("AI reply generation failed")
                continue


            sent = email_client.send_reply(
                sender,
                subject,
                reply,
                message_id=email_data.get("message_id")
            )


            if sent:

                logger.info("Reply sent successfully")

                db.mark_email_processed(
                    email_data,
                    reply,
                    status="REPLIED"
                )

                email_client.mark_email_read(email_id)

            else:

                logger.error("SMTP send failed")


    except Exception as e:

        logger.error(f"Processing error: {e}")


# =========================
# SCHEDULER
# =========================

def run_scheduler():

    logger.info(f"Agent started. Interval: {CHECK_INTERVAL} seconds")

    # Run once immediately
    process_emails()

    # Schedule recurring
    schedule.every(CHECK_INTERVAL).seconds.do(process_emails)

    while True:

        schedule.run_pending()

        time.sleep(1)


if __name__ == "__main__":

    run_scheduler()