import pytest

from app import create_app
from config.base import DEFAULT_JWT_SECRET_KEY
from config.production import ProductionConfig


@pytest.fixture
def prod_env(monkeypatch):
    monkeypatch.setenv('JWT_SECRET_KEY', 'a-real-production-secret')
    monkeypatch.setenv('MIDTRANS_SERVER_KEY', 'SB-Mid-server-real')
    return monkeypatch


class TestProductionConfigValidate:

    def test_passes_when_secrets_set(self, prod_env):
        ProductionConfig.validate()

    def test_rejects_unset_jwt_secret(self, prod_env):
        prod_env.delenv('JWT_SECRET_KEY')
        with pytest.raises(RuntimeError, match='JWT_SECRET_KEY'):
            ProductionConfig.validate()

    def test_rejects_default_jwt_secret(self, prod_env):
        prod_env.setenv('JWT_SECRET_KEY', DEFAULT_JWT_SECRET_KEY)
        with pytest.raises(RuntimeError, match='JWT_SECRET_KEY'):
            ProductionConfig.validate()

    def test_rejects_empty_midtrans_server_key(self, prod_env):
        prod_env.setenv('MIDTRANS_SERVER_KEY', '')
        with pytest.raises(RuntimeError, match='MIDTRANS_SERVER_KEY'):
            ProductionConfig.validate()

    def test_create_app_production_fails_fast(self, prod_env):
        prod_env.delenv('JWT_SECRET_KEY')
        with pytest.raises(RuntimeError, match='JWT_SECRET_KEY'):
            create_app('production')
