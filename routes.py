from flask import Flask, request, jsonify
import os
import logging
import json
from datetime import datetime
from typing import Dict, Any, Optional
from redis import Redis
from rq import Queue

from models import PaymentRequest, VerifyPaymentRequest
from utils import (
    get_user_country, get_default_currency, convert_currency,
    verify_paystack_signature, db
)
from workers import process_scraping_job

# Initialize logger
logger = logging.getLogger(__name__)

# Initialize Redis for RQ
redis_url: str = os.environ['REDIS_URL']
r: Redis = Redis.from_url(redis_url)
# Initialize RQ queue
q: Queue = Queue(connection=r)

# Initialize Paystack
import paystack
paystack.api_key = os.environ['PAYSTACK_SECRET_KEY']


def register_routes(app: Flask) -> None:
    """
    Register all API routes with the Flask app
    
    Args:
        app: Flask application instance
    """
    @app.route('/')
    def home() -> Any:
        """Home endpoint for health check"""
        return jsonify({'status': 'success', 'message': 'Real Estate Scraper API is running'})

    @app.route('/get-default-currency', methods=['GET'])
    def get_default_currency_endpoint() -> Any:
        """Get default currency based on user IP"""
        # Get user IP address
        user_ip: str = request.remote_addr
        
        # Get user country from IP
        country: str = get_user_country(user_ip)
        
        # Get default currency
        default_currency: str = get_default_currency(country)
        
        return jsonify({
            'status': 'success',
            'country': country,
            'default_currency': default_currency
        })

    @app.route('/convert-currency', methods=['POST'])
    def convert_currency_endpoint() -> Any:
        """Convert currency"""
        try:
            data: Optional[Dict[str, Any]] = request.get_json()
            if not data:
                return jsonify({'status': 'error', 'message': 'Missing JSON data'}), 400
                
            amount: Optional[float] = data.get('amount')
            from_currency: Optional[str] = data.get('from_currency')
            to_currency: Optional[str] = data.get('to_currency')
            
            if not all([amount, from_currency, to_currency]):
                return jsonify({'status': 'error', 'message': 'Missing required fields'}), 400
            
            converted_amount: float = convert_currency(float(amount), from_currency, to_currency)
            
            return jsonify({
                'status': 'success',
                'amount': amount,
                'from_currency': from_currency,
                'to_currency': to_currency,
                'converted_amount': round(converted_amount, 2)
            })
        except Exception as e:
            logger.error(f"Error converting currency: {e}")
            return jsonify({'status': 'error', 'message': 'An error occurred'}), 500

    @app.route('/initialize_payment', methods=['POST'])
    def initialize_payment() -> Any:
        """Initialize payment with Paystack"""
        try:
            # Validate input with Pydantic
            data: Optional[Dict[str, Any]] = request.get_json()
            if not data:
                return jsonify({'status': 'error', 'message': 'Missing JSON data'}), 400
                
            payment_request: PaymentRequest = PaymentRequest(**data)
            
            # Get user IP address
            user_ip: str = request.remote_addr
            
            # Get user country and default currency
            user_country: str = data.get('country') or get_user_country(user_ip)
            currency: str = payment_request.currency or get_default_currency(user_country)
            
            # Calculate amount in selected currency
            if currency == 'USD':
                amount: int = int(15 * 100)  # Convert to cents/kobo
            else:
                # Convert base price to target currency
                converted_price: float = convert_currency(15, 'USD', currency)
                amount: int = int(converted_price * 100)  # Convert to smallest unit
            
            # Initialize payment with Paystack
            payment: Dict[str, Any] = paystack.Transaction.initialize({
                'amount': amount,
                'email': payment_request.user_email,
                'currency': currency,
                'callback_url': os.getenv('PAYMENT_CALLBACK_URL', 'http://localhost:5000/verify_payment'),
                'metadata': {
                    'scrape_url': str(payment_request.scrape_url),
                    'city_filter': payment_request.city_filter,
                    'user_country': user_country
                },
                # Enable all payment channels
                'channels': ['card', 'bank', 'ussd', 'mobile_money', 'bank_transfer']
            })
            
            if payment['status']:
                # Create or update user in Firestore
                user_ref = db.collection('users').document(payment_request.user_email)
                user_data: Dict[str, Any] = user_ref.get().to_dict() or {}
                user_ref.set({
                    'email': payment_request.user_email,
                    'country': user_country,
                    'preferred_currency': currency,
                    'created_at': db.SERVER_TIMESTAMP,
                    **user_data  # Preserve existing data
                })
                
                # Store payment intent in Firestore
                payment_ref = db.collection('payments').document()
                payment_ref.set({
                    'user_email': payment_request.user_email,
                    'amount': amount,
                    'currency': currency,
                    'reference': payment['data']['reference'],
                    'scrape_url': str(payment_request.scrape_url),
                    'city_filter': payment_request.city_filter,
                    'status': 'initialized',
                    'created_at': db.SERVER_TIMESTAMP
                })
                
                return jsonify({
                    "status": "success",
                    "authorization_url": payment['data']['authorization_url'],
                    "reference": payment['data']['reference'],
                    "amount": amount,
                    "currency": currency
                }), 200
            else:
                return jsonify({"status": "error", "message": "Failed to initialize payment"}), 500
        except Exception as e:
            logger.error(f"Error initializing payment: {e}")
            return jsonify({"status": "error", "message": "An error occurred"}), 500

    @app.route('/verify_payment', methods=['GET'])
    def verify_payment_endpoint() -> Any:
        """Verify payment with Paystack"""
        try:
            # Get reference from query parameters
            reference: Optional[str] = request.args.get('reference')
            
            if not reference:
                return jsonify({"status": "error", "message": "Missing payment reference"}), 400
            
            # Verify payment with Paystack
            payment: Dict[str, Any] = paystack.Transaction.verify(reference)
            
            if payment['status'] and payment['data']['status'] == 'success':
                # Get payment details from Firestore
                payment_refs = db.collection('payments').where('reference', '==', reference).limit(1).get()
                
                if payment_refs:
                    for payment_doc in payment_refs:
                        payment_data: Dict[str, Any] = payment_doc.to_dict()
                        
                        # Update payment status to 'paid'
                        payment_doc.reference.update({
                            'status': 'paid',
                            'verified_at': db.SERVER_TIMESTAMP,
                            'paystack_data': payment['data']
                        })
                        
                        # Create a new job in Firestore
                        job_data: Dict[str, Any] = {
                            'user_email': payment_data['user_email'],
                            'type': 'scraping',
                            'status': 'queued',
                            'data': {
                                'scrape_url': payment_data['scrape_url'],
                                'city_filter': payment_data['city_filter']
                            },
                            'created_at': db.SERVER_TIMESTAMP
                        }
                        job_ref = db.collection('jobs').document()
                        job_ref.set(job_data)
                        
                        # Queue the background job
                        q.enqueue(process_scraping_job, job_ref.id, payment_data)
                        
                        return jsonify({
                            "status": "success",
                            "message": "Payment verified successfully",
                            "job_id": job_ref.id
                        }), 200
                else:
                    return jsonify({"status": "error", "message": "Payment not found"}), 404
            else:
                return jsonify({"status": "error", "message": "Payment verification failed"}), 400
        except Exception as e:
            logger.error(f"Error verifying payment: {e}")
            return jsonify({"status": "error", "message": "An error occurred"}), 500

    @app.route('/webhook/paystack', methods=['POST'])
    def paystack_webhook() -> Any:
        """Handle Paystack webhook events"""
        try:
            # Verify Paystack signature
            if not verify_paystack_signature(request):
                return jsonify({"status": "error", "message": "Invalid signature"}), 401
            
            # Get webhook data
            data: Optional[Dict[str, Any]] = request.get_json()
            if not data:
                return jsonify({"status": "error", "message": "Missing JSON data"}), 400
                
            event: Optional[str] = data.get('event')
            
            if event == 'charge.success':
                # Get payment reference
                reference: str = data['data']['reference']
                
                # Get payment details from Firestore
                payment_refs = db.collection('payments').where('reference', '==', reference).limit(1).get()
                
                if payment_refs:
                    for payment_doc in payment_refs:
                        payment_data: Dict[str, Any] = payment_doc.to_dict()
                        
                        # Update payment status to 'paid'
                        payment_doc.reference.update({
                            'status': 'paid',
                            'verified_at': db.SERVER_TIMESTAMP,
                            'paystack_data': data['data']
                        })
                        
                        # Create a new job in Firestore
                        job_data: Dict[str, Any] = {
                            'user_email': payment_data['user_email'],
                            'type': 'scraping',
                            'status': 'queued',
                            'data': {
                                'scrape_url': payment_data['scrape_url'],
                                'city_filter': payment_data['city_filter']
                            },
                            'created_at': db.SERVER_TIMESTAMP
                        }
                        job_ref = db.collection('jobs').document()
                        job_ref.set(job_data)
                        
                        # Queue the background job
                        q.enqueue(process_scraping_job, job_ref.id, payment_data)
            
            return jsonify({"status": "success", "message": "Webhook processed"}), 200
        except Exception as e:
            logger.error(f"Error processing webhook: {e}")
            return jsonify({"status": "error", "message": "An error occurred"}), 500

    @app.route('/job-status/<job_id>', methods=['GET'])
    def get_job_status(job_id: str) -> Any:
        """Get status of a background job"""
        try:
            # Get job from Firestore
            job_ref = db.collection('jobs').document(job_id)
            job_doc = job_ref.get()
            
            if not job_doc.exists:
                return jsonify({"status": "error", "message": "Job not found"}), 404
            
            job_data: Dict[str, Any] = job_doc.to_dict()
            
            return jsonify({
                "status": "success",
                "job_id": job_id,
                "job_data": job_data
            }), 200
        except Exception as e:
            logger.error(f"Error getting job status: {e}")
            return jsonify({"status": "error", "message": "An error occurred"}), 500

    @app.route('/health', methods=['GET'])
    def health_check() -> Any:
        """Health check endpoint for monitoring"""
        return jsonify({"status": "healthy", "timestamp": datetime.utcnow().isoformat()}), 200

    @app.route('/csp-report', methods=['POST'])
    def csp_report() -> Any:
        """Content Security Policy violation report endpoint"""
        try:
            report: Optional[Dict[str, Any]] = request.get_json()
            if report:
                logger.warning(f"CSP Violation: {json.dumps(report)}")
            return jsonify({"status": "success"}), 204
        except Exception as e:
            logger.error(f"Error processing CSP report: {e}")
            return jsonify({"status": "error"}), 500
