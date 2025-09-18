from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
from bson import ObjectId
import secrets

from .. import mail
from flask_mail import Message
from flask import current_app

auth_bp = Blueprint('auth', __name__)

CODE_EXPIRY_MINUTES = 10


def _send_verification_email(email, code):
    msg = Message('Your Verification Code', recipients=[email])
    msg.body = f"Your verification code is: {code}\nIt expires in {CODE_EXPIRY_MINUTES} minutes."
    try:
        mail.send(msg)
    except Exception as e:
        current_app.logger.error(f"Failed to send email: {e}")


@auth_bp.route('/signup', methods=['GET', 'POST'])
def signup():
    db = current_app.db
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password')
        if not email or not password:
            flash('Email and password required', 'danger')
            return redirect(url_for('auth.signup'))
        existing = db.users.find_one({'email': email})
        if existing:
            flash('Email already registered', 'warning')
            return redirect(url_for('auth.signup'))
        user = {
            'email': email,
            'password_hash': generate_password_hash(password),
            'is_verified': False,
            'created_at': datetime.utcnow(),
            'last_login_at': None
        }
        result = db.users.insert_one(user)
        user_id = result.inserted_id

        code = f"{secrets.randbelow(10**6):06d}"
        db.verification_codes.insert_one({
            'user_id': user_id,
            'code': code,
            'purpose': 'email_confirm',
            'expires_at': datetime.utcnow() + timedelta(minutes=CODE_EXPIRY_MINUTES),
            'used': False,
            'created_at': datetime.utcnow()
        })
        _send_verification_email(email, code)
        session['user_id'] = str(user_id)
        flash('Account created. Enter the verification code sent to your email.', 'success')
        return redirect(url_for('auth.verify'))
    return render_template('signup.html')


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    db = current_app.db
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password')
        user = db.users.find_one({'email': email})
        if not user or not check_password_hash(user['password_hash'], password):
            flash('Invalid credentials', 'danger')
            return redirect(url_for('auth.login'))
        session['user_id'] = str(user['_id'])
        db.users.update_one({'_id': user['_id']}, {'$set': {'last_login_at': datetime.utcnow()}})
        if not user.get('is_verified'):
            flash('Please verify your email.', 'warning')
            return redirect(url_for('auth.verify'))
        flash('Logged in successfully', 'success')
        return redirect(url_for('dashboard.overview'))
    return render_template('login.html')


@auth_bp.route('/logout')
def logout():
    session.clear()
    flash('Logged out', 'info')
    return redirect(url_for('auth.login'))


@auth_bp.route('/verify', methods=['GET', 'POST'])
def verify():
    db = current_app.db
    user_id = session.get('user_id')
    if not user_id:
        flash('Login first', 'warning')
        return redirect(url_for('auth.login'))
    user = db.users.find_one({'_id': ObjectId(user_id)})
    if not user:
        flash('User not found', 'danger')
        return redirect(url_for('auth.signup'))
    if user.get('is_verified'):
        flash('Already verified', 'info')
        return redirect(url_for('dashboard.overview'))

    if request.method == 'POST':
        code = request.form.get('code', '').strip()
        record = db.verification_codes.find_one({
            'user_id': user['_id'], 'code': code, 'purpose': 'email_confirm', 'used': False
        })
        if not record:
            flash('Invalid code', 'danger')
            return redirect(url_for('auth.verify'))
        if record['expires_at'] < datetime.utcnow():
            flash('Code expired', 'danger')
            return redirect(url_for('auth.verify'))
        db.users.update_one({'_id': user['_id']}, {'$set': {'is_verified': True}})
        db.verification_codes.update_one({'_id': record['_id']}, {'$set': {'used': True}})
        flash('Email verified', 'success')
        return redirect(url_for('dashboard.overview'))

    return render_template('verify.html')


@auth_bp.route('/resend-code')
def resend_code():
    db = current_app.db
    user_id = session.get('user_id')
    if not user_id:
        flash('Login first', 'warning')
        return redirect(url_for('auth.login'))
    user = db.users.find_one({'_id': ObjectId(user_id)})
    if not user:
        flash('User not found', 'danger')
        return redirect(url_for('auth.signup'))
    if user.get('is_verified'):
        flash('Already verified', 'info')
        return redirect(url_for('dashboard.overview'))

    code = f"{secrets.randbelow(10**6):06d}"
    db.verification_codes.insert_one({
        'user_id': user['_id'],
        'code': code,
        'purpose': 'email_confirm',
        'expires_at': datetime.utcnow() + timedelta(minutes=CODE_EXPIRY_MINUTES),
        'used': False,
        'created_at': datetime.utcnow()
    })
    _send_verification_email(user['email'], code)
    flash('New code sent', 'success')
    return redirect(url_for('auth.verify'))
