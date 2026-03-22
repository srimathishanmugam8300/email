import sqlite3
import os
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

class Database:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.init_db()

    def get_connection(self):
        return sqlite3.connect(self.db_path)

    def init_db(self):
        """Initialize the database with required tables."""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Create table for storing email metadata and processing status
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS processed_emails (
                email_id TEXT PRIMARY KEY,
                thread_id TEXT,
                sender TEXT,
                subject TEXT,
                body TEXT,
                reply_body TEXT,
                processed_at TIMESTAMP,
                status TEXT
            )
        ''')
        
        conn.commit()
        conn.close()
        logger.info("Database initialized successfully.")

    def is_email_processed(self, email_id: str) -> bool:
        """Check if an email has already been processed."""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT 1 FROM processed_emails WHERE email_id = ?', (email_id,))
        result = cursor.fetchone()
        conn.close()
        return result is not None

    def mark_email_processed(self, email_data: dict, reply_body: str, status: str = "PROCESSED"):
        """Save processed email details to the database."""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            cursor.execute('''
                INSERT INTO processed_emails (email_id, thread_id, sender, subject, body, reply_body, processed_at, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                email_data.get('email_id'),
                email_data.get('thread_id'),
                email_data.get('sender'),
                email_data.get('subject'),
                email_data.get('body'),
                reply_body,
                datetime.now(),
                status
            ))
            conn.commit()
            logger.info(f"Email {email_data.get('email_id')} marked as processed.")
        except sqlite3.IntegrityError:
             logger.warning(f"Email {email_data.get('email_id')} already exists in database.")
        finally:
            conn.close()
