from flask import Flask
from flask import render_template
from pymongo import MongoClient
from flask_mail import Mail
from datetime import timedelta
import os

mail = Mail()

def create_app():
    app = Flask(__name__)

    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-change')
    app.config['MONGO_URI'] = os.environ.get('MONGO_URI', 'mongodb://mongo:27017/expense_tracker')

    # Email config (use MailHog/maildev in dev or real SMTP in prod)
    app.config['MAIL_SERVER'] = os.environ.get('MAIL_SERVER', 'mail')
    app.config['MAIL_PORT'] = int(os.environ.get('MAIL_PORT', '1025'))
    app.config['MAIL_USE_TLS'] = os.environ.get('MAIL_USE_TLS', 'false').lower() == 'true'
    app.config['MAIL_USERNAME'] = os.environ.get('MAIL_USERNAME')
    app.config['MAIL_PASSWORD'] = os.environ.get('MAIL_PASSWORD')
    app.config['MAIL_DEFAULT_SENDER'] = os.environ.get('MAIL_DEFAULT_SENDER', 'no-reply@example.com')

    # Session lifetime
    app.permanent_session_lifetime = timedelta(days=7)

    mail.init_app(app)

    mongo_client = MongoClient(app.config['MONGO_URI'])
    app.db = mongo_client.get_default_database()

    # Blueprints
    from .routes.auth import auth_bp
    from .routes.dashboard import dashboard_bp
    from .routes.uploads import uploads_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(uploads_bp)

    @app.route('/')
    def index():
        return render_template('index.html')

    return app
