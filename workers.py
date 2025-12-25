import logging
import tempfile
from datetime import datetime
from typing import List, Dict, Tuple, Any, Optional
from bs4 import BeautifulSoup
import pandas as pd
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
import requests
import random
import time

from utils import upload_to_firebase, send_email, db

# Initialize logger
logger = logging.getLogger(__name__)


def scrape_property_listings(scrape_url: str, city_filter: str) -> List[Dict[str, str]]:
    """
    Scrape property listings from a real estate website
    
    Args:
        scrape_url: URL to scrape
        city_filter: City name to filter properties by
    
    Returns:
        List of property dictionaries
    """
    try:
        # Rotating user agents
        user_agents: List[str] = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Firefox/89.0',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Firefox/89.0',
        ]
        
        headers: Dict[str, str] = {
            'User-Agent': random.choice(user_agents),
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
        }
        
        # Add retries
        max_retries: int = 3
        response = None
        for attempt in range(max_retries):
            try:
                response = requests.get(scrape_url, headers=headers, timeout=30)
                response.raise_for_status()
                break
            except requests.RequestException as e:
                if attempt == max_retries - 1:
                    raise
                time.sleep(2 ** attempt)  # Exponential backoff
        
        soup = BeautifulSoup(response.content, 'html.parser')
        
        # Initialize list to store property data
        properties: List[Dict[str, str]] = []
        
        # Example scraping logic for Zillow - adjust based on actual website structure
        property_cards = soup.find_all('div', class_=['list-card', 'property-card', 'zsg-photo-card-content'])
        
        for card in property_cards:
            # Extract property details
            title = card.find(['h3', 'h4', 'a'], class_=['list-card-title', 'property-card-title'])
            price = card.find(['div', 'span'], class_=['list-card-price', 'property-card-price'])
            address = card.find(['address', 'div'], class_=['list-card-addr', 'property-card-address'])
            beds = card.find(['span'], class_=['list-card-details', 'property-card-beds'])
            baths = card.find(['span'], class_=['list-card-details', 'property-card-baths'])
            sqft = card.find(['span'], class_=['list-card-details', 'property-card-sqft'])
            
            # Extract text from elements
            title_text: str = title.text.strip() if title else ""
            price_text: str = price.text.strip() if price else ""
            address_text: str = address.text.strip() if address else ""
            
            # Filter by city
            if city_filter.lower() in address_text.lower():
                # Extract beds, baths, sqft
                beds_text: str = beds.text.strip() if beds else ""
                baths_text: str = baths.text.strip() if baths else ""
                sqft_text: str = sqft.text.strip() if sqft else ""
                
                # Add property to list
                properties.append({
                    'Title': title_text,
                    'Price': price_text,
                    'Address': address_text,
                    'Beds': beds_text,
                    'Baths': baths_text,
                    'SqFt': sqft_text
                })
        
        return properties
    except Exception as e:
        logger.error(f"Error scraping property listings: {e}")
        raise


def generate_reports(properties: List[Dict[str, str]], city_filter: str) -> Tuple[str, str, str, str]:
    """
    Generate CSV and PDF reports from property data
    
    Args:
        properties: List of property dictionaries
        city_filter: City name for report naming
    
    Returns:
        Tuple of (csv_path, csv_filename, pdf_path, pdf_filename)
    """
    try:
        # Create DataFrame from properties
        df = pd.DataFrame(properties)
        
        # Create temporary directory for files
        with tempfile.TemporaryDirectory() as temp_dir:
            # Generate CSV report
            csv_filename: str = f"{city_filter}_property_listings.csv"
            csv_path: str = f"{temp_dir}/{csv_filename}"
            df.to_csv(csv_path, index=False)
            
            # Generate PDF report
            pdf_filename: str = f"{city_filter}_property_report.pdf"
            pdf_path: str = f"{temp_dir}/{pdf_filename}"
            
            # Create PDF document
            doc = SimpleDocTemplate(pdf_path, pagesize=letter)
            styles = getSampleStyleSheet()
            
            # Title
            title = Paragraph(f"Property Market Report - {city_filter}", styles['Title'])
            
            # Date
            date = Paragraph(f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles['Normal'])
            
            # Table data
            if not df.empty:
                # Convert DataFrame to list of lists for table
                table_data: List[List[Any]] = [df.columns.tolist()] + df.values.tolist()
                
                # Create table
                table = Table(table_data)
                
                # Add table style
                table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, 0), 12),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black)
                ]))
                
                # Build PDF
                elements = [title, Spacer(1, 20), date, Spacer(1, 20), table]
            else:
                # No properties found message
                no_data = Paragraph("No property listings found for the specified city.", styles['Normal'])
                elements = [title, Spacer(1, 20), date, Spacer(1, 20), no_data]
            
            doc.build(elements)
            
            return csv_path, csv_filename, pdf_path, pdf_filename
    except Exception as e:
        logger.error(f"Error generating reports: {e}")
        raise


def process_scraping_job(job_id: str, payment_data: Dict[str, Any]) -> None:
    """
    Process scraping job in background
    
    Args:
        job_id: Firestore job ID
        payment_data: Payment and scraping details
    """
    try:
        # Update job status to 'processing'
        db.collection('jobs').document(job_id).update({
            'status': 'processing',
            'updated_at': db.SERVER_TIMESTAMP
        })
        
        # Extract payment details
        user_email: str = payment_data['user_email']
        scrape_url: str = payment_data['scrape_url']
        city_filter: str = payment_data['city_filter']
        
        # Scrape property listings
        properties: List[Dict[str, str]] = scrape_property_listings(scrape_url, city_filter)
        
        if properties:
            # Generate reports
            csv_path, csv_filename, pdf_path, pdf_filename = generate_reports(properties, city_filter)
            
            if csv_path and pdf_path:
                # Upload reports to Firebase Storage
                csv_url: Optional[str] = upload_to_firebase(csv_path, csv_filename)
                pdf_url: Optional[str] = upload_to_firebase(pdf_path, pdf_filename)
                
                # Store report metadata in Firestore
                report_data: Dict[str, Any] = {
                    'job_id': job_id,
                    'user_email': user_email,
                    'city_filter': city_filter,
                    'csv_url': csv_url,
                    'pdf_url': pdf_url,
                    'created_at': db.SERVER_TIMESTAMP
                }
                report_ref = db.collection('reports').document()
                report_ref.set(report_data)
                
                # Send email with reports
                subject: str = f"Your Property Market Report - {city_filter}"
                body: str = f"""<html>
                    <body>
                        <h2>Your Property Market Report is Ready!</h2>
                        <p>Thank you for using our Real Estate Scraper Service. Please find your requested market report below.</p>
                        <p><strong>Report Details:</strong></p>
                        <ul>
                            <li>City: {city_filter}</li>
                            <li>Properties Found: {len(properties)}</li>
                            <li>Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</li>
                        </ul>
                        <p>You can download the reports using the links below (valid for 24 hours):</p>
                        <ul>
                            <li><a href='{csv_url}'>Download CSV Report</a></li>
                            <li><a href='{pdf_url}'>Download PDF Report</a></li>
                        </ul>
                        <p>Thank you for your business!</p>
                    </body>
                </html>"""
                
                # Send email with attachments
                attachments: List[Tuple[str, str]] = [(csv_path, csv_filename), (pdf_path, pdf_filename)]
                email_sent: bool = send_email(user_email, subject, body, attachments)
                
                if email_sent:
                    # Update job status to 'completed'
                    db.collection('jobs').document(job_id).update({
                        'status': 'completed',
                        'completed_at': db.SERVER_TIMESTAMP,
                        'report_id': report_ref.id,
                        'properties_found': len(properties)
                    })
                else:
                    # Update job status to 'failed'
                    db.collection('jobs').document(job_id).update({
                        'status': 'failed',
                        'error': 'Failed to send email',
                        'updated_at': db.SERVER_TIMESTAMP
                    })
            else:
                # Update job status to 'failed'
                db.collection('jobs').document(job_id).update({
                    'status': 'failed',
                    'error': 'Failed to generate reports',
                    'updated_at': db.SERVER_TIMESTAMP
                })
        else:
            # No properties found, send email notification
            subject: str = f"Property Market Report - {city_filter}"
            body: str = f"""<html>
                <body>
                    <h2>Your Property Market Report</h2>
                    <p>Thank you for using our Real Estate Scraper Service.</p>
                    <p>Unfortunately, we were unable to find any property listings for {city_filter} at the provided URL.</p>
                    <p>Please try again with a different URL or city.</p>
                </body>
            </html>"""
            
            send_email(user_email, subject, body)
            
            # Update job status to 'completed' with no properties found
            db.collection('jobs').document(job_id).update({
                'status': 'completed',
                'properties_found': 0,
                'completed_at': db.SERVER_TIMESTAMP
            })
    except Exception as e:
        # Update job status to 'failed'
        db.collection('jobs').document(job_id).update({
            'status': 'failed',
            'error': str(e),
            'updated_at': db.SERVER_TIMESTAMP
        })
        logger.error(f"Error processing scraping job {job_id}: {e}")
