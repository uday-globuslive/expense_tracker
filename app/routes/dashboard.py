from flask import Blueprint, render_template, session, redirect, url_for, flash, current_app, request
from bson import ObjectId
from datetime import datetime

from .helpers import login_required, verification_required

dashboard_bp = Blueprint('dashboard', __name__, url_prefix='/dashboard')


@dashboard_bp.route('/overview')
@login_required
@verification_required
def overview():
    db = current_app.db
    user_id = ObjectId(session['user_id'])

    # Basic aggregates
    pipeline = [
        { '$match': { 'user_id': user_id } },
        { '$group': { '_id': '$statement_period', 'total': { '$sum': '$amount' }, 'count': { '$sum': 1 } } },
        { '$sort': { '_id': -1 } }
    ]
    monthly = list(db.transactions.aggregate(pipeline))

    recent = list(db.transactions.find({'user_id': user_id}).sort('date', -1).limit(20))

    cards = list(db.cards.find({'user_id': user_id}))

    return render_template('dashboard_overview.html', monthly=monthly, recent=recent, cards=cards)


@dashboard_bp.route('/transactions')
@login_required
@verification_required
def transactions():
    db = current_app.db
    user_id = ObjectId(session['user_id'])
    cursor = db.transactions.find({'user_id': user_id}).sort('date', -1)
    return render_template('transactions.html', transactions=list(cursor))


@dashboard_bp.route('/cards', methods=['GET', 'POST'])
@login_required
@verification_required
def cards():
    db = current_app.db
    user_id = ObjectId(session['user_id'])
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        last4 = request.form.get('last4', '').strip()
        issuer = request.form.get('issuer', '').strip()
        if name:
            db.cards.insert_one({
                'user_id': user_id,
                'name': name,
                'last4': last4,
                'issuer': issuer,
                'created_at': datetime.utcnow()
            })
            flash('Card added', 'success')
            return redirect(url_for('dashboard.cards'))
    cards = list(db.cards.find({'user_id': user_id}))
    return render_template('cards.html', cards=cards)
