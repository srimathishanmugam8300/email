import requests
import json
import logging
import re
import os
import time
from pathlib import Path

logger = logging.getLogger(__name__)

class AIEngine:
    def __init__(self, openrouter_key: str, model: str = None, company_data_text: str = ""):
        self.openrouter_key = openrouter_key
        # Default to a free model if none provided
        self.model = model or "google/gemini-2.0-flash-lite-preview-02-05:free"
        self.openrouter_url = "https://openrouter.ai/api/v1/chat/completions"
        self.company_data_text = company_data_text.strip()
        
        # Load structured product data
        self.products = self._load_products()

    def _load_products(self) -> dict:
        """Load product catalog from JSON file."""
        try:
            # Assume data/products.json relative to project root
            # We are in src/ai_engine.py -> parent is src -> parent is project root
            base_dir = Path(__file__).resolve().parent.parent
            json_path = base_dir / "data" / "products.json"
            
            if json_path.exists():
                with open(json_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            else:
                logger.warning(f"Product catalog not found at {json_path}")
                return {}
        except Exception as e:
            logger.error(f"Failed to load product catalog: {e}")
            return {}

    def _format_product_catalog(self) -> str:
        """Format the JSON product catalog into a string for the prompt."""
        if not self.products:
            return "No product catalog available."
            
        catalog_text = []
        for category, items in self.products.items():
            catalog_text.append(f"CATEGORY: {category.upper()}")
            for item in items:
                features = ", ".join(item.get('features', []))
                catalog_text.append(f"- ID: {item['id']}")
                catalog_text.append(f"  Name: {item['name']}")
                if features:
                    catalog_text.append(f"  Features: {features}")
                catalog_text.append(f"  Price: {item['price_range']}")
                catalog_text.append(f"  Warranty: {item['warranty']}")
                catalog_text.append(f"  Delivery: {item['delivery']}")
                catalog_text.append("") # Empty line between items
            catalog_text.append("-------------------")
            
        return "\n".join(catalog_text)

    def generate_reply(self, incoming_email_body: str, sender: str, context: str = "") -> str:
        """
        Generates a reply using OpenRouter (trying multiple free models), then falls back to Pollinations.
        """

        sender_name = self._extract_sender_name(sender)
        prompt = self._construct_prompt(incoming_email_body, sender_name, context)
        
        logger.debug(f"Generated prompt length: {len(prompt)} chars")

        # List of FREE models to try in order (dynamically verified)
        models_to_try = [
            # Check for configured model first
            self.model,
            
            # High quality free models
            "meta-llama/llama-3.3-70b-instruct:free",
            "mistralai/mistral-small-3.1-24b-instruct:free",
            "google/gemma-3-27b-it:free",
            "nousresearch/hermes-3-llama-3.1-405b:free",
            "nvidia/nemotron-3-nano-30b-a3b:free"
        ]
        
        # Deduplicate list preserving order
        unique_models = []
        for m in models_to_try:
            if m and m not in unique_models:
                unique_models.append(m)

        # 1. Try OpenRouter Models
        for model in unique_models:
            try:
                logger.info(f"Attempting OpenRouter with model: {model}...")
                reply = self._call_openrouter(prompt, model)
                if reply:
                    logger.info(f"Success with model: {model}")
                    return reply
            except Exception as e:
                # Log warning but continue to next model
                error_msg = str(e)
                if "402" in error_msg:
                    logger.warning(f"Model {model} requires payment or credits.")
                elif "404" in error_msg:
                    logger.warning(f"Model {model} not found.")
                else:
                    logger.warning(f"Model {model} failed: {error_msg}")

        # 2. Fallback to Pollinations.ai (Retry loop)
        for attempt in range(1, 4):
            try:
                logger.info(f"Falling back to Pollinations.ai (Attempt {attempt}/3)...")
                # Try POST first
                reply = self._call_pollinations(prompt)
                if reply:
                    return reply
                
                logger.warning("Pollinations POST failed, retrying...")
                time.sleep(2)
            except Exception as e:
                logger.error(f"Pollinations attempt {attempt} failed: {e}")

        logger.error("All AI services failed to generate a reply.")
        return None

    def detect_spam(self, email_body: str, sender: str) -> bool:
        """
        Classifies the email as SPAM or LEGITIMATE.
        Returns True if SPAM_DETECTED, else False.
        """
        prompt = self._construct_spam_prompt(email_body, sender)
        system_msg = "You are a specialized spam detection AI. Your only job is to classify emails. Do not generate a reply."

        # List of models to try for classification
        models_to_try = [
            self.model,
            "google/gemini-2.0-flash-lite-preview-02-05:free",
            "meta-llama/llama-3.3-70b-instruct:free"
        ]
        
        unique_models = []
        for m in models_to_try:
            if m and m not in unique_models:
                unique_models.append(m)

        for model in unique_models:
            try:
                reply = self._call_openrouter(prompt, model, system_message=system_msg)
                if reply:
                    # Check for explicit SPAM_DETECTED
                    if "SPAM_DETECTED" in reply:
                        return True
                    # If it says LEGITIMATE or generates a reply (which it shouldn't), treat as legitimate
                    return False
            except Exception as e:
                logger.warning(f"Spam detection model {model} failed: {e}")
        
        # Default to False (Legitimate) if all fail
        return False

    def _construct_spam_prompt(self, body: str, sender: str) -> str:
        return f"""
Analyse the following email context and determine if it is SPAM or LEGITIMATE.

Sender: {sender}
Body:
{body}

RULES FOR SPAM:
- Prize or lottery claims (e.g. "You won an iPhone")
- Cryptocurrency giveaways
- Promotional scams ("Limited time offer", "Click here")
- Suspicious financial offers ("Earn $5000 per day")
- Unknown promotions unrelated to ZERAH (Furniture company)
- Phishing attempts or suspicious links
- Automated promotional spam
- Messages that are not asking for information or assistance

RULES FOR LEGITIMATE:
- Product inquiries (Chairs, sofas, etc.)
- Customer questions ("Do you deliver?")
- Customer complaints ("Order damaged")
- Order related messages
- Business inquiries
- Employee messages (sick leave, HR)

OUTPUT FORMAT:
- If SPAM: return only "SPAM_DETECTED"
- If LEGITIMATE: return only "LEGITIMATE"
"""


    def _extract_sender_name(self, sender: str) -> str:
        """
        Extract sender name from email headers.
        Prevents greeting like 'Dear john@example.com'.
        """
        if not sender:
            return "Customer"

        # Remove quotes if present
        sender = sender.replace('"', '').replace("'", "")

        # If format is Name <email>
        if "<" in sender:
            name_part = sender.split("<")[0].strip()
            if name_part:
                return name_part

        # If it's just an email, try to start local part logic but default to Customer if unclear
        if "@" in sender:
            # Fallback: extract local part but verify it looks like a name
            # This is risky, prompt instruction handles it better usually.
            # But let's return "Customer" to be safe as per previous logic if no clear name.
            return "Customer"

        return sender.strip()


    def _construct_prompt(self, body: str, sender_name: str, context: str) -> str:
        """Construct prompt with strict catalog rules."""

        excel_block = (
            "Additional company data from Excel (use when relevant, prefer over defaults):\n"
            f"{self.company_data_text}\n"
            if self.company_data_text
            else ""
        )
        
        product_catalog_str = self._format_product_catalog()

        # Build the structured system prompt
        sections = [
            "You are the AI Customer Support Agent for ZERAH, a premium furniture company.",
            "Your goal is to provide helpful, accurate, and professional email replies.",
            "",
            "--------------------------------------------------",
            "COMPANY PROFILE",
            "--------------------------------------------------",
            "Name: ZERAH",
            "Address: 321, Baker Street, Bangalore-74",
            "Mission: Providing high-quality furniture with excellent service.",
            "",
            "--------------------------------------------------",
            "PRODUCT CATALOG (SOURCE OF TRUTH)",
            "--------------------------------------------------",
            "Use the information below to answer user queries.", 
            "Do not invent products outside this list.",
            "",
            product_catalog_str,
            "",
            excel_block,
            "",
            "--------------------------------------------------",
            "INCOMING EMAIL CONTEXT",
            "--------------------------------------------------",
            f"Sender Name: {sender_name}",
            "Previous Thread:",
            context,
            "",
            "New Message:",
            body,
            "",
            "--------------------------------------------------",
            "INSTRUCTIONS",
            "--------------------------------------------------",
            "1. **Identify User Intent**:",
            "   - Product Inquiry? (Check catalog)",
            "   - Order Status/Complaint? (Ask for details politely)",
            "   - General Question? (Company info)",
            "   - Unrelated/Spam? (Polite decline)",
            "",
            "2. **Product Responses**:",
            "   - If the user asks about a category we sell (Chairs, Tables, Beds, Couches, Wardrobes), PROVIDE DETAILS.",
            "   - List the specific models (ID, Name, Price, Features).",
            "   - Do NOT say 'we don't sell this' if it is in the catalog above.",
            "   - If the user asks for something NOT in the catalog (e.g., TV Stand, Lamp), apologize and state we do not carry it.",
            "",
            "3. **Tone & Style**:",
            "   - Professional, warm, and concise.",
            "   - Use clear paragraphs.",
            "   - NO markdown formatting (no bold/italics in final plain text email).",
            "   - NO placeholders like [Your Name].",
            "",
            "4. **Response Structure**:",
            f"   - Salutation: Dear {sender_name},",
            "   - Body: Answer the query directly using catalog data.",
            "   - Closing: 'Sincerely,\nZERAH Support Team'", 
            "     (Or simply stop after the message body. Do not add personal names.)",
            "",
            "--------------------------------------------------",
            "STRICT RESTRICTIONS",
            "--------------------------------------------------",
            "Never invent products.",
            "Never contradict the catalog.",
            "Never hallucinate features.",
            "Only use catalog information."
        ]
        
        return "\n".join(sections)


    def _call_openrouter(self, prompt: str, model_override: str = None, system_message: str = None) -> str:
        model = model_override or self.model
        system_content = system_message or "You are ZERAH's official email assistant. Follow the catalog rules strictly."

        headers = {
            "Authorization": f"Bearer {self.openrouter_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/copilot", # Required by OpenRouter for free tier!
            "X-Title": "Copilot Email Agent"
        }

        data = {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": system_content
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "temperature": 0.2
        }

        try:
            response = requests.post(self.openrouter_url, headers=headers, json=data, timeout=30)
            response.raise_for_status()

            result = response.json()

            if "choices" in result and len(result["choices"]) > 0:
                answer = result["choices"][0]["message"]["content"].strip()
                if answer:
                     return answer
        
        except Exception as e:
            # Let caller handle retry
            logger.warning(f"OpenRouter call to {model} failed: {e}")
            raise e

        return None


    def _call_pollinations(self, prompt: str) -> str:
        """
        Fallback to Pollinations.ai using POST
        """
        try:
            response = requests.post(
                "https://text.pollinations.ai/",
                data=prompt.encode("utf-8"),
                headers={"Content-Type": "text/plain"},
                timeout=30
            )

            if response.status_code == 200:
                return response.text.strip()

            else:
                logger.warning(f"Pollinations returned status {response.status_code}")

        except Exception as e:
            logger.error(f"Pollinations POST failed: {e}")

        return None
