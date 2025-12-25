import os
import json
import smtplib
import tempfile
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Optional, Any
import requests
import firebase_admin
from firebase_admin import credentials, firestore, storage
from flask import Request
import geoip2.database
from geoip2.errors import AddressNotFoundError

# Initialize logger
logger = logging.getLogger(__name__)

# Base price in USD
BASE_PRICE_USD: float = 15

# Currency conversion rates (mock data - replace with actual API call in production)
CURRENCY_RATES: Dict[str, float] = {
    'USD': 1.0,
    'NGN': 850.0,  # Nigerian Naira
    'EUR': 0.92,    # Euro
    'GBP': 0.79,    # British Pound
    'AUD': 1.52     # Australian Dollar
}

# Pricing mapping by region
REGION_PRICING: Dict[str, Dict[str, Any]] = {
    'Africa': {'currency': 'NGN', 'amount': 25000},  # ~$30 USD
    'US': {'currency': 'USD', 'amount': 15},         # $15 USD
    'EU': {'currency': 'EUR', 'amount': 14},         # ~$15 USD
    'UK': {'currency': 'GBP', 'amount': 12},         # ~$15 USD
    'AU': {'currency': 'AUD', 'amount': 22}          # ~$15 USD
}


# Initialize Firebase
firebase_service_account = os.environ['FIREBASE_SERVICE_ACCOUNT_JSON']
cred = credentials.Certificate(json.loads(firebase_service_account))
firebase_admin.initialize_app(cred, {
    'storageBucket': os.environ['FIREBASE_STORAGE_BUCKET']
})

# Get Firestore and Storage references
db = firestore.client()
bucket = storage.bucket()

# Email configuration
SMTP_EMAIL = os.environ['SMTP_EMAIL']
SMTP_PASSWORD = os.environ['SMTP_PASSWORD']
SMTP_SERVER = 'smtp.gmail.com'
SMTP_PORT = 587

# Initialize GeoIP database
geoip_db_path: str = os.getenv('GEOIP_DB_PATH', '/usr/share/GeoIP/GeoLite2-Country.mmdb')
geoip_reader: Optional[geoip2.database.Reader] = None
if os.path.exists(geoip_db_path):
    geoip_reader = geoip2.database.Reader(geoip_db_path)


def get_user_country(ip_address: str) -> str:
    """
    Get user country from IP address
    
    Args:
        ip_address: User's IP address
    
    Returns:
        Country ISO code (e.g., 'US')
    """
    if not geoip_reader:
        return 'US'  # Default to US if GeoIP is not available
    
    try:
        response = geoip_reader.country(ip_address)
        return response.country.iso_code
    except AddressNotFoundError:
        return 'US'  # Default to US if IP not found
    except Exception as e:
        logger.error(f"Error getting country from IP: {e}")
        return 'US'


def get_default_currency(country: str) -> str:
    """
    Get default currency based on country
    
    Args:
        country: Country ISO code
    
    Returns:
        Currency code (e.g., 'USD')
    """
    currency_map = {
        'NG': 'NGN',  # Nigeria
        'US': 'USD',  # United States
        'GB': 'GBP',  # United Kingdom
        'FR': 'EUR',  # France
        'DE': 'EUR',  # Germany
        'AU': 'AUD',  # Australia
        # Add more countries as needed
    }
    return currency_map.get(country, 'USD')


def convert_currency(amount: float, from_currency: str, to_currency: str) -> float:
    """
    Convert amount from one currency to another
    
    Args:
        amount: Amount to convert
        from_currency: Source currency code
        to_currency: Target currency code
    
    Returns:
        Converted amount
    """
    if from_currency == to_currency:
        return amount
    
    # Convert to USD first
    usd_amount = amount / CURRENCY_RATES[from_currency]
    # Then convert to target currency
    return usd_amount * CURRENCY_RATES[to_currency]


def get_price_for_region(region: str) -> Dict[str, Any]:
    """
    Get price based on region
    
    Args:
        region: Region name
    
    Returns:
        Dict with currency and amount
    """
    return REGION_PRICING.get(region, REGION_PRICING['US'])


def verify_paystack_signature(request: Request) -> bool:
    """
    Verify Paystack webhook signature
    
    Args:
        request: Flask request object
    
    Returns:
        True if signature is valid, False otherwise
    """
    import hmac
    import hashlib
    
    signature = request.headers.get('X-Paystack-Signature')
    if not signature:
        return False
    
    # Get raw body
    raw_body = request.get_data(as_text=True)
    secret_key = os.environ['PAYSTACK_SECRET_KEY']
    
    # Calculate signature using HMAC-SHA512
    computed_signature = hmac.new(
        secret_key.encode('utf-8'),
        raw_body.encode('utf-8'),
        hashlib.sha512
    ).hexdigest()
    
    return hmac.compare_digest(computed_signature, signature)


def upload_to_firebase(local_path: str, filename: str) -> Optional[str]:
    """
    Upload file to Firebase Storage and return signed URL
    
    Args:
        local_path: Local file path
        filename: Filename for storage
    
    Returns:
        Signed URL for the uploaded file, or None if upload failed
    """
    try:
        # Create blob in bucket
        blob = bucket.blob(f"reports/{filename}")
        
        # Upload file
        blob.upload_from_filename(local_path)
        
        # Make file public with 24-hour expiration
        expires = datetime.now() + timedelta(days=1)
        signed_url = blob.generate_signed_url(expires=expires)
        
        return signed_url
    except Exception as e:
        logger.error(f"Error uploading file to Firebase: {e}")
        return None


def send_email(to_email: str, subject: str, body: str, attachments: Optional[List[Tuple[str, str]]] = None) -> bool:
    """
    Send email with optional attachments
    
    Args:
        to_email: Recipient email address
        subject: Email subject
        body: Email body (HTML)
        attachments: List of tuples (file_path, filename)
    
    Returns:
        True if email sent successfully, False otherwise
    """
    try:
        from email.mime.multipart import MIMEMultipart
        from email.mime.text import MIMEText
        from email.mime.application import MIMEApplication
        
        msg = MIMEMultipart()
        msg['From'] = SMTP_EMAIL
        msg['To'] = to_email
        msg['Subject'] = subject
        
        # Add body text
        msg.attach(MIMEText(body, 'html'))
        
        # Add attachments if any
        if attachments:
            for attachment_path, attachment_name in attachments:
                with open(attachment_path, 'rb') as f:
                    part = MIMEApplication(f.read(), Name=attachment_name)
                    part['Content-Disposition'] = f'attachment; filename="{attachment_name}"'
                    msg.attach(part)
        
        # Send email
        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            server.starttls()
            server.login(SMTP_EMAIL, SMTP_PASSWORD)
            text = msg.as_string()
            server.sendmail(SMTP_EMAIL, to_email, text)
        
        return True
    except Exception as e:
        logger.error(f"Error sending email: {e}")
        return False
