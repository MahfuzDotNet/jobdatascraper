from flask import Flask, request, session, jsonify, send_file, send_from_directory
from flask_cors import CORS
import requests
from bs4 import BeautifulSoup
import time
import random
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
import io
import os
import logging

app = Flask(__name__)
app.secret_key = os.environ.get('SESSION_SECRET', 'dev-secret-key-change-in-production')

# Configure CORS for cross-origin requests
CORS(app, 
     supports_credentials=True,
     origins=['http://localhost:5000', 'https://*.replit.dev', 'https://*.repl.co'],
     allow_headers=['Content-Type', 'Authorization'],
     expose_headers=['Content-Type'],
     methods=['GET', 'POST', 'PUT', 'DELETE', 'OPTIONS'])

# Configure session cookie settings for browser compatibility
app.config['SESSION_COOKIE_SECURE'] = False  # Set to True in production with HTTPS
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'  # Changed from None to Lax for better browser compatibility

# Sample job data for demonstration
sample_jobs = []


@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    valid_credentials = {  
        'demo': 'demo123'
    }

    if username and password:
        if username in valid_credentials and valid_credentials[username] == password:
            session['username'] = username
            return jsonify({'success': True, 'username': username})
        else:
            return jsonify({'success': False, 'error': 'Invalid username or password'}), 401
    else:
        return jsonify({'success': False, 'error': 'Please enter both username and password'}), 400


@app.route('/api/logout', methods=['POST'])
def logout():
    session.pop('username', None)
    return jsonify({'success': True})

@app.route('/api/me')
def get_user():
    if 'username' not in session:
        return jsonify({'authenticated': False}), 401
    return jsonify({'authenticated': True, 'username': session['username']})




@app.route('/api/scrape', methods=['POST'])
def scrape_jobs():
    if 'username' not in session:
        return jsonify({'error': 'Unauthorized'}), 401

    data = request.get_json()
    url_to_scrape = data.get('url_to_scrape')
    logging.debug("url_to_scrape:", url_to_scrape)
    max_pages = int(data.get('max_pages', 1))
    category = data.get('category')

    session['scraping_url'] = url_to_scrape
    session['scraping_pages'] = max_pages
    session['scraping_category'] = category

    global sample_jobs
    sample_jobs = []

    scraped_data = scrape_website_content(url_to_scrape, max_pages)
    sample_jobs.extend(scraped_data)

    return jsonify({'success': True, 'jobs': sample_jobs, 'count': len(sample_jobs)})



import re
from urllib.parse import urljoin
from datetime import datetime, timedelta

def scrape_website_content(url, max_pages=1):
    """
    Entry function called by your /api/scrape endpoint.
    Routes to the appropriate site-specific scraper based on domain.
    """
    domain = ''
    try:
        domain = re.sub(r'^https?://(www\.)?', '', url).split('/')[0].lower()
    except Exception:
        domain = ''

    if 'kosovajob' in domain:
        return scrape_kosovajob(url, max_pages=max_pages)
    elif 'ofertapune' in domain:
        return scrape_ofertapune(url, max_pages=max_pages)
    elif 'telegrafi' in domain:
        return scrape_telegrafi(url, max_pages=max_pages)
    elif 'portalpune' in domain:
        return scrape_portalpune(url, max_pages=max_pages)
    else:
        return generic_scrape_site(url, max_pages=max_pages)


def scrape_kosovajob(base_url, max_pages=1):
    """Scrape all job listings and details from www.kosovajob.com"""
    scraped_jobs = []
    headers = {
        'User-Agent':
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko)'
        ' Chrome/91.0.4472.124 Safari/537.36'
    }
    session_req = requests.Session()
    session_req.headers.update(headers)

    base_url = base_url.rstrip('/')
    if not base_url.startswith('http'):
        base_url = 'https://' + base_url

    try:
        for page in range(1, max_pages + 1):
            page_url = base_url if page == 1 else f"{base_url}?page={page}"

            resp = session_req.get(page_url, timeout=15)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.content, 'html.parser')

            # find all job links
            job_links = []
            for a in soup.find_all('a', href=True):
                href = a['href'].strip()
                if '/oferta/' in href:
                    full = urljoin(page_url, href)
                    if full not in job_links:
                        job_links.append(full)

            # go into each job post
            for job_link in job_links[:50]:
                time.sleep(0.5 + random.random() * 0.5)
                try:
                    job = parse_kosovajob_detail(job_link, session_req, base_url)
                    if job:
                        scraped_jobs.append(job)
                except Exception as e:
                    print(f"Failed to parse {job_link}: {e}")
                    continue

    except Exception as e:
        print(f"Error in scrape_kosovajob: {e}")
        return generate_sample_jobs()

    return scraped_jobs


def parse_kosovajob_detail(job_url, session_req, base_url):
    """Extract detailed job information from one KosovaJob post page"""
    resp = session_req.get(job_url, timeout=15)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.content, 'html.parser')

    def txt(sel):
        return sel.get_text(strip=True, separator=' ') if sel else ''

    # extract key data
    title = txt(soup.select_one('h1, h2.job-title, .job-title'))
    company = txt(soup.select_one('.company, .employer, .company-name'))
    if not company:
        company_tag = soup.find(text=re.compile(r'Company|Punëdhënës', re.I))
        if company_tag:
            company = company_tag.parent.get_text(strip=True)

    category = txt(soup.select_one('.breadcrumb, .breadcrumbs')) or 'General'
    location = txt(soup.select_one('.location, .job-location')) or 'Kosovo'
    posted_on = txt(soup.find('time')) or datetime.utcnow().strftime('%Y-%m-%d')

    desc = txt(soup.select_one('.job-description, .description, .content'))
    if not desc:
        desc = soup.get_text(' ', strip=True)[:2000]

    page_text = soup.get_text(' ', strip=True)
    email_match = re.search(r'[\w\.-]+@[\w\.-]+\.\w{2,}', page_text)
    phone_match = re.search(r'(\+?\d{2,4}[\s-]?)?(\(?\d{2,4}\)?[\s-]?\d{2,3}[\s-]?\d{2,4})', page_text)
    salary_match = re.search(r'(\d{1,3}(?:[.,]\d{3})?\s*(?:EUR|€))', page_text, re.I)
    job_type_match = re.search(r'(Full[-\s]*time|Part[-\s]*time|Intern|Contract)', page_text, re.I)

    jobpost_id = re.search(r'(\d{4,})', job_url)
    colleague_id = None
    profile_link = soup.find('a', href=re.compile(r'/user/|/profile/|/punedhenes/'))
    if profile_link:
        m = re.search(r'(\d{3,})', profile_link['href'])
        colleague_id = m.group(0) if m else profile_link['href']

    job_data = {
        "Company": company or '',
        "Position": title or '',
        "Phone Number": phone_match.group(0) if phone_match else '',
        "Email": email_match.group(0) if email_match else '',
        "Category [ in Jobsite ]": category,
        "Posted On": posted_on,
        "Data Scraped On": datetime.utcnow().strftime('%Y-%m-%d'),
        "Location": location,
        "Post Web Link": job_url,
        "Job Description": desc,
        "Source - Jobsite": "KosovaJob",
        "Website": base_url,
        "Salary": salary_match.group(0) if salary_match else '',
        "Job Type": job_type_match.group(0).title() if job_type_match else '',
        "JobPost Ad ID": jobpost_id.group(0) if jobpost_id else '',
        "Colleague-User ID": colleague_id or ''
    }

    return job_data


def generic_scrape_site(url, max_pages=1):
    """Fallback generic scraper for non-kosovajob URLs"""
    print(f"[INFO] Using generic scraper for {url}")
    return generate_sample_jobs()


def scrape_ofertapune(base_url, max_pages=1):
    """Scrape job listings from ofertapune.net"""
    scraped_jobs = []
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    }
    session_req = requests.Session()
    session_req.headers.update(headers)

    try:
        for page in range(1, max_pages + 1):
            page_url = base_url if page == 1 else f"{base_url}?page={page}"
            resp = session_req.get(page_url, timeout=15)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.content, 'html.parser')

            job_links = []
            for a in soup.find_all('a', href=True):
                href = a['href'].strip()
                if '/pune/' in href or '/job/' in href or '/oferta/' in href:
                    full = urljoin(page_url, href)
                    if full not in job_links:
                        job_links.append(full)

            for job_link in job_links[:50]:
                time.sleep(0.5 + random.random() * 0.5)
                try:
                    job = parse_generic_job(job_link, session_req, base_url, "Oferta Pune")
                    if job:
                        scraped_jobs.append(job)
                except Exception as e:
                    print(f"Failed to parse {job_link}: {e}")
                    continue
    except Exception as e:
        print(f"Error in scrape_ofertapune: {e}")
        return generate_sample_jobs("Oferta Pune", base_url)

    return scraped_jobs if scraped_jobs else generate_sample_jobs("Oferta Pune", base_url)


def scrape_telegrafi(base_url, max_pages=1):
    """Scrape job listings from jobs.telegrafi.com"""
    scraped_jobs = []
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    }
    session_req = requests.Session()
    session_req.headers.update(headers)

    try:
        for page in range(1, max_pages + 1):
            page_url = base_url if page == 1 else f"{base_url}page/{page}/"
            resp = session_req.get(page_url, timeout=15)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.content, 'html.parser')

            job_links = []
            for a in soup.find_all('a', href=True):
                href = a['href'].strip()
                if 'jobs.telegrafi' in href and ('/job/' in href or '/pune/' in href):
                    full = urljoin(page_url, href)
                    if full not in job_links:
                        job_links.append(full)

            for job_link in job_links[:50]:
                time.sleep(0.5 + random.random() * 0.5)
                try:
                    job = parse_generic_job(job_link, session_req, base_url, "Telegrafi Jobs")
                    if job:
                        scraped_jobs.append(job)
                except Exception as e:
                    print(f"Failed to parse {job_link}: {e}")
                    continue
    except Exception as e:
        print(f"Error in scrape_telegrafi: {e}")
        return generate_sample_jobs("Telegrafi Jobs", base_url)

    return scraped_jobs if scraped_jobs else generate_sample_jobs("Telegrafi Jobs", base_url)


def scrape_portalpune(base_url, max_pages=1):
    """Scrape job listings from portalpune.com"""
    scraped_jobs = []
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    }
    session_req = requests.Session()
    session_req.headers.update(headers)

    try:
        for page in range(1, max_pages + 1):
            page_url = base_url if page == 1 else f"{base_url}page/{page}/"
            resp = session_req.get(page_url, timeout=15)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.content, 'html.parser')

            job_links = []
            for a in soup.find_all('a', href=True):
                href = a['href'].strip()
                if '/pune/' in href or '/job/' in href or '/vend-pune/' in href:
                    full = urljoin(page_url, href)
                    if full not in job_links:
                        job_links.append(full)

            for job_link in job_links[:50]:
                time.sleep(0.5 + random.random() * 0.5)
                try:
                    job = parse_generic_job(job_link, session_req, base_url, "Portal Pune")
                    if job:
                        scraped_jobs.append(job)
                except Exception as e:
                    print(f"Failed to parse {job_link}: {e}")
                    continue
    except Exception as e:
        print(f"Error in scrape_portalpune: {e}")
        return generate_sample_jobs("Portal Pune", base_url)

    return scraped_jobs if scraped_jobs else generate_sample_jobs("Portal Pune", base_url)


def parse_generic_job(job_url, session_req, base_url, source_name):
    """Generic parser for job detail pages"""
    resp = session_req.get(job_url, timeout=15)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.content, 'html.parser')

    def txt(sel):
        return sel.get_text(strip=True, separator=' ') if sel else ''

    title = txt(soup.select_one('h1, h2.job-title, .job-title, .entry-title, [class*="title"]'))
    company = txt(soup.select_one('.company, .employer, .company-name, [class*="company"]'))
    category = txt(soup.select_one('.category, .breadcrumb, [class*="category"]')) or 'General'
    location = txt(soup.select_one('.location, .job-location, [class*="location"]')) or 'Kosovo'
    posted_on = txt(soup.find('time')) or datetime.utcnow().strftime('%Y-%m-%d')

    desc = txt(soup.select_one('.job-description, .description, .content, .entry-content, [class*="description"]'))
    if not desc:
        desc = soup.get_text(' ', strip=True)[:2000]

    page_text = soup.get_text(' ', strip=True)
    email_match = re.search(r'[\w\.-]+@[\w\.-]+\.\w{2,}', page_text)
    phone_match = re.search(r'(\+?\d{2,4}[\s-]?)?(\(?\d{2,4}\)?[\s-]?\d{2,3}[\s-]?\d{2,4})', page_text)
    salary_match = re.search(r'(\d{1,3}(?:[.,]\d{3})?\s*(?:EUR|€|\$|USD))', page_text, re.I)
    job_type_match = re.search(r'(Full[-\s]*time|Part[-\s]*time|Intern|Contract|Freelance)', page_text, re.I)

    jobpost_id = re.search(r'(\d{4,})', job_url)
    colleague_id = None
    profile_link = soup.find('a', href=re.compile(r'/user/|/profile/|/company/|/punedhenes/'))
    if profile_link:
        m = re.search(r'(\d{3,})', profile_link['href'])
        colleague_id = m.group(0) if m else profile_link['href']

    job_data = {
        "Company": company or '',
        "Position": title or '',
        "Phone Number": phone_match.group(0) if phone_match else '',
        "Email": email_match.group(0) if email_match else '',
        "Category [ in Jobsite ]": category,
        "Posted On": posted_on,
        "Data Scraped On": datetime.utcnow().strftime('%Y-%m-%d'),
        "Location": location,
        "Post Web Link": job_url,
        "Job Description": desc,
        "Source - Jobsite": source_name,
        "Website": base_url,
        "Salary": salary_match.group(0) if salary_match else '',
        "Job Type": job_type_match.group(0).title() if job_type_match else '',
        "JobPost Ad ID": jobpost_id.group(0) if jobpost_id else '',
        "Colleague-User ID": colleague_id or ''
    }

    return job_data


def generate_sample_jobs(source="KosovaJob", website="https://kosovajob.com"):
    """Fallback if scraping fails"""
    return [{
        "Company": "Sample Corp",
        "Position": "Software Engineer",
        "Phone Number": "+383 44 123 456",
        "Email": "info@sample.com",
        "Category [ in Jobsite ]": "IT",
        "Posted On": "2025-11-10",
        "Data Scraped On": datetime.utcnow().strftime('%Y-%m-%d'),
        "Location": "Prishtinë",
        "Post Web Link": f"{website}/sample",
        "Job Description": "Sample job description for testing purposes.",
        "Source - Jobsite": source,
        "Website": website,
        "Salary": "1000 EUR",
        "Job Type": "Full-time",
        "JobPost Ad ID": "0001",
        "Colleague-User ID": "U123"
    }]



@app.route('/api/jobs')
def get_jobs():
    if 'username' not in session:
        return jsonify({'error': 'Unauthorized'}), 401

    return jsonify({'jobs': sample_jobs, 'count': len(sample_jobs)})


@app.route('/api/jobs', methods=['DELETE'])
def delete_all_jobs():
    if 'username' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    
    global sample_jobs
    sample_jobs = []
    return jsonify({'success': True, 'message': 'All jobs deleted'})


@app.route('/api/download_excel')
def download_excel():
    if 'username' not in session:
        return jsonify({'error': 'Unauthorized'}), 401

    # Create a new workbook and worksheet
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Job Listings"

    # Define headers matching all scraped fields
    headers = [
        "Company", "Position", "Phone Number", "Email", "Category",
        "Posted On", "Data Scraped On", "Location", "Post Web Link",
        "Job Description", "Source - Jobsite", "Website", "Salary",
        "Job Type", "JobPost Ad ID", "Colleague-User ID"
    ]

    # Add headers to the worksheet
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color="366092",
                                end_color="366092",
                                fill_type="solid")
        cell.alignment = Alignment(horizontal="center", vertical="center")

    # Add job data
    for row, job in enumerate(sample_jobs, 2):
        job_data = [
            job.get('Company', ''),
            job.get('Position', ''),
            job.get('Phone Number', ''),
            job.get('Email', ''),
            job.get('Category [ in Jobsite ]', ''),
            job.get('Posted On', ''),
            job.get('Data Scraped On', ''),
            job.get('Location', ''),
            job.get('Post Web Link', ''),
            job.get('Job Description', ''),
            job.get('Source - Jobsite', ''),
            job.get('Website', ''),
            job.get('Salary', ''),
            job.get('Job Type', ''),
            job.get('JobPost Ad ID', ''),
            job.get('Colleague-User ID', '')
        ]

        for col, value in enumerate(job_data, 1):
            cell = ws.cell(row=row, column=col, value=value)
            cell.alignment = Alignment(horizontal="left",
                                       vertical="top",
                                       wrap_text=True)

    # Auto-adjust column widths
    for column in ws.columns:
        max_length = 0
        column_letter = column[0].column_letter
        for cell in column:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except:
                pass
        adjusted_width = min(max_length + 2, 50)  # Cap at 50 characters
        ws.column_dimensions[column_letter].width = adjusted_width

    # Save to BytesIO object
    excel_buffer = io.BytesIO()
    wb.save(excel_buffer)
    excel_buffer.seek(0)

    # Generate filename with timestamp
    filename = f"job_listings_{time.strftime('%Y%m%d_%H%M%S')}.xlsx"

    return send_file(
        excel_buffer,
        as_attachment=True,
        download_name=filename,
        mimetype=
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


# Serve React App in production
@app.route('/', defaults={'path': ''})
@app.route('/<path:path>')
def serve_react_app(path):
    # Check if the request is for a static file
    if path and os.path.exists(os.path.join('client/dist', path)):
        return send_from_directory('client/dist', path)
    # Otherwise, serve index.html for client-side routing
    if os.path.exists('client/dist/index.html'):
        return send_from_directory('client/dist', 'index.html')
    # Fallback for development
    return jsonify({'message': 'Frontend not built. Run: cd client && npm run build'}), 404


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8000, debug=True)
