import smtplib
import logging
from email.mime.text import MIMEText
from email.utils import formatdate, make_msgid

from imap_tools import MailBox, AND

logger = logging.getLogger(__name__)


class EmailClient:

    def __init__(
        self,
        imap_server,
        imap_port,
        imap_user,
        imap_pass,
        smtp_server,
        smtp_port,
        smtp_user,
        smtp_pass,
    ):

        # IMAP CONFIG
        self.imap_server = imap_server
        self.imap_port = int(imap_port)
        self.imap_user = imap_user
        self.imap_pass = imap_pass

        # SMTP CONFIG
        self.smtp_server = smtp_server
        self.smtp_port = int(smtp_port)
        self.smtp_user = smtp_user
        self.smtp_pass = smtp_pass


    # ==========================
    # FETCH UNREAD EMAILS
    # ==========================
    def fetch_unread_emails(self, mark_seen=False):

        logger.info("Connecting to Gmail IMAP...")

        emails = []

        try:

            # FORCE SSL + INBOX
            with MailBox(
                host=self.imap_server,
                port=self.imap_port,
                timeout=30
            ).login(
                username=self.imap_user,
                password=self.imap_pass,
                initial_folder="INBOX"
            ) as mailbox:

                logger.info("IMAP connection successful")

                messages = mailbox.fetch(
                    AND(seen=False),
                    mark_seen=mark_seen
                )

                for msg in messages:

                    logger.info(f"New email detected: {msg.subject}")

                    email_data = {

                        "id": msg.uid,

                        "sender": msg.from_,

                        "subject": msg.subject or "",

                        "body": msg.text or msg.html or "",

                        "date": msg.date,

                        "message_id": msg.headers.get("Message-ID"),

                        "references": msg.headers.get("References"),

                        "obj": msg

                    }

                    emails.append(email_data)

        except Exception as e:

            logger.error(f"IMAP fetch failed: {e}")

        logger.info(f"Total unread emails fetched: {len(emails)}")

        return emails


    # ==========================
    # MARK EMAIL AS READ
    # ==========================
    def mark_email_read(self, email_id):

        logger.info(f"Marking email as read: {email_id}")

        for attempt in range(2):
            try:
                with MailBox(
                    host=self.imap_server,
                    port=self.imap_port,
                    timeout=10 # Reduced timeout to avoid hanging
                ).login(
                    username=self.imap_user,
                    password=self.imap_pass,
                    initial_folder="INBOX"
                ) as mailbox:

                    mailbox.flag(email_id, "\\Seen", True)
                    logger.info("Email marked as read")
                    return

            except Exception as e:
                logger.error(f"Failed to mark email as read (attempt {attempt+1}): {e}")
                
        logger.error(f"Could not mark email {email_id} as read after 2 attempts.")


    # ==========================
    # SEND REPLY EMAIL
    # ==========================
    def send_reply(self, to_email, subject, body, message_id=None):

        logger.info(f"Preparing reply to: {to_email}")

        try:

            msg = MIMEText(body, "plain", "utf-8")

            if not subject.lower().startswith("re:"):
                msg["Subject"] = f"Re: {subject}"
            else:
                msg["Subject"] = subject

            msg["From"] = self.smtp_user

            msg["To"] = to_email

            msg["Date"] = formatdate(localtime=True)

            msg["Message-ID"] = make_msgid()

            if message_id:
                msg["In-Reply-To"] = message_id
                msg["References"] = message_id


            logger.info("Connecting to SMTP server...")

            try:
                # Use a specific timeout to avoid hanging
                with smtplib.SMTP(self.smtp_server, self.smtp_port, timeout=20) as server:

                    server.ehlo()
                    server.starttls()
                    server.ehlo()

                    server.login(self.smtp_user, self.smtp_pass)

                    server.sendmail(
                        self.smtp_user,
                        to_email,
                        msg.as_string()
                    )

                    logger.info("Reply sent successfully")
                    return True

            except TimeoutError:
                logger.error("SMTP connection timed out.")
                return False

        except Exception as e:

            logger.error(f"SMTP send failed: {e}")

            return False