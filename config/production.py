"""
Production configuration.

Debug off, no SQL echo, shorter token lifetime.
API docs are served by flask-smorest.
"""

import os
from datetime import timedelta
from config.base import BaseConfig, DEFAULT_JWT_SECRET_KEY


class ProductionConfig(BaseConfig):
    DEBUG = False
    SQLALCHEMY_ECHO = False
    LOG_LEVEL = 'INFO'

    # Stricter token expiration in production
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=int(os.getenv('JWT_ACCESS_TOKEN_EXPIRES', '15')))
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=int(os.getenv('JWT_REFRESH_TOKEN_EXPIRES', '7')))

    @staticmethod
    def validate():
        problems = []
        jwt_secret = os.getenv('JWT_SECRET_KEY', '')
        if not jwt_secret or jwt_secret == DEFAULT_JWT_SECRET_KEY:
            problems.append('JWT_SECRET_KEY must be set to a non-default value')
        if not os.getenv('MIDTRANS_SERVER_KEY', ''):
            problems.append('MIDTRANS_SERVER_KEY must be set')
        if problems:
            raise RuntimeError(
                'invalid production configuration: ' + '; '.join(problems)
            )
