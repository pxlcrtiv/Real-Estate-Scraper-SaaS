# Real Estate Scraper SaaS

A complete production-ready Real Estate Scraper SaaS built with Flask, Paystack, BeautifulSoup, and Firebase. Scrape property listings from real estate websites, generate comprehensive market reports, and deliver them to users via email.

## Features

- **Global Payments**: Accept payments in USD, NGN, EUR, GBP, and more with Paystack
- **Web Scraping**: Scrape property listings from websites like Zillow with rotating User-Agents and retries
- **Market Reports**: Generate CSV and PDF reports with pandas and ReportLab
- **Email Delivery**: Reports delivered directly to user's email inbox
- **Firebase Integration**: Firestore for data storage and Firebase Storage for reports
- **Background Processing**: Python-only background jobs using Redis Queue (RQ)
- **Responsive Design**: Mobile-first Bootstrap frontend
- **Analytics**: GA4 integration for tracking user behavior

## Tech Stack

- **Frontend**: HTML, CSS (Bootstrap), JavaScript
- **Backend**: Flask (Python)
- **Payment Gateway**: Paystack Python SDK
- **Web Scraping**: BeautifulSoup4, Requests
- **Report Generation**: Pandas (CSV), ReportLab (PDF)
- **Database**: Firebase Firestore
- **Storage**: Firebase Storage
- **Background Jobs**: Redis Queue (RQ)
- **Email**: SMTP (Gmail)
- **Security**: Flask-Limiter, CORS, Pydantic validation

## Deployment

### Frontend (Netlify)
1. Push the repository to GitHub
2. Connect your GitHub repository to Netlify
3. Set build command: `echo "Build complete"`
4. Set publish directory: `.`
5. Deploy

### Backend (Docker/Render/Oracle)

#### Option 1: Docker Compose (Local/Production)

```bash
docker-compose up -d
```

#### Option 2: Render.com
1. Push the repository to GitHub
2. Create a new Web Service on Render
3. Set build command: `pip install -r requirements.txt`
4. Set start command: `gunicorn app:app`
5. Add all required environment variables
6. Deploy
7. Create a Background Worker service:
   - Set build command: `pip install -r requirements.txt`
   - Set start command: `rq worker --url redis://your-redis-url/0`

#### Option 3: Oracle Cloud
1. Set up Oracle Cloud instance
2. Install Docker and Docker Compose
3. Follow Docker Compose deployment steps

## Setup Instructions

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd real-estate-scraper-saas
   ```

2. **Set up environment variables**
   Create a `.env` file with the following variables:
   ```env
   # Paystack Configuration
   PAYSTACK_SECRET_KEY=your_paystack_secret_key
   PAYSTACK_PUBLIC_KEY=your_paystack_public_key
   PAYMENT_CALLBACK_URL=https://your-backend-url.com/verify_payment
   
   # Firebase Configuration
   FIREBASE_SERVICE_ACCOUNT_JSON={"type":"service_account",...}
   FIREBASE_STORAGE_BUCKET=your_firebase_storage_bucket.appspot.com
   
   # Email Configuration (Gmail)
   SMTP_EMAIL=your_gmail_email
   SMTP_PASSWORD=your_gmail_app_password
   
   # Redis Configuration
   REDIS_URL=redis://localhost:6379/0
   
   # Flask Configuration
   SECRET_KEY=your_flask_secret_key
   DEBUG=False
   ALLOWED_ORIGINS=https://your-netlify-frontend-url.com
   
   # GeoIP Database (optional)
   GEOIP_DB_PATH=/usr/share/GeoIP/GeoLite2-Country.mmdb
   ```

3. **Install dependencies**
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

4. **Run Redis Server**
   ```bash
   # Install Redis if not already installed
   brew install redis
   # Start Redis
   redis-server
   ```

5. **Run the application**
   ```bash
   # Start Flask app
   flask run
   
   # Start RQ worker in a separate terminal
   rq worker --url redis://localhost:6379/0
   ```

## Pricing

| Region | Currency | Price |
|--------|----------|-------|
| United States | USD | $15 |
| Europe | EUR | €14 |
| United Kingdom | GBP | £12 |
| Nigeria | NGN | ₦25,000 |
| Australia | AUD | A$22 |

## API Endpoints

### POST /initialize_payment
Initialize a new payment session with Paystack.

**Request Body**:
```json
{
  "scrape_url": "https://www.zillow.com/homes/...",
  "city_filter": "New York",
  "user_email": "user@example.com",
  "currency": "USD"
}
```

**Response**:
```json
{
  "status": "success",
  "authorization_url": "https://paystack.com/pay/test",
  "reference": "test_reference_123"
}
```

### GET /verify_payment
Verify a payment using Paystack reference.

**Query Parameters**:
- `reference`: Payment reference from Paystack

**Response**:
```json
{
  "status": "success",
  "message": "Payment verified successfully"
}
```

### POST /webhook/paystack
Handle Paystack webhook events (used by Paystack to notify of payment events).

### GET /job-status/<job_id>
Check the status of a background job.

**Response**:
```json
{
  "status": "success",
  "job_id": "job_123",
  "job_data": {
    "status": "completed",
    "user_email": "user@example.com",
    "created_at": "2025-12-23T12:00:00Z",
    "completed_at": "2025-12-23T12:01:30Z"
  }
}
```

### GET /get-default-currency
Get default currency based on user IP address.

**Response**:
```json
{
  "status": "success",
  "country": "US",
  "default_currency": "USD"
}
```

### POST /convert-currency
Convert currency amounts.

**Request Body**:
```json
{
  "amount": 15,
  "from_currency": "USD",
  "to_currency": "NGN"
}
```

**Response**:
```json
{
  "status": "success",
  "amount": 15,
  "from_currency": "USD",
  "to_currency": "NGN",
  "converted_amount": 12750.0
}
```

## Firebase Configuration

### Firestore Collections

#### users
```
{
  "email": "user@example.com",
  "country": "US",
  "preferred_currency": "USD",
  "created_at": "2025-12-23T12:00:00Z"
}
```

#### payments
```
{
  "user_email": "user@example.com",
  "amount": 1500,  # In smallest unit (kobo for NGN, cents for USD, etc.)
  "currency": "USD",
  "reference": "paystack_reference_123",
  "scrape_url": "https://www.zillow.com/homes/...",
  "city_filter": "New York",
  "status": "paid",
  "created_at": "2025-12-23T12:00:00Z",
  "verified_at": "2025-12-23T12:01:00Z"
}
```

#### jobs
```
{
  "user_email": "user@example.com",
  "type": "scraping",
  "status": "completed",
  "data": {
    "scrape_url": "https://www.zillow.com/homes/...",
    "city_filter": "New York"
  },
  "created_at": "2025-12-23T12:00:00Z",
  "completed_at": "2025-12-23T12:01:30Z",
  "properties_found": 25
}
```

#### reports
```
{
  "job_id": "job_123",
  "user_email": "user@example.com",
  "city_filter": "New York",
  "csv_url": "https://storage.googleapis.com/...",
  "pdf_url": "https://storage.googleapis.com/...",
  "created_at": "2025-12-23T12:01:30Z"
}
```

### Example Firestore Security Rules

```rules
rules_version = '2';

service cloud.firestore {
  match /databases/{database}/documents {
    // Default rules: deny all
    match /{document=**} {
      allow read, write: if false;
    }
    
    // Users collection rules
    match /users/{userId} {
      allow read: if request.auth != null && request.auth.email == userId;
      allow write: if request.auth != null && request.auth.email == userId;
    }
    
    // Payments collection rules
    match /payments/{paymentId} {
      allow read: if request.auth != null && exists(/databases/$(database)/documents/users/$(request.auth.email));
      allow write: if request.auth != null && request.auth.email == resource.data.user_email;
    }
    
    // Jobs collection rules
    match /jobs/{jobId} {
      allow read: if request.auth != null && exists(/databases/$(database)/documents/users/$(request.auth.email));
      allow write: if request.auth != null && request.auth.email == resource.data.user_email;
    }
    
    // Reports collection rules
    match /reports/{reportId} {
      allow read: if request.auth != null && exists(/databases/$(database)/documents/users/$(request.auth.email));
    }
  }
}
```

## Security

- **Rate Limiting**: Flask-Limiter with 10 requests/minute per IP
- **CORS**: Configured to allow specific origins
- **Input Validation**: Pydantic models for all API inputs
- **HTTPS**: Enforced via redirects in production
- **Payment Security**: Paystack handles all payment processing - no card data stored on our servers
- **Firebase Security**: Rules enforce user access control

## Error Handling

- Failed payments automatically send notifications
- Scraping failures trigger retries with exponential backoff
- Background jobs handle failures gracefully
- Users receive email notifications for failed reports

## Testing

Run the test suite using pytest:
```bash
pytest tests.py -v
```

## Background Jobs

The application uses Redis Queue (RQ) for background processing. To start a worker:

```bash
rq worker --url redis://localhost:6379/0
```

## Environment Variables

See `.env.example` for a complete list of required environment variables.

## Global Features

### Multi-Currency Support
- Automatically detects user country from IP for default currency
- Allows manual currency selection (USD, NGN, EUR, GBP)
- Real-time currency conversion

### International Payment Methods
- Credit/Debit Cards
- Bank Transfers
- USSD (in supported countries)
- Mobile Money (in supported countries)

### SEO & Analytics
- GA4 integration for event tracking
- Schema.org structured data
- hreflang tags for global SEO
- Responsive design for mobile-first experience

## License

MIT
