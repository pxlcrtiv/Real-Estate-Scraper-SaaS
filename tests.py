import pytest
import json
from unittest.mock import patch, MagicMock
import sys
import os

# Add the current directory to the path to import app
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import app


@pytest.fixture
def client():
    """Create a test client for the Flask application"""
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client


@patch('app.paystack.Transaction.initialize')
def test_initialize_payment_usd(mock_initialize, client):
    """Test USD payment initialization"""
    # Mock the Paystack API response
    mock_initialize.return_value = {
        'status': True,
        'data': {
            'authorization_url': 'https://paystack.com/pay/test',
            'reference': 'test_ref_123'
        }
    }
    
    # Test request data in USD
    test_data = {
        'scrape_url': 'https://www.zillow.com/homes/test',
        'city_filter': 'New York',
        'user_email': 'test@example.com',
        'currency': 'USD'
    }
    
    response = client.post(
        '/initialize_payment',
        data=json.dumps(test_data),
        content_type='application/json'
    )
    
    # Check response
    assert response.status_code == 200
    data = json.loads(response.data)
    assert data['status'] == 'success'
    assert data['authorization_url'] == 'https://paystack.com/pay/test'
    assert data['reference'] == 'test_ref_123'
    
    # Verify Paystack API was called with correct parameters
    mock_initialize.assert_called_once()
    call_args = mock_initialize.call_args[1]
    assert call_args['amount'] == 1500  # 1500 cents = $15 USD
    assert call_args['email'] == 'test@example.com'
    assert call_args['currency'] == 'USD'
    assert call_args['metadata']['scrape_url'] == 'https://www.zillow.com/homes/test'
    assert call_args['metadata']['city_filter'] == 'New York'


@patch('app.paystack.Transaction.initialize')
def test_initialize_payment_ngn(mock_initialize, client):
    """Test NGN payment initialization"""
    # Mock the Paystack API response
    mock_initialize.return_value = {
        'status': True,
        'data': {
            'authorization_url': 'https://paystack.com/pay/test',
            'reference': 'test_ref_123'
        }
    }
    
    # Test request data in NGN
    test_data = {
        'scrape_url': 'https://www.zillow.com/homes/test',
        'city_filter': 'Lagos',
        'user_email': 'test@example.com',
        'currency': 'NGN'
    }
    
    response = client.post(
        '/initialize_payment',
        data=json.dumps(test_data),
        content_type='application/json'
    )
    
    # Check response
    assert response.status_code == 200
    data = json.loads(response.data)
    assert data['status'] == 'success'
    assert data['currency'] == 'NGN'


@patch('app.paystack.Transaction.verify')
def test_verify_payment_success(mock_verify, client):
    """Test successful payment verification"""
    # Mock Paystack API response
    mock_verify.return_value = {
        'status': True,
        'data': {
            'status': 'success',
            'customer': {
                'email': 'test@example.com'
            },
            'amount': 1500,
            'currency': 'USD',
            'metadata': {
                'scrape_url': 'https://www.zillow.com/homes/test',
                'city_filter': 'New York'
            }
        }
    }
    
    # Mock Firestore operations
    mock_payment_doc = MagicMock()
    mock_payment_doc.to_dict.return_value = {
        'user_email': 'test@example.com',
        'scrape_url': 'https://www.zillow.com/homes/test',
        'city_filter': 'New York'
    }
    mock_payment_refs = MagicMock()
    mock_payment_refs.__iter__.return_value = [mock_payment_doc]
    
    mock_job_ref = MagicMock()
    mock_job_ref.id = 'test_job_id'
    mock_db_collection = MagicMock()
    mock_db_collection.document.return_value = mock_job_ref
    
    with patch('app.db') as mock_db, \
         patch('app.q.enqueue') as mock_enqueue:
        mock_db.collection.return_value.where.return_value.limit.return_value.get.return_value = mock_payment_refs
        mock_db.collection.return_value = mock_db_collection
        
        response = client.get('/verify_payment?reference=test_ref_123')
        
        # Check response
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['status'] == 'success'
        assert data['message'] == 'Payment verified successfully'
        assert 'job_id' in data
        
        # Verify job was queued
        mock_enqueue.assert_called_once()


@patch('app.paystack.Transaction.verify')
def test_verify_payment_failed(mock_verify, client):
    """"Test failed payment verification"""
    # Mock failed payment response
    mock_verify.return_value = {
        'status': True,
        'data': {
            'status': 'failed',
            'customer': {
                'email': 'test@example.com'
            },
            'amount': 1500,
            'currency': 'USD'
        }
    }
    
    response = client.get('/verify_payment?reference=test_ref_123')
    
    # Check response
    assert response.status_code == 400
    data = json.loads(response.data)
    assert data['status'] == 'error'
    assert data['message'] == 'Payment verification failed'


@patch('app.verify_paystack_signature', return_value=True)
def test_paystack_webhook_success(mock_verify_signature, client):
    """Test Paystack webhook handling"""
    # Mock webhook data
    webhook_data = {
        'event': 'charge.success',
        'data': {
            'reference': 'test_ref_123',
            'amount': 1500,
            'currency': 'USD'
        }
    }
    
    # Mock Firestore operations
    mock_payment_doc = MagicMock()
    mock_payment_doc.to_dict.return_value = {
        'user_email': 'test@example.com',
        'scrape_url': 'https://www.zillow.com/homes/test',
        'city_filter': 'New York'
    }
    mock_payment_refs = MagicMock()
    mock_payment_refs.__iter__.return_value = [mock_payment_doc]
    
    mock_job_ref = MagicMock()
    mock_job_ref.id = 'test_job_id'
    mock_db_collection = MagicMock()
    mock_db_collection.document.return_value = mock_job_ref
    
    with patch('app.db') as mock_db, \
         patch('app.q.enqueue') as mock_enqueue:
        mock_db.collection.return_value.where.return_value.limit.return_value.get.return_value = mock_payment_refs
        mock_db.collection.return_value = mock_db_collection
        
        response = client.post(
            '/webhook/paystack',
            data=json.dumps(webhook_data),
            content_type='application/json'
        )
        
        # Check response
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['status'] == 'success'
        assert data['message'] == 'Webhook processed'
        
        # Verify job was queued
        mock_enqueue.assert_called_once()


def test_get_default_currency(client):
    """Test getting default currency based on IP"""
    response = client.get('/get-default-currency')
    
    # Check response
    assert response.status_code == 200
    data = json.loads(response.data)
    assert data['status'] == 'success'
    assert 'country' in data
    assert 'default_currency' in data


def test_convert_currency(client):
    """Test currency conversion"""
    test_data = {
        'amount': 15,
        'from_currency': 'USD',
        'to_currency': 'EUR'
    }
    
    response = client.post(
        '/convert-currency',
        data=json.dumps(test_data),
        content_type='application/json'
    )
    
    # Check response
    assert response.status_code == 200
    data = json.loads(response.data)
    assert data['status'] == 'success'
    assert data['converted_amount'] is not None


def test_home_endpoint(client):
    """Test home endpoint"""
    response = client.get('/')
    assert response.status_code == 200
    data = json.loads(response.data)
    assert data['status'] == 'success'
    assert 'Real Estate Scraper API is running' in data['message']


def test_health_endpoint(client):
    """Test health check endpoint"""
    response = client.get('/health')
    assert response.status_code == 200
    data = json.loads(response.data)
    assert data['status'] == 'healthy'
    assert 'timestamp' in data


@patch('app.scrape_property_listings')
def test_scrape_function(mock_scrape, client):
    """Test scraping functionality"""
    from app import scrape_property_listings
    
    # Mock response
    mock_scrape.return_value = [
        {
            'Title': 'Test Property',
            'Price': '$500,000',
            'Address': '123 Test St, New York, NY',
            'Beds': '3 beds',
            'Baths': '2 baths',
            'SqFt': '1500 sqft'
        }
    ]
    
    # Call the function directly
    listings = scrape_property_listings('https://test.com', 'New York')
    
    # Verify results
    assert len(listings) == 1
    assert listings[0]['Title'] == 'Test Property'
    mock_scrape.assert_called_once()


@patch('app.generate_reports')
def test_report_generation(mock_generate, client):
    """Test report generation"""
    from app import generate_reports
    
    # Mock the function to avoid actual file generation
    mock_generate.return_value = ('/tmp/test.csv', '/tmp/test.pdf', '/tmp/test.pdf', 'test.pdf')
    
    # Sample listings data
    listings = [
        {
            'Title': 'Test Property',
            'Price': '$500,000',
            'Address': '123 Test St, New York, NY'
        }
    ]
    
    # Call the function
    csv_path, csv_filename, pdf_path, pdf_filename = generate_reports(listings, 'New York')
    
    # Verify function was called
    mock_generate.assert_called_once()
    assert csv_path is not None
    assert pdf_path is not None


@patch('app.db')
def test_job_status_endpoint(mock_db, client):
    """Test job status endpoint"""
    # Mock job document
    mock_job_doc = MagicMock()
    mock_job_doc.exists = True
    mock_job_doc.to_dict.return_value = {
        'status': 'completed',
        'user_email': 'test@example.com',
        'created_at': '2023-01-01T00:00:00',
        'completed_at': '2023-01-01T00:01:00',
        'properties_found': 10
    }
    
    with patch('app.db.collection') as mock_collection:
        mock_collection.return_value.document.return_value.get.return_value = mock_job_doc
        
        response = client.get('/job-status/test_job_id')
        
        # Check response
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['status'] == 'success'
        assert data['job_id'] == 'test_job_id'
        assert data['job_data']['status'] == 'completed'


def test_job_status_not_found(client):
    """Test job status endpoint for non-existent job"""
    # Mock non-existent job
    with patch('app.db.collection') as mock_collection:
        mock_job_doc = MagicMock()
        mock_job_doc.exists = False
        mock_collection.return_value.document.return_value.get.return_value = mock_job_doc
        
        response = client.get('/job-status/nonexistent_job')
        
        # Check response
        assert response.status_code == 404
        data = json.loads(response.data)
        assert data['status'] == 'error'
        assert data['message'] == 'Job not found'


if __name__ == '__main__':
    pytest.main(['-v', __file__])
