from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_mail import Mail, Message
import json
import csv
import os
import uuid
import random
import re
from functools import wraps
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash
import webbrowser
import threading

app = Flask(__name__)
app.secret_key = 'super_secret_optisaas_key'

# Email Configuration
app.config['MAIL_SERVER'] = os.getenv('MAIL_SERVER', 'smtp.gmail.com')
app.config['MAIL_PORT'] = int(os.getenv('MAIL_PORT', 587))
app.config['MAIL_USE_TLS'] = os.getenv('MAIL_USE_TLS', True)
app.config['MAIL_USERNAME'] = os.getenv('MAIL_USERNAME', 'your-email@gmail.com')
app.config['MAIL_PASSWORD'] = os.getenv('MAIL_PASSWORD', 'your-app-password')
app.config['MAIL_DEFAULT_SENDER'] = os.getenv('MAIL_DEFAULT_SENDER', 'noreply@optisaas.com')
mail = Mail(app)

# Currency Configuration (moved to top level for initialization)
CURRENCIES = {
    'USD': {'symbol': '$', 'name': 'US Dollar', 'rate': 1.0},
    'EUR': {'symbol': '€', 'name': 'Euro', 'rate': 0.92},
    'GBP': {'symbol': '£', 'name': 'British Pound', 'rate': 0.79},
    'JPY': {'symbol': '¥', 'name': 'Japanese Yen', 'rate': 149.50},
    'CNY': {'symbol': '¥', 'name': 'Chinese Yuan', 'rate': 7.24},
    'INR': {'symbol': '₹', 'name': 'Indian Rupee', 'rate': 83.12},
    'AUD': {'symbol': 'A$', 'name': 'Australian Dollar', 'rate': 1.52},
    'CAD': {'symbol': 'C$', 'name': 'Canadian Dollar', 'rate': 1.36},
    'CHF': {'symbol': 'Fr', 'name': 'Swiss Franc', 'rate': 0.88},
    'SGD': {'symbol': 'S$', 'name': 'Singapore Dollar', 'rate': 1.34},
    'HKD': {'symbol': 'HK$', 'name': 'Hong Kong Dollar', 'rate': 7.81},
    'MXN': {'symbol': '$', 'name': 'Mexican Peso', 'rate': 17.05},
    'NZD': {'symbol': 'NZ$', 'name': 'New Zealand Dollar', 'rate': 1.62},
    'ZAR': {'symbol': 'R', 'name': 'South African Rand', 'rate': 18.50},
    'SEK': {'symbol': 'kr', 'name': 'Swedish Krona', 'rate': 10.50},
    'NOK': {'symbol': 'kr', 'name': 'Norwegian Krone', 'rate': 10.72},
    'DKK': {'symbol': 'kr', 'name': 'Danish Krone', 'rate': 6.85},
    'THB': {'symbol': '฿', 'name': 'Thai Baht', 'rate': 36.50},
    'MYR': {'symbol': 'RM', 'name': 'Malaysian Ringgit', 'rate': 4.75},
    'PHP': {'symbol': '₱', 'name': 'Philippine Peso', 'rate': 56.50},
    'PKR': {'symbol': '₨', 'name': 'Pakistani Rupee', 'rate': 278.00},
    'IDR': {'symbol': 'Rp', 'name': 'Indonesian Rupiah', 'rate': 15500.00},
    'VND': {'symbol': '₫', 'name': 'Vietnamese Dong', 'rate': 24500.00},
    'BRL': {'symbol': 'R$', 'name': 'Brazilian Real', 'rate': 4.97},
}

# Jinja2 filter for currency formatting
def format_currency_filter(amount, currency_code='USD'):
    """Jinja2 filter to format currency"""
    if currency_code not in CURRENCIES:
        currency_code = 'USD'
    currency_info = CURRENCIES[currency_code]
    symbol = currency_info['symbol']
    return f"{symbol}{float(amount):.2f}"

app.jinja_env.filters['currency'] = format_currency_filter

# Currency conversion function
def convert_currency(amount, from_currency='USD', to_currency='USD'):
    """Convert amount from one currency to another"""
    if from_currency not in CURRENCIES or to_currency not in CURRENCIES:
        return amount
    if from_currency == to_currency:
        return amount
    
    # Convert to USD first, then to target currency
    amount_in_usd = amount / CURRENCIES[from_currency]['rate']
    amount_in_target = amount_in_usd * CURRENCIES[to_currency]['rate']
    return amount_in_target

DATA_DIR = os.path.join(os.path.dirname(__file__), 'data')
SUBSCRIPTIONS_FILE = os.path.join(DATA_DIR, 'subscriptions.json')
CONTACT_FILE = os.path.join(DATA_DIR, 'contact_messages.csv')
USERS_FILE = os.path.join(DATA_DIR, 'users.json')
SUPPORT_TICKETS_FILE = os.path.join(DATA_DIR, 'support_tickets.json')
APPROVALS_FILE = os.path.join(DATA_DIR, 'approvals.json')
AUDIT_LOG_FILE = os.path.join(DATA_DIR, 'audit_log.json')
API_KEYS_FILE = os.path.join(DATA_DIR, 'api_keys.json')

# Ensure data directory and files exist
os.makedirs(DATA_DIR, exist_ok=True)
if not os.path.exists(SUBSCRIPTIONS_FILE):
    with open(SUBSCRIPTIONS_FILE, 'w') as f:
        json.dump([], f)
if not os.path.exists(CONTACT_FILE):
    with open(CONTACT_FILE, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Name', 'Email', 'Message'])
if not os.path.exists(USERS_FILE):
    with open(USERS_FILE, 'w') as f:
        # Create default admin user
        users = [{
            'email': 'admin@optisaas.com',
            'password': generate_password_hash('admin123'),
            'company_name': 'OptiSaaS Admin',
            'role': 'admin',
            'currency': 'USD',
            'api_key': str(uuid.uuid4())
        }]
        json.dump(users, f)
if not os.path.exists(SUPPORT_TICKETS_FILE):
    with open(SUPPORT_TICKETS_FILE, 'w') as f:
        json.dump([], f)
if not os.path.exists(APPROVALS_FILE):
    with open(APPROVALS_FILE, 'w') as f:
        json.dump([], f)
if not os.path.exists(AUDIT_LOG_FILE):
    with open(AUDIT_LOG_FILE, 'w') as f:
        json.dump([], f)
if not os.path.exists(API_KEYS_FILE):
    with open(API_KEYS_FILE, 'w') as f:
        json.dump([], f)

def load_subscriptions(user_email=None):
    try:
        with open(SUBSCRIPTIONS_FILE, 'r') as f:
            all_subs = json.load(f)
            if user_email:
                return [sub for sub in all_subs if sub.get('user_email') == user_email]
            return all_subs
    except (FileNotFoundError, json.JSONDecodeError):
        return []

def save_subscriptions(data, user_email=None):
    # Add user_email to each subscription if provided
    if user_email:
        for sub in data:
            if 'user_email' not in sub:
                sub['user_email'] = user_email
    with open(SUBSCRIPTIONS_FILE, 'w') as f:
        json.dump(data, f, indent=4)

def load_users():
    try:
        with open(USERS_FILE, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []

def save_users(data):
    with open(USERS_FILE, 'w') as f:
        json.dump(data, f, indent=4)

# Support Tickets Functions
def load_support_tickets():
    try:
        with open(SUPPORT_TICKETS_FILE, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []

def save_support_tickets(data):
    with open(SUPPORT_TICKETS_FILE, 'w') as f:
        json.dump(data, f, indent=4)

# Approvals Functions
def load_approvals():
    try:
        with open(APPROVALS_FILE, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []

def save_approvals(data):
    with open(APPROVALS_FILE, 'w') as f:
        json.dump(data, f, indent=4)

# Audit Log Functions
def log_action(user_email, action, details):
    logs = []
    try:
        with open(AUDIT_LOG_FILE, 'r') as f:
            logs = json.load(f)
    except:
        pass
    
    logs.append({
        'timestamp': datetime.now().isoformat(),
        'user_email': user_email,
        'action': action,
        'details': details
    })
    
    with open(AUDIT_LOG_FILE, 'w') as f:
        json.dump(logs, f, indent=4)

def load_audit_logs(user_email=None):
    try:
        with open(AUDIT_LOG_FILE, 'r') as f:
            logs = json.load(f)
            if user_email:
                return [log for log in logs if log.get('user_email') == user_email]
            return logs
    except:
        return []

# API Key Functions
def generate_api_key(user_email):
    users = load_users()
    for user in users:
        if user['email'] == user_email:
            user['api_key'] = str(uuid.uuid4())
            save_users(users)
            return user['api_key']
    return None

def is_valid_api_key(api_key):
    users = load_users()
    return any(user.get('api_key') == api_key for user in users)

def send_support_ticket_notification(email, ticket_id, subject, priority):
    """Send confirmation email when support ticket is created"""
    try:
        msg = Message(
            subject=f'Support Ticket Created - #{ticket_id[:8]}',
            recipients=[email],
            body=f'''Hello,

Thank you for contacting OptiSaaS Support!

Ticket Details:
- Ticket ID: {ticket_id[:8]}
- Subject: {subject}
- Priority: {priority.upper()}
- Status: Open

Your ticket has been received and will be reviewed by our support team.
Average response time: 1-2 hours during business days, 24 hours on weekends.

You can view your ticket status at: https://optisaas.io/support

Best regards,
OptiSaaS Support Team
            ''',
            html=f'''<html>
<body style="font-family: Arial, sans-serif; background-color: #f5f5f5; padding: 20px;">
  <div style="max-width: 600px; margin: 0 auto; background-color: white; padding: 40px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1);">
    <h2 style="color: #ea580c; margin-bottom: 20px;">Support Ticket Created</h2>
    <p style="color: #333; font-size: 16px; line-height: 1.6;">Hello,</p>
    <p style="color: #333; font-size: 16px; line-height: 1.6;">Thank you for contacting OptiSaaS Support!</p>
    <div style="background-color: #f0f0f0; border-left: 4px solid #ea580c; padding: 15px; margin: 20px 0; border-radius: 4px;">
      <p><strong>Ticket Details:</strong></p>
      <ul style="margin: 10px 0; padding-left: 20px;">
        <li>Ticket ID: {ticket_id[:8]}</li>
        <li>Subject: {subject}</li>
        <li>Priority: <span style="color: #ea580c; font-weight: bold;">{priority.upper()}</span></li>
        <li>Status: <span style="color: #4CAF50; font-weight: bold;">Open</span></li>
      </ul>
    </div>
    <p style="color: #666; font-size: 14px;">Your ticket has been received and will be reviewed by our support team.</p>
    <p style="color: #999; font-size: 12px;">Average response time: 1-2 hours during business days, 24 hours on weekends.</p>
    <hr style="border: none; border-top: 1px solid #ddd; margin: 20px 0;" />
    <p style="color: #999; font-size: 12px;">Best regards,<br>OptiSaaS Support Team</p>
  </div>
</body>
</html>'''
        )
        mail.send(msg)
        log_action(email, 'Support Ticket Notification', f'Confirmation sent for ticket {ticket_id[:8]}')
        return True
    except Exception as e:
        log_action(email, 'Support Ticket Notification Failed', f'Error: {str(e)}')
        return False

def send_approval_request_notification(email, app_name, price, justification):
    """Send confirmation when subscription approval request is submitted"""
    try:
        msg = Message(
            subject=f'Subscription Approval Request: {app_name}',
            recipients=[email],
            body=f'''Hello,

Your subscription approval request has been submitted!

Request Details:
- Application: {app_name}
- Price: ${price}/month
- Status: Pending Review
- Expected Decision: Within 1-3 business days

Your justification: {justification[:100]}...

You will receive an email notification once your request is reviewed.

Best regards,
OptiSaaS Team
            ''',
            html=f'''<html>
<body style="font-family: Arial, sans-serif; background-color: #f5f5f5; padding: 20px;">
  <div style="max-width: 600px; margin: 0 auto; background-color: white; padding: 40px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1);">
    <h2 style="color: #ea580c; margin-bottom: 20px;">Approval Request Submitted</h2>
    <p style="color: #333; font-size: 16px; line-height: 1.6;">Hello,</p>
    <p style="color: #333; font-size: 16px; line-height: 1.6;">Your subscription approval request has been submitted!</p>
    <div style="background-color: #f0f0f0; border-left: 4px solid #ea580c; padding: 15px; margin: 20px 0; border-radius: 4px;">
      <p><strong>Request Details:</strong></p>
      <ul style="margin: 10px 0; padding-left: 20px;">
        <li>Application: {app_name}</li>
        <li>Price: ${price}/month</li>
        <li>Status: <span style="color: #FFA500; font-weight: bold;">Pending Review</span></li>
        <li>Expected Decision: Within 1-3 business days</li>
      </ul>
    </div>
    <p style="color: #666; font-size: 14px;">You will receive an email notification once your request is reviewed.</p>
    <hr style="border: none; border-top: 1px solid #ddd; margin: 20px 0;" />
    <p style="color: #999; font-size: 12px;">Best regards,<br>OptiSaaS Team</p>
  </div>
</body>
</html>'''
        )
        mail.send(msg)
        log_action(email, 'Approval Request Notification', f'Confirmation sent for {app_name}')
        return True
    except Exception as e:
        log_action(email, 'Approval Request Notification Failed', f'Error: {str(e)}')
        return False

def send_approval_status_notification(email, app_name, status, admin_comment=''):
    """Send email when approval request is reviewed"""
    try:
        status_color = '#4CAF50' if status == 'approved' else '#f44336'
        status_text = 'APPROVED' if status == 'approved' else 'REJECTED'
        
        msg = Message(
            subject=f'Approval {status_text}: {app_name}',
            recipients=[email],
            body=f'''Hello,

Your subscription approval request has been reviewed.

Application: {app_name}
Decision: {status_text}

Admin Comment: {admin_comment if admin_comment else 'No additional comments'}

If approved, your new subscription will be activated immediately.

Best regards,
OptiSaaS Team
            ''',
            html=f'''<html>
<body style="font-family: Arial, sans-serif; background-color: #f5f5f5; padding: 20px;">
  <div style="max-width: 600px; margin: 0 auto; background-color: white; padding: 40px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1);">
    <h2 style="color: #ea580c; margin-bottom: 20px;">Subscription Approval Decision</h2>
    <p style="color: #333; font-size: 16px; line-height: 1.6;">Hello,</p>
    <p style="color: #333; font-size: 16px; line-height: 1.6;">Your subscription approval request has been reviewed.</p>
    <div style="background-color: #f0f0f0; border-left: 4px solid {status_color}; padding: 15px; margin: 20px 0; border-radius: 4px;">
      <p><strong>Application:</strong> {app_name}</p>
      <p><strong>Decision:</strong> <span style="color: {status_color}; font-weight: bold; font-size: 18px;">{status_text}</span></p>
      <p><strong>Admin Comment:</strong> {admin_comment if admin_comment else 'No additional comments'}</p>
    </div>
    <p style="color: #666; font-size: 14px;">If approved, your new subscription will be activated immediately.</p>
    <hr style="border: none; border-top: 1px solid #ddd; margin: 20px 0;" />
    <p style="color: #999; font-size: 12px;">Best regards,<br>OptiSaaS Team</p>
  </div>
</body>
</html>'''
        )
        mail.send(msg)
        log_action(email, 'Approval Status Notification', f'{status_text} notification for {app_name}')
        return True
    except Exception as e:
        log_action(email, 'Approval Status Notification Failed', f'Error: {str(e)}')
        return False

        return False

def get_user_currency(email):
    """Get user's preferred currency"""
    users = load_users()
    user = next((u for u in users if u['email'] == email), None)
    if user and user.get('currency'):
        return user.get('currency')
    return 'USD'  # Default to USD

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'logged_in' not in session:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        users = load_users()
        
        user = next((u for u in users if u['email'] == email), None)
        if user and check_password_hash(user['password'], password):
            session['logged_in'] = True
            session['email'] = email
            session['company_name'] = user.get('company_name', 'Company')
            session['role'] = user.get('role', 'user')
            session['currency'] = user.get('currency', 'USD')
            log_action(email, 'Login', 'User logged in')
            return redirect(url_for('dashboard'))
        else:
            flash("Invalid credentials", "error")
    return render_template('login.html')

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        company_name = request.form.get('company_name')
        
        # Validation
        if not email or not password or not company_name:
            flash("All fields are required", "error")
            return redirect(url_for('signup'))
        
        if password != confirm_password:
            flash("Passwords do not match", "error")
            return redirect(url_for('signup'))
        
        if len(password) < 6:
            flash("Password must be at least 6 characters", "error")
            return redirect(url_for('signup'))
        
        users = load_users()
        if any(u['email'] == email for u in users):
            flash("Email already registered", "error")
            return redirect(url_for('signup'))
        
        # Create new user (first user is admin)
        new_user = {
            'email': email,
            'password': generate_password_hash(password),
            'company_name': company_name,
            'role': 'admin' if len(users) == 0 else 'user',
            'currency': 'USD'
        }
        users.append(new_user)
        save_users(users)
        
        flash("Account created successfully! Please log in.", "success")
        return redirect(url_for('login'))
    
    return render_template('signup.html')

@app.route('/logout')
def logout():
    session.pop('logged_in', None)
    session.pop('email', None)
    session.pop('company_name', None)
    return redirect(url_for('login'))

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    users = load_users()
    current_user = next((u for u in users if u['email'] == session.get('email')), None)
    
    if request.method == 'POST':
        action = request.form.get('action')
        
        if action == 'update_profile':
            company_name = request.form.get('company_name')
            
            # Update user
            for user in users:
                if user['email'] == session.get('email'):
                    user['company_name'] = company_name
                    break
            
            save_users(users)
            session['company_name'] = company_name
            flash("Profile updated successfully!", "success")
            return redirect(url_for('profile'))
        
        elif action == 'change_password':
            current_password = request.form.get('current_password')
            new_password = request.form.get('new_password')
            confirm_password = request.form.get('confirm_password')
            
            # Validate
            if not check_password_hash(current_user['password'], current_password):
                flash("Current password is incorrect", "error")
                return redirect(url_for('profile'))
            
            if new_password != confirm_password:
                flash("New passwords do not match", "error")
                return redirect(url_for('profile'))
            
            if len(new_password) < 6:
                flash("Password must be at least 6 characters", "error")
                return redirect(url_for('profile'))
            
            # Update password
            for user in users:
                if user['email'] == session.get('email'):
                    user['password'] = generate_password_hash(new_password)
                    break
            
            save_users(users)
            flash("Password changed successfully!", "success")
            return redirect(url_for('profile'))
        
        elif action == 'change_currency':
            currency = request.form.get('currency')
            if currency in CURRENCIES:
                for user in users:
                    if user['email'] == session.get('email'):
                        user['currency'] = currency
                        break
                save_users(users)
                session['currency'] = currency
                flash(f"Currency changed to {CURRENCIES[currency]['name']}", "success")
                log_action(session.get('email'), 'Currency Changed', f'Changed to {currency}')
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return jsonify({"success": True, "currency": currency})
            return redirect(url_for('profile'))
    
    return render_template('profile.html', user=current_user, currencies=CURRENCIES)

@app.route('/settings')
@login_required
def settings():
    users = load_users()
    user = next((u for u in users if u['email'] == session.get('email')), None)
    return render_template('settings.html', currencies=CURRENCIES, current_currency=user.get('currency', 'USD') if user else 'USD')

@app.route('/')
def index():
    if 'logged_in' in session:
        pass # The prompt says "If user is not logged in -> redirect to login page" from homepage explore button, but let's keep the landing page public
    return render_template('index.html')

@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html')

@app.route('/inventory')
@login_required
def inventory():
    subs = load_subscriptions(session.get('email'))
    for sub in subs:
        sub['unused_licenses'] = sub['total_licenses'] - sub['active_users']
    return render_template('inventory.html', subscriptions=subs)

@app.route('/subscriptions', methods=['GET', 'POST'])
@login_required
def subscriptions():
    edit_app = request.args.get('edit', None)
    subs = load_subscriptions(session.get('email'))
    edit_data = None
    
    if request.method == 'POST':
        app_name = request.form.get('app_name')
        old_app_name = request.form.get('old_app_name', app_name)
        
        new_sub = {
            "app_name": app_name,
            "plan_name": request.form.get('plan_name'),
            "price": float(request.form.get('price')),
            "billing_cycle": request.form.get('billing_cycle'),
            "total_licenses": int(request.form.get('total_licenses')),
            "active_users": int(request.form.get('active_users')),
            "department": request.form.get('department'),
            "start_date": request.form.get('start_date')
        }
        
        # Check if editing existing subscription
        if old_app_name and old_app_name != app_name:
            # Remove old subscription and add new one
            subs = [s for s in subs if s['app_name'] != old_app_name]
            subs.append(new_sub)
        elif any(s['app_name'] == app_name for s in subs):
            # Update existing subscription
            subs = [new_sub if s['app_name'] == app_name else s for s in subs]
        else:
            # Add new subscription
            subs.append(new_sub)
        
        save_subscriptions(subs, session.get('email'))
        flash("Subscription saved successfully!", "success")
        return redirect(url_for('dashboard'))
    
    # Load existing data if editing
    if edit_app:
        edit_data = next((s for s in subs if s['app_name'] == edit_app), None)
    
    return render_template('add_subscription.html', edit_data=edit_data, edit_app=edit_app)

@app.route('/recommendations')
@login_required
def recommendations():
    subs = load_subscriptions(session.get('email'))
    
    # Recommendations based on unused licenses
    unused_licenses_recs = []
    # Recommendations for apps to stop using (low usage)
    unused_apps_recs = []
    # Recommendations for downgrade opportunities
    downgrade_recs = []
    
    for sub in subs:
        total_cost = float(sub['price']) * float(sub['total_licenses'])
        active_users = float(sub['active_users'])
        total_licenses = float(sub['total_licenses'])
        
        # Unused licenses
        unused = int(total_licenses - active_users)
        if unused > 0:
            savings = unused * float(sub['price'])
            unused_licenses_recs.append({
                "app_name": sub['app_name'],
                "unused_licenses": unused,
                "monthly_savings": savings,
                "type": "unused_licenses",
                "priority": "medium",
                "message": f"Reduce seats from {int(total_licenses)} to {int(active_users)} to save ${savings:.2f}/month"
            })
        
        # Apps with very low usage (potential cancellation)
        if total_licenses > 0:
            usage_percentage = (active_users / total_licenses) * 100
            
            # If usage is below 20%, recommend cancellation
            if usage_percentage < 20 and total_licenses > 0:
                unused_apps_recs.append({
                    "app_name": sub['app_name'],
                    "usage_percentage": usage_percentage,
                    "active_users": int(active_users),
                    "total_licenses": int(total_licenses),
                    "monthly_cost": total_cost,
                    "annual_savings": total_cost * 12,
                    "type": "stop_using",
                    "priority": "high" if usage_percentage < 10 else "medium",
                    "message": f"Only {usage_percentage:.1f}% utilization - Consider canceling to save ${total_cost * 12:.2f}/year"
                })
            
            # Apps with moderate underutilization (downgrade opportunity)
            elif usage_percentage < 50 and unused > 0:
                downgrade_recs.append({
                    "app_name": sub['app_name'],
                    "usage_percentage": usage_percentage,
                    "current_cost": total_cost,
                    "potential_savings": unused * float(sub['price']),
                    "type": "downgrade",
                    "priority": "low",
                    "message": f"{usage_percentage:.1f}% utilization - Downgrade from {int(total_licenses)} to {int(active_users)} licenses"
                })
    
    # Sort by potential savings (highest first)
    unused_apps_recs.sort(key=lambda x: x['annual_savings'], reverse=True)
    unused_licenses_recs.sort(key=lambda x: x['monthly_savings'], reverse=True)
    downgrade_recs.sort(key=lambda x: x['potential_savings'], reverse=True)
    
    # Calculate total potential savings
    total_potential_savings = sum(r.get('annual_savings', 0) for r in unused_apps_recs) + \
                             sum(r.get('monthly_savings', 0) * 12 for r in unused_licenses_recs) + \
                             sum(r.get('potential_savings', 0) * 12 for r in downgrade_recs)
    
    return render_template('recommendations.html', 
                         unused_apps=unused_apps_recs,
                         unused_licenses=unused_licenses_recs,
                         downgrade_opportunities=downgrade_recs,
                         total_potential_savings=total_potential_savings)

@app.route('/departments')
@login_required
def departments():
    subs = load_subscriptions(session.get('email'))
    deps = {}
    for sub in subs:
        dep = sub['department']
        if dep not in deps:
            deps[dep] = {'tools': 0, 'total_licenses': 0, 'active_users': 0, 'total_cost': 0}
        deps[dep]['tools'] += 1
        deps[dep]['total_licenses'] += sub['total_licenses']
        deps[dep]['active_users'] += sub['active_users']
        deps[dep]['total_cost'] += sub['price'] * sub['total_licenses']
    return render_template('departments.html', departments=deps)

@app.route('/invoices')
@login_required
def invoices():
    subs = load_subscriptions(session.get('email'))
    total_monthly = 0
    invoices_data = []
    for sub in subs:
        monthly_cost = sub['price'] * sub['total_licenses']
        if sub['billing_cycle'].lower() == 'yearly':
            monthly_cost = monthly_cost / 12
        total_monthly += monthly_cost
        invoices_data.append({
            "app_name": sub['app_name'],
            "department": sub['department'],
            "billing_cycle": sub['billing_cycle'],
            "price": sub['price'],
            "monthly_cost": monthly_cost
        })
    return render_template('invoices.html', invoices=invoices_data, total_monthly=total_monthly)

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/features')
def features():
    return render_template('features.html')

@app.route('/team')
def team():
    return render_template('team.html')

@app.route('/contact', methods=['GET', 'POST'])
def contact():
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        message = request.form.get('message')
        with open(CONTACT_FILE, 'a', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([name, email, message])
        flash("Message sent successfully!", "success")
        return redirect(url_for('contact'))
    return render_template('contact.html')

# CSV Import Route (Auto-Discovery)
@app.route('/import-csv', methods=['GET', 'POST'])
@login_required
def import_csv():
    if request.method == 'POST':
        if 'file' not in request.files:
            flash("No file selected", "error")
            return redirect(url_for('import_csv'))
        
        file = request.files['file']
        if file.filename == '':
            flash("No file selected", "error")
            return redirect(url_for('import_csv'))
        
        try:
            stream = file.stream.read().decode('utf-8')
            csv_reader = csv.DictReader(stream.splitlines())
            subs = load_subscriptions(session.get('email'))
            
            count = 0
            for row in csv_reader:
                try:
                    # Handle price with any currency symbols, commas, and spaces
                    # Try multiple column name variations
                    price_str = row.get('price') or row.get('price_in_inr') or row.get('price_in_usd') or row.get('Price') or '0'
                    price_str = str(price_str).strip()
                    
                    # Remove common currency symbols: $, €, £, ¥, ₹, etc.
                    price_clean = re.sub(r'[$€£¥₹₨Rp฿₱RM]', '', price_str)
                    # Remove commas
                    price_clean = price_clean.replace(',', '').strip()
                    # Extract only the numeric part (handles cases with spaces)
                    price_match = re.search(r'[\d.]+', price_clean)
                    price = float(price_match.group()) if price_match else 0
                    
                    new_sub = {
                        "app_name": row.get('app_name', 'Unknown'),
                        "plan_name": row.get('plan_name', 'Standard'),
                        "price": price,
                        "billing_cycle": row.get('billing_cycle', 'monthly'),
                        "total_licenses": int(row.get('total_licenses', 1)),
                        "active_users": int(row.get('active_users', 0)),
                        "department": row.get('department', 'General'),
                        "start_date": row.get('start_date', datetime.now().strftime('%Y-%m-%d')),
                        "user_email": session.get('email')
                    }
                    subs.append(new_sub)
                    count += 1
                except Exception as e:
                    # Log the error but continue with next row
                    log_action(session.get('email'), 'CSV Import Error', f'Row error: {str(e)}')
                    continue
            
            save_subscriptions(subs, session.get('email'))
            log_action(session.get('email'), 'CSV Import', f'Imported {count} subscriptions')
            flash(f"Successfully imported {count} subscriptions!", "success")
            return redirect(url_for('inventory'))
        except Exception as e:
            flash(f"Error importing CSV: {str(e)}", "error")
            return redirect(url_for('import_csv'))
    
    return render_template('import_csv.html')

# Support Tickets Routes
@app.route('/support', methods=['GET', 'POST'])
@login_required
def support_tickets():
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        priority = request.form.get('priority', 'normal')
        
        tickets = load_support_tickets()
        new_ticket = {
            'id': str(uuid.uuid4()),
            'user_email': session.get('email'),
            'title': title,
            'description': description,
            'priority': priority,
            'status': 'open',
            'created_at': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat()
        }
        tickets.append(new_ticket)
        save_support_tickets(tickets)
        log_action(session.get('email'), 'Support Ticket Created', f'Ticket: {title}')
        send_support_ticket_notification(session.get('email'), new_ticket['id'], title, priority)
        flash("Support ticket created successfully!", "success")
        return redirect(url_for('support_tickets'))
    
    tickets = load_support_tickets()
    user_tickets = [t for t in tickets if t.get('user_email') == session.get('email')]
    return render_template('support.html', tickets=user_tickets)

# Subscription Approval Workflow
@app.route('/request-subscription', methods=['GET', 'POST'])
@login_required
def request_subscription():
    if request.method == 'POST':
        app_name = request.form.get('app_name')
        plan_name = request.form.get('plan_name')
        price = request.form.get('price')
        justification = request.form.get('justification')
        
        approvals = load_approvals()
        approval_req = {
            'id': str(uuid.uuid4()),
            'user_email': session.get('email'),
            'app_name': app_name,
            'plan_name': plan_name,
            'price': price,
            'justification': justification,
            'status': 'pending',
            'created_at': datetime.now().isoformat()
        }
        approvals.append(approval_req)
        save_approvals(approvals)
        log_action(session.get('email'), 'Approval Request', f'Requested: {app_name}')
        send_approval_request_notification(session.get('email'), app_name, price, justification)
        flash("Approval request submitted successfully!", "success")
        return redirect(url_for('inventory'))
    
    return render_template('request_subscription.html')

# API Keys Management
@app.route('/api-keys')
@login_required
def api_keys():
    users = load_users()
    user = next((u for u in users if u['email'] == session.get('email')), None)
    return render_template('api_keys.html', api_key=user.get('api_key') if user else None)

@app.route('/api/regenerate-key', methods=['POST'])
@login_required
def regenerate_api_key():
    new_key = generate_api_key(session.get('email'))
    log_action(session.get('email'), 'API Key Regenerated', 'New key generated')
    return jsonify({"success": True, "api_key": new_key})

# Audit Logs
@app.route('/audit-logs')
@login_required
def audit_logs():
    logs = load_audit_logs(session.get('email'))
    return render_template('audit_logs.html', logs=logs)

# Admin Approval Management
@app.route('/admin/approvals')
@login_required
def admin_approvals():
    # In a real app, you'd check for admin role here
    # For now, we'll use a simple check (first user is admin)
    users = load_users()
    user_email = session.get('email')
    user = next((u for u in users if u['email'] == user_email), None)
    
    # Simple admin check: hardcode or check user role
    if not user or user.get('role') != 'admin':
        flash("You don't have permission to access this page", "error")
        return redirect(url_for('dashboard'))
    
    approvals = load_approvals()
    
    # Separate by status
    pending = [a for a in approvals if a.get('status') == 'pending']
    approved = [a for a in approvals if a.get('status') == 'approved']
    rejected = [a for a in approvals if a.get('status') == 'rejected']
    
    return render_template('admin_approvals.html', 
                         pending=pending, 
                         approved=approved, 
                         rejected=rejected)

@app.route('/admin/approve/<approval_id>', methods=['POST'])
@login_required
def approve_request(approval_id):
    # Admin check
    users = load_users()
    user_email = session.get('email')
    user = next((u for u in users if u['email'] == user_email), None)
    
    if not user or user.get('role') != 'admin':
        return jsonify({"error": "Unauthorized"}), 403
    
    comment = request.form.get('comment', '')
    
    approvals = load_approvals()
    approval = next((a for a in approvals if a['id'] == approval_id), None)
    
    if not approval:
        return jsonify({"error": "Approval not found"}), 404
    
    approval['status'] = 'approved'
    approval['reviewed_at'] = datetime.now().isoformat()
    approval['reviewed_by'] = user_email
    approval['comment'] = comment
    
    save_approvals(approvals)
    
    # Send notification email
    send_approval_status_notification(
        approval['user_email'],
        approval['app_name'],
        'approved',
        comment
    )
    
    log_action(user_email, 'Approval Approved', f"{approval['app_name']} approved for {approval['user_email']}")
    
    return jsonify({"success": True, "message": "Approval granted and email sent"})

@app.route('/admin/reject/<approval_id>', methods=['POST'])
@login_required
def reject_request(approval_id):
    # Admin check
    users = load_users()
    user_email = session.get('email')
    user = next((u for u in users if u['email'] == user_email), None)
    
    if not user or user.get('role') != 'admin':
        return jsonify({"error": "Unauthorized"}), 403
    
    comment = request.form.get('comment', '')
    
    approvals = load_approvals()
    approval = next((a for a in approvals if a['id'] == approval_id), None)
    
    if not approval:
        return jsonify({"error": "Approval not found"}), 404
    
    approval['status'] = 'rejected'
    approval['reviewed_at'] = datetime.now().isoformat()
    approval['reviewed_by'] = user_email
    approval['comment'] = comment
    
    save_approvals(approvals)
    
    # Send notification email
    send_approval_status_notification(
        approval['user_email'],
        approval['app_name'],
        'rejected',
        comment
    )
    
    log_action(user_email, 'Approval Rejected', f"{approval['app_name']} rejected for {approval['user_email']}")
    
    return jsonify({"success": True, "message": "Request rejected and email sent"})

@app.route('/api/dashboard')
@login_required
def api_dashboard():
    period = request.args.get('period', 'year').lower()
    subs = load_subscriptions(session.get('email'))
    user_currency = session.get('currency', 'USD')
    
    from datetime import datetime, timedelta
    now = datetime.now()
    
    # Calculate date range based on period
    if period == 'month':
        start_date = now.replace(day=1)
    elif period == 'quarter':
        quarter_month = ((now.month - 1) // 3) * 3 + 1
        start_date = now.replace(month=quarter_month, day=1)
    else:  # year
        start_date = now.replace(month=1, day=1)
    
    # Filter subscriptions by start date
    filtered_subs = []
    for sub in subs:
        if sub.get('start_date'):
            try:
                sub_date = datetime.strptime(sub['start_date'], '%Y-%m-%d')
                if sub_date >= start_date:
                    filtered_subs.append(sub)
            except ValueError:
                filtered_subs.append(sub)
        else:
            filtered_subs.append(sub)
    
    total_spend = 0
    active_licenses = 0
    inactive_licenses = 0
    potential_savings = 0
    tools = len(filtered_subs)
    
    apps_data = {}
    department_usage = {}
    monthly_trend = {}
    
    for sub in filtered_subs:
        monthly_cost = sub['price'] * sub['total_licenses']
        if sub['billing_cycle'].lower() == 'yearly':
            monthly_cost = monthly_cost / 12
        
        # Convert to user's currency
        converted_cost = convert_currency(monthly_cost, 'USD', user_currency)
        
        total_spend += converted_cost
        active_licenses += sub['active_users']
        
        unused = sub['total_licenses'] - sub['active_users']
        inactive_licenses += unused
        converted_savings = convert_currency(unused * sub['price'], 'USD', user_currency)
        potential_savings += converted_savings
        
        apps_data[sub['app_name']] = apps_data.get(sub['app_name'], 0) + converted_cost
        
        dep = sub['department']
        department_usage[dep] = department_usage.get(dep, 0) + sub['total_licenses']
        
        if sub.get('start_date'):
            try:
                dt = datetime.strptime(sub['start_date'], '%Y-%m-%d')
                month_key = dt.strftime('%Y-%m')
                if dt >= start_date:
                    monthly_trend[month_key] = monthly_trend.get(month_key, 0) + converted_cost
            except ValueError:
                pass
                
    # Sort monthly trend
    sorted_months = sorted(monthly_trend.keys())
    monthly_spend_list = [{"month": m, "spend": round(monthly_trend[m], 2)} for m in sorted_months]
    
    apps_list = [{"app": k, "cost": round(v, 2)} for k, v in apps_data.items()]
    deps_list = [{"department": k, "licenses": v} for k, v in department_usage.items()]
    
    response = jsonify({
        "total_spend": round(total_spend, 2),
        "active_licenses": active_licenses,
        "inactive_licenses": inactive_licenses,
        "potential_savings": round(potential_savings, 2),
        "tools": tools,
        "currency": user_currency,
        "monthly_spend": monthly_spend_list,
        "apps": apps_list,
        "department_usage": deps_list
    })
    
    # Add cache-busting headers
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    
    return response

@app.route('/api/subscriptions/delete', methods=['POST'])
@login_required
def delete_subscription():
    data = request.get_json()
    app_name = data.get('app_name')
    
    if not app_name:
        return jsonify({"success": False, "message": "App name is required"}), 400
    
    subs = load_subscriptions(session.get('email'))
    filtered_subs = [sub for sub in subs if sub['app_name'] != app_name]
    
    if len(filtered_subs) == len(subs):
        return jsonify({"success": False, "message": "Subscription not found"}), 404
    
    save_subscriptions(filtered_subs, session.get('email'))
    return jsonify({"success": True, "message": "Subscription deleted successfully"})

@app.route('/api/subscriptions/bulk-delete', methods=['POST'])
@login_required
def bulk_delete_subscriptions():
    data = request.get_json()
    app_names = data.get('app_names', [])
    
    if not app_names:
        return jsonify({"success": False, "message": "At least one app name is required"}), 400
    
    subs = load_subscriptions(session.get('email'))
    filtered_subs = [sub for sub in subs if sub['app_name'] not in app_names]
    
    deleted_count = len(subs) - len(filtered_subs)
    
    if deleted_count == 0:
        return jsonify({"success": False, "message": "No subscriptions found to delete"}), 404
    
    save_subscriptions(filtered_subs, session.get('email'))
    log_action(session.get('email'), 'Bulk Delete Subscriptions', f'Deleted {deleted_count} subscription(s): {str(app_names)}')
    return jsonify({"success": True, "message": f"{deleted_count} subscription(s) deleted successfully", "deleted_count": deleted_count})

@app.route('/api/convert-currency', methods=['POST'])
@login_required
def api_convert_currency():
    """API endpoint for currency conversion"""
    data = request.get_json()
    amount = float(data.get('amount', 0))
    from_currency = data.get('from_currency', 'USD')
    to_currency = data.get('to_currency', 'USD')
    
    if from_currency not in CURRENCIES or to_currency not in CURRENCIES:
        return jsonify({"error": "Invalid currency"}), 400
    
    converted_amount = convert_currency(amount, from_currency, to_currency)
    return jsonify({
        "success": True,
        "original_amount": amount,
        "original_currency": from_currency,
        "converted_amount": round(converted_amount, 2),
        "target_currency": to_currency,
        "exchange_rate": CURRENCIES[to_currency]['rate'] / CURRENCIES[from_currency]['rate']
    })

@app.route('/api/currencies')
def api_currencies():
    """Get all available currencies and their exchange rates"""
    return jsonify(CURRENCIES)

if __name__ == '__main__':
    # Function to open Chrome after a short delay
    def open_chrome():
        import time
        time.sleep(1)  # Wait for Flask to start
        # Try to open in Chrome specifically
        chrome_paths = [
            'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
            'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
            '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',  # macOS
            'google-chrome',  # Linux
        ]
        
        chrome = None
        for path in chrome_paths:
            if os.path.exists(path):
                chrome = webbrowser.get(f'"{path}" %s')
                break
        
        if chrome:
            chrome.open('http://localhost:5000', new=1)
        else:
            # Fallback to default browser
            webbrowser.open('http://localhost:5000', new=1)
    
    # Start the browser in a separate thread
    browser_thread = threading.Thread(target=open_chrome, daemon=True)
    browser_thread.start()
    
    # Run Flask app
    app.run(debug=True, use_reloader=True)
