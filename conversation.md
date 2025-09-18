# Conversation / Design Notes

This file stores architectural & feature decisions so future modifications can reference earlier context.

## Initial Requirements (2025-09-19)
1. Flask web app.
2. User signup/login using email.
   - Email confirmation flow with verification code.
3. Upload monthly credit card statements (multiple cards) -> parse & normalize transactions.
4. Show combined transactions list (date-wise merged) and per-card breakdown & summaries.
5. Data storage: MongoDB.
6. Docker + docker-compose including MongoDB container.
7. Future extensibility expected.

## High-Level Architecture
- app/
  - __init__.py : create_app factory, init extensions.
  - config.py : configuration classes (Dev/Prod, secrets via env vars).
  - models/: ODM (using PyMongo lightweight wrappers) for User, VerificationCode, Transaction, Card.
  - routes/: auth.py, dashboard.py, uploads.py, api.py.
  - services/: email_service.py, parsing_service.py, aggregation_service.py, auth_service.py.
  - utils/: security.py (hashing), parsing helpers, decorators (login_required, email_verified_required).
  - templates/: Jinja2 templates.
  - static/: css/js.

## Data Model (Initial Draft)
User {
  _id (ObjectId),
  email (unique, lowercase),
  password_hash,
  is_verified (bool),
  created_at,
  last_login_at
}
VerificationCode {
  _id, user_id, code (6 digits), purpose ("email_confirm"), expires_at, used (bool), created_at
}
Card {
  _id, user_id, name (e.g., "Chase Sapphire"), last4, issuer, created_at
}
Transaction {
  _id, user_id, card_id, date (datetime), description, category, amount (float, positive for charge, negative for refund), currency, raw_line, statement_period (e.g., 2025-09), created_at
}

## Parsing Strategy
- Accept CSV, PDF (future), XLSX (future). For now implement CSV.
- User selects card name or enters new one when uploading.
- CSV dialect auto-detected (python csv Sniffer).
- Basic column mapping: date, description, amount, category (optional), currency (default USD).
- Provide sample mapping UI (future improvement).

## Email Flow
- On signup create user (is_verified False), generate 6-digit code stored hashed (or plain short-term) with 10 min expiry; send email containing code.
- User enters code at /verify.

## Security
- Passwords hashed with werkzeug.security (generate_password_hash / check_password_hash) using pbkdf2:sha256.
- Verification codes random digits (not sequential) using secrets.randbelow.

## Future Ideas (Not Implemented Yet)
- Budget categories & analytics (monthly totals per category).
- Tagging & search.
- Statement closing date detection.
- Multi-factor auth.
- OAuth login.

## Docker
- Separate containers: web (Flask + Gunicorn) & mongo.
- Use environment variables for secrets: MONGO_URI, MAIL_SERVER, MAIL_PORT, MAIL_USERNAME, MAIL_PASSWORD, SECRET_KEY.

## Open Questions
- PDF parsing library choice (e.g., pdfplumber) deferred.
- Rate limiting for verification codes (not yet implemented).

## Change Log
- 2025-09-19: Initial scaffold & design notes created.
- 2025-09-19: Added requirement to support password-protected PDF credit card statements; app should accept a PDF + password, decrypt it server-side, store decrypted content (not re-saving password) and parse (PDF parsing still deferred; only decryption & storage placeholder initially).
