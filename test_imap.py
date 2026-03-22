import imaplib

IMAP_SERVER = "imap.gmail.com"
EMAIL = "sxoxo8300@gmail.com"
PASSWORD = "cwyhlppboyyoofeb"

try:
    mail = imaplib.IMAP4_SSL(IMAP_SERVER, 993)
    mail.login(EMAIL, PASSWORD)
    print("IMAP connection successful")
    mail.logout()

except Exception as e:
    print("IMAP failed:", e)