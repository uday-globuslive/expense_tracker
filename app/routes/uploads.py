from flask import Blueprint, render_template, request, redirect, url_for, flash, session, current_app
from bson import ObjectId
import csv
import io
import re
from datetime import datetime
from .helpers import login_required, verification_required
from PyPDF2 import PdfReader

uploads_bp = Blueprint('uploads', __name__, url_prefix='/upload')

# Simple date + amount detection regex patterns for PDF lines
PDF_DATE_PATTERNS = [
    re.compile(r'(\d{2}/\d{2}/\d{4})'),
    re.compile(r'(\d{2}-\d{2}-\d{4})'),
    re.compile(r'(\d{4}-\d{2}-\d{2})')
]
PDF_AMOUNT_PATTERN = re.compile(r'(-?\$?\d{1,3}(?:,\d{3})*(?:\.\d{2})?)')


@uploads_bp.route('/', methods=['GET', 'POST'])
@login_required
@verification_required
def upload_statement():
    db = current_app.db
    user_id = ObjectId(session['user_id'])

    if request.method == 'POST':
        file = request.files.get('file')
        pdf_password = request.form.get('pdf_password', '').strip()
        card_name = request.form.get('card_name', '').strip()
        existing_card_id = request.form.get('existing_card_id')
        statement_period = request.form.get('statement_period', '').strip()

        if not file or file.filename == '':
            flash('No file selected', 'danger')
            return redirect(url_for('uploads.upload_statement'))

        filename_lower = file.filename.lower()

        if filename_lower.endswith('.pdf'):
            # Handle password-protected PDF decryption + basic heuristic parsing
            file_bytes = file.read()
            pdf_stream = io.BytesIO(file_bytes)
            try:
                reader = PdfReader(pdf_stream)
                if reader.is_encrypted:
                    if not pdf_password:
                        flash('PDF is password protected. Provide password.', 'danger')
                        return redirect(url_for('uploads.upload_statement'))
                    if not reader.decrypt(pdf_password):
                        flash('Incorrect PDF password', 'danger')
                        return redirect(url_for('uploads.upload_statement'))
                text_content = []
                for page in reader.pages[:30]:  # up to first 30 pages
                    try:
                        text_content.append(page.extract_text() or '')
                    except Exception:
                        continue
                combined_text = '\n'.join(text_content)

                # Card resolution
                card_id = None
                if existing_card_id:
                    card = db.cards.find_one({'_id': ObjectId(existing_card_id), 'user_id': user_id})
                    if card:
                        card_id = card['_id']
                if not card_id:
                    if not card_name:
                        flash('Provide card name for new PDF statement', 'danger')
                        return redirect(url_for('uploads.upload_statement'))
                    card_id = db.cards.insert_one({
                        'user_id': user_id,
                        'name': card_name,
                        'last4': '',
                        'issuer': '',
                        'created_at': datetime.utcnow()
                    }).inserted_id

                period = statement_period or datetime.utcnow().strftime('%Y-%m')

                db.raw_statements.insert_one({
                    'user_id': user_id,
                    'card_id': card_id,
                    'statement_period': period,
                    'filename': file.filename,
                    'mime_type': 'application/pdf',
                    'decrypted_text': combined_text,
                    'created_at': datetime.utcnow()
                })

                # Heuristic line parsing
                transactions = []
                for raw_line in combined_text.splitlines():
                    line = raw_line.strip()
                    if not line:
                        continue
                    date_found = None
                    for pat in PDF_DATE_PATTERNS:
                        m = pat.search(line)
                        if m:
                            date_found = m.group(1)
                            break
                    if not date_found:
                        continue
                    # Attempt amount at end
                    amt_match = None
                    tail_amt = PDF_AMOUNT_PATTERN.findall(line)
                    if tail_amt:
                        amt_match = tail_amt[-1]
                    if not amt_match:
                        continue
                    # Normalize amount
                    amt_clean = amt_match.replace('$', '').replace(',', '')
                    try:
                        amount_val = float(amt_clean)
                    except ValueError:
                        continue
                    # Extract description between date and amount
                    desc_part = line
                    if date_found in desc_part:
                        desc_part = desc_part.split(date_found, 1)[-1]
                    if amt_match in desc_part:
                        desc_part = desc_part.rsplit(amt_match, 1)[0]
                    description = desc_part.strip(' -:\t')[:255]

                    # Parse date with multiple formats
                    parsed_date = None
                    for fmt in ('%d/%m/%Y', '%m/%d/%Y', '%Y-%m-%d', '%d-%m-%Y'):
                        try:
                            parsed_date = datetime.strptime(date_found, fmt)
                            break
                        except Exception:
                            continue
                    if not parsed_date:
                        continue

                    transactions.append({
                        'user_id': user_id,
                        'card_id': card_id,
                        'date': parsed_date,
                        'description': description,
                        'category': None,
                        'amount': amount_val,
                        'currency': 'USD',
                        'raw_line': raw_line,
                        'statement_period': period,
                        'created_at': datetime.utcnow()
                    })
                    if len(transactions) >= 500:
                        db.transactions.insert_many(transactions)
                        transactions = []
                if transactions:
                    db.transactions.insert_many(transactions)

                flash(f'PDF processed: {len(transactions)} transactions extracted (heuristic).', 'success')
                return redirect(url_for('dashboard.transactions'))
            except Exception as e:
                current_app.logger.error(f'PDF processing failed: {e}')
                flash('Failed to process PDF', 'danger')
                return redirect(url_for('uploads.upload_statement'))

        if not filename_lower.endswith('.csv'):
            flash('Only CSV (parsed) or PDF (decrypted storage) supported currently', 'warning')
            return redirect(url_for('uploads.upload_statement'))

        # Existing CSV flow
        if existing_card_id:
            card = db.cards.find_one({'_id': ObjectId(existing_card_id), 'user_id': user_id})
            if not card:
                flash('Card not found', 'danger')
                return redirect(url_for('uploads.upload_statement'))
            card_id = card['_id']
        else:
            if not card_name:
                flash('Provide card name', 'danger')
                return redirect(url_for('uploads.upload_statement'))
            card_id = db.cards.insert_one({
                'user_id': user_id,
                'name': card_name,
                'last4': '',
                'issuer': '',
                'created_at': datetime.utcnow()
            }).inserted_id

        raw = file.read().decode('utf-8', errors='ignore')
        fp = io.StringIO(raw)
        sample = raw[:2048]
        try:
            dialect = csv.Sniffer().sniff(sample)
        except Exception:
            dialect = csv.excel
        fp.seek(0)
        reader = csv.reader(fp, dialect)
        headers = next(reader, [])

        # Try to auto-map columns
        header_map = {h.lower(): idx for idx, h in enumerate(headers)}
        # Basic heuristic
        def find_col(possible):
            for p in possible:
                for k, v in header_map.items():
                    if p in k:
                        return v
            return None

        date_idx = find_col(['date'])
        desc_idx = find_col(['description', 'narration', 'details'])
        amount_idx = find_col(['amount', 'amt', 'value'])
        cat_idx = find_col(['category'])

        rows = []
        added = 0
        for row in reader:
            try:
                date_str = row[date_idx] if date_idx is not None else None
                description = row[desc_idx] if desc_idx is not None else ''
                amount_raw = row[amount_idx] if amount_idx is not None else '0'
                category = row[cat_idx] if cat_idx is not None else None
                # Parse date
                parsed_date = None
                for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%m/%d/%Y', '%d-%b-%Y'):
                    try:
                        parsed_date = datetime.strptime(date_str, fmt)
                        break
                    except Exception:
                        continue
                if not parsed_date:
                    continue
                # Parse amount - remove commas and currency symbols
                cleaned = amount_raw.replace(',', '').replace('$', '')
                amount = float(cleaned)
                doc = {
                    'user_id': user_id,
                    'card_id': card_id,
                    'date': parsed_date,
                    'description': description,
                    'category': category,
                    'amount': amount,
                    'currency': 'USD',
                    'raw_line': row,
                    'statement_period': statement_period or f"{parsed_date.year}-{parsed_date.month:02d}",
                    'created_at': datetime.utcnow()
                }
                rows.append(doc)
                if len(rows) >= 500:
                    db.transactions.insert_many(rows)
                    added += len(rows)
                    rows = []
            except Exception:
                continue
        if rows:
            db.transactions.insert_many(rows)
            added += len(rows)

        flash(f'Uploaded {added} transactions', 'success')
        return redirect(url_for('dashboard.transactions'))

    cards = list(db.cards.find({'user_id': user_id}))
    return render_template('upload.html', cards=cards)
