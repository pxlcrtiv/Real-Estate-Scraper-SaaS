from pydantic import BaseModel, EmailStr, field_validator, HttpUrl
from typing import Optional


class PaymentRequest(BaseModel):
    """
    Model for payment initialization request
    
    Attributes:
        scrape_url: URL of the website to scrape
        city_filter: City name to filter properties by
        user_email: User's email address
        currency: Optional currency selection
        country: Optional country selection
    """
    scrape_url: HttpUrl
    city_filter: str
    user_email: EmailStr
    currency: Optional[str] = None
    country: Optional[str] = None
    
    @field_validator('city_filter')
    def validate_city_filter(cls, v):
        """Validate that city filter is at least 2 characters long"""
        if not v or len(v.strip()) < 2:
            raise ValueError('City filter must be at least 2 characters long')
        return v.strip()


class VerifyPaymentRequest(BaseModel):
    """
    Model for payment verification request
    
    Attributes:
        reference: Paystack payment reference
    """
    reference: str


class CurrencyConversionRequest(BaseModel):
    """
    Model for currency conversion request
    
    Attributes:
        amount: Amount to convert
        from_currency: Source currency code
        to_currency: Target currency code
    """
    amount: float
    from_currency: str
    to_currency: str
