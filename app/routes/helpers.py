from functools import wraps
from flask import session, redirect, url_for, flash, current_app
from bson import ObjectId

def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            flash('Login required', 'warning')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return wrapper


def verification_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            flash('Login required', 'warning')
            return redirect(url_for('auth.login'))
        user = current_app.db.users.find_one({'_id': ObjectId(session['user_id'])})
        if not user:
            flash('User missing', 'danger')
            return redirect(url_for('auth.login'))
        if not user.get('is_verified'):
            flash('Verify your email', 'warning')
            return redirect(url_for('auth.verify'))
        return f(*args, **kwargs)
    return wrapper
