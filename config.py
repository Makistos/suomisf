""" Configuration file. """
import os
from typing import Any, List, Mapping
# from dotenv import load_dotenv

basedir = os.path.abspath(os.path.dirname(__file__))
imagedir = os.path.join(basedir, 'app', 'static', 'images')

# For development only: anyone can read it in the public repo.
DEFAULT_SECRET_KEY = 'you-will-never-guess'


def require_secrets(settings: Mapping[str, Any]) -> None:
    """
    Stop a production start without the app's own secret keys. SECRET_KEY
    signs password-reset links and JWT_SECRET_TOKEN logins.

    Raises:
        RuntimeError: names the missing keys as they are written in .env.
    """
    missing: List[str] = []
    if settings.get('SECRET_KEY') in (None, '', DEFAULT_SECRET_KEY):
        missing.append('SECRET_KEY')
    if not settings.get('JWT_SECRET_KEY'):
        missing.append('JWT_SECRET_TOKEN')
    if missing:
        raise RuntimeError(
            f"Not starting in production: set {' and '.join(missing)} "
            'in .env. Use a long random value.')


class Config(object):
    """ Base configuration class. """
    SECRET_KEY = os.environ.get('SECRET_KEY') or DEFAULT_SECRET_KEY
    JWT_SECRET_KEY = os.environ.get('JWT_SECRET_TOKEN')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    LOG_TO_STDOUT = os.environ.get('LOG_TO_STDOUT')
    # SQLALCHEMY_RECORD_QUERIES = True
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    BOOKCOVER_DIR = '/static/images/books/'
    MAGAZINECOVER_DIR = '/static/images/magazines/'
    # Palaute pictures: next to the covers, random names (feedback.md)
    FEEDBACK_IMG_DIR = '/static/images/feedback/'
    PERSONIMG_DIR = '/static/images/people/'
    MAGAZINECOVER_IMG = '/static/images/magazines/'
    ENV = os.environ.get('FLASK_ENV') or 'debug'

    # Outbound email (password reset). MAIL_BACKEND 'log' writes the message
    # to the application log instead of sending, so the feature works before
    # an SMTP server is configured. Set MAIL_BACKEND=smtp once SMTP is ready.
    MAIL_BACKEND = os.environ.get('MAIL_BACKEND', 'log')
    MAIL_SERVER = os.environ.get('MAIL_SERVER', 'localhost')
    MAIL_PORT = int(os.environ.get('MAIL_PORT', '25'))
    MAIL_USE_TLS = os.environ.get('MAIL_USE_TLS', '') == 'true'
    MAIL_USERNAME = os.environ.get('MAIL_USERNAME') or None
    MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD') or None
    MAIL_FROM = os.environ.get('MAIL_FROM', 'noreply@sofistes.net')
    # Base URL of the frontend, used to build the reset link in the email.
    FRONTEND_URL = os.environ.get('FRONTEND_URL', 'http://localhost:3000')
    # Palaute: Discord webhook for new messages; empty = off (secret, .env)
    DISCORD_FEEDBACK_WEBHOOK = os.environ.get('DISCORD_FEEDBACK_WEBHOOK', '')
    # Palaute send limit per sender (S1); the E2E backend raises it, since
    # a test run sends many messages as the same Test User
    FEEDBACK_LIMIT_HOUR = int(os.environ.get('FEEDBACK_LIMIT_HOUR', '5'))
    FEEDBACK_LIMIT_DAY = int(os.environ.get('FEEDBACK_LIMIT_DAY', '20'))
    # How long a password-reset link stays valid (seconds).
    PASSWORD_RESET_MAX_AGE = int(
        os.environ.get('PASSWORD_RESET_MAX_AGE', '3600'))


class DevConfig(Config):  # pylint: disable=too-few-public-methods
    """ Development configuration class. """
    SECRET_KEY = os.environ.get('SECRET_KEY') or DEFAULT_SECRET_KEY
    JWT_SECRET_KEY = os.environ.get('JWT_SECRET_TOKEN')
    DEBUG = True
    SQLALCHEMY_ECHO = True
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'sqlite:///' + os.path.join(basedir, 'suomisf.db')
    BOOKCOVER_SAVELOC = os.path.join(imagedir, 'books', '')
    PERSONIMG_SAVELOC = os.path.join(imagedir, 'people', '')
    MAGAZINECOVER_SAVELOC = os.path.join(imagedir, 'magazines', '')
    FEEDBACK_IMG_SAVELOC = os.path.join(imagedir, 'feedback', '')


class ProdConfig(Config):  # pylint: disable=too-few-public-methods
    """ Production configuration class. """
    DEBUG = False
    SQLALCHEMY_ECHO = False
    SECRET_KEY = os.environ.get('SECRET_KEY') or DEFAULT_SECRET_KEY
    JWT_SECRET_KEY = os.environ.get('JWT_SECRET_TOKEN')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'sqlite://' + os.path.join(basedir, 'suomisf.db')
    BOOKCOVER_SAVELOC = '/home/mep/suomisf/app/static/images/books/'
    PERSONIMG_SAVELOC = '/home/mep/suomisf/app/static/images/people/'
    MAGAZINECOVER_SAVELOC = '/home/mep/suomisf/app/static/images/magazines/'
    FEEDBACK_IMG_SAVELOC = '/home/mep/suomisf/app/static/images/feedback/'


class StagingConfig(Config):  # pylint: disable=too-few-public-methods
    """ Staging configuration class. """
    SECRET_KEY = os.environ.get('SECRET_KEY') or DEFAULT_SECRET_KEY
    JWT_SECRET_KEY = os.environ.get('JWT_SECRET_TOKEN')
    DEBUG = True
    SQLALCHEMY_ECHO = True
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'sqlite://' + os.path.join(basedir, 'suomisf.db')
    BOOKCOVER_SAVELOC = os.path.join(imagedir, 'books', '')
    PERSONIMG_SAVELOC = os.path.join(imagedir, 'people', '')
    MAGAZINECOVER_SAVELOC = os.path.join(imagedir, 'magazines', '')
    FEEDBACK_IMG_SAVELOC = os.path.join(imagedir, 'feedback', '')


class TestingConfig(Config):  # pylint: disable=too-few-public-methods
    """ Testing configuration class. """
    SECRET_KEY = os.environ.get('SECRET_KEY') or DEFAULT_SECRET_KEY
    JWT_SECRET_KEY = os.environ.get('JWT_SECRET_TOKEN')
    DEBUG = True
    SQLALCHEMY_ECHO = True
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL_TEST') or \
        'sqlite://' + os.path.join(basedir, 'suomisf.db')
    BOOKCOVER_SAVELOC = os.path.join(imagedir, 'books', '')
    PERSONIMG_SAVELOC = os.path.join(imagedir, 'people', '')
    MAGAZINECOVER_SAVELOC = os.path.join(imagedir, 'magazines', '')
    FEEDBACK_IMG_SAVELOC = os.path.join(imagedir, 'feedback', '')
