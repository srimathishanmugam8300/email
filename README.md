# Autonomous AI Email Reply Agent

This is an autonomous email agent that checks incoming emails, filters them based on content, generates context-aware replies using AI (OpenRouter with Pollinations fallback), and sends replies via SMTP.

## Features

- **Continuous Monitoring**: Checks for new emails every X seconds.
- **Smart Filtering**: Skips spam, automated messages, OTPs, and newsletters.
- **Context Awareness**: Reads previous messages in the thread (simulated via headers for now).
- **AI-Powered**: Uses OpenRouter for primary AI and Pollinations as fallback.
- **Excel Ingestion**: Loads optional company data from `company_data.xlsx` for enriched product info.
- **Strict Product Scope**: Only responds about specific products (Chairs, Tables, Beds, Couches, Wardrobes) with defined IDs.
- **Database Tracking**: Avoids duplicate replies by tracking processed emails in SQLite.
- **Detailed Logging**: Logs all actions for auditing.

## Setup

1.  **Clone the Repository**

2.  **Create Virtual Environment**
    ```bash
    python -m venv venv
    venv\Scripts\activate  # Windows
    # source venv/bin/activate # Linux/Mac
    ```

3.  **Install Dependencies**
    ```bash
    pip install -r requirements.txt
    ```

4.  **Configure Environment**
    - Copy `.env.example` to `.env`.
    - Fill in your IMAP, SMTP, and OpenRouter credentials.

    ```ini
    IMAP_SERVER=imap.gmail.com
    IMAP_PORT=993
    IMAP_USER=your_email@gmail.com
    IMAP_PASSWORD=your_app_password

    SMTP_SERVER=smtp.gmail.com
    SMTP_PORT=587 
    SMTP_USER=your_email@gmail.com
    SMTP_PASSWORD=your_app_password

    OPENROUTER_API_KEY=your_key
    CHECK_INTERVAL_SECONDS=60
    ```

5.  **Run the Agent**
    ```bash
    python src/main.py
    ```

## Notes

- Ensure "Less Secure Apps" access or App Passwords are enabled for Gmail/IMAP provider.
- Be careful with `CHECK_INTERVAL_SECONDS` to avoid rate limiting.
