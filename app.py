import os
import logging
import logging.config
from flask import Flask
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import CSRFProtect
from flask_talisman import Talisman
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging
logging.config.dictConfig({
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'json': {
            'format': '{%(asctime)s} %(levelname)s in %(module)s: %(message)s',
            'class': 'pythonjsonlogger.jsonlogger.JsonFormatter'
        },
        'simple': {
            'format': '%(levelname)s: %(message)s'
        }
    },
    'handlers': {
        'file': {
            'class': 'logging.handlers.RotatingFileHandler',
            'level': 'INFO',
            'formatter': 'json',
            'filename': 'app.log',
            'maxBytes': 10485760,  # 10MB
            'backupCount': 5
        },
        'console': {
            'class': 'logging.StreamHandler',
            'level': 'DEBUG',
            'formatter': 'simple',
            'stream': 'ext://sys.stdout'
        }
    },
    'loggers': {
        '': {
            'handlers': ['file', 'console'],
            'level': 'INFO',
            'propagate': True
        },
        'werkzeug': {
            'handlers': ['file', 'console'],
            'level': 'WARNING',
            'propagate': False
        }
    }
})

# Create logger instance
logger = logging.getLogger(__name__)

# Validate required environment variables
required_env_vars = [
    'SECRET_KEY',
    'ALLOWED_ORIGINS',
    'REDIS_URL',
    'PAYSTACK_SECRET_KEY',
    'FIREBASE_SERVICE_ACCOUNT_JSON',
    'FIREBASE_STORAGE_BUCKET',
    'SMTP_EMAIL',
    'SMTP_PASSWORD'
]

missing_vars = [var for var in required_env_vars if var not in os.environ]
if missing_vars:
    raise EnvironmentError(f"Missing required environment variables: {', '.join(missing_vars)}")

# Initialize Flask app
app = Flask(__name__)

# Set secret key - enforce via environment variable
app.secret_key = os.environ['SECRET_KEY']

# Initialize CSRF protection
csrf = CSRFProtect(app)

# Configure CORS - allow only the specified origins
ALLOWED_ORIGINS = os.environ['ALLOWED_ORIGINS'].split(',')
CORS(app, origins=ALLOWED_ORIGINS, supports_credentials=True)

# Configure Content Security Policy with Talisman
talisman = Talisman(app,
    content_security_policy={
        'default-src': ['\'self\''],
        'script-src': [
            '\'self\'',
            'https://js.paystack.co',
            'https://cdn.jsdelivr.net',
            'https://www.gstatic.com',
            'https://www.googletagmanager.com'
        ],
        'style-src': [
            '\'self\'',
            'https://cdn.jsdelivr.net',
            '\'unsafe-inline\''
        ],
        'img-src': ['\'self\'', 'data:'],
        'font-src': ['\'self\'', 'https://cdn.jsdelivr.net'],
        'frame-src': ['https://js.paystack.co'],
        'connect-src': ['\'self\'', os.environ['REDIS_URL'], os.environ.get('BACKEND_URL', '')]
    },
    content_security_policy_report_uri='/csp-report',
    strict_transport_security=True,
    session_cookie_secure=True,
    session_cookie_httpOnly=True,
    session_cookie_samesite='Lax')

# Configure rate limiting
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=["10 per minute", "200 per day"],
    storage_uri="memory://"
)

# Import and register routes from routes.py
from routes import register_routes
register_routes(app)

if __name__ == '__main__':
    app.run(
        host=os.getenv('HOST', '0.0.0.0'),
        port=int(os.getenv('PORT', 5000)),
        debug=os.getenv('DEBUG', 'False').lower() == 'true'
    )