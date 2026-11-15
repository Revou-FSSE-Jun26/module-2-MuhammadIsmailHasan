import pytest

from app.models.orders import Order
from app.models.products import Product
from app.repositories.order_repository import OrderRepository, InsufficientStockError


def _items(product, quantity):
    return [{
        'product': product,
        'product_id': product.id,
        'unit_price': product.price,
        'quantity': quantity,
        'sub_total': product.price * quantity,
    }]


class TestAtomicStock:

    def test_order_decrements_stock(self, db, seed_users, seed_products):
        product = seed_products[0]
        OrderRepository.create(seed_users['buyer'].id, _items(product, 3))

        db.session.refresh(product)
        assert product.stock == 7

    def test_insufficient_stock_rejected_without_side_effects(self, db, seed_users, seed_products):
        product = seed_products[0]

        with pytest.raises(InsufficientStockError):
            OrderRepository.create(seed_users['buyer'].id, _items(product, 11))

        db.session.refresh(product)
        assert product.stock == 10
        assert Order.query.count() == 0

    def test_create_many_rolls_back_all_groups_on_shortage(self, db, seed_users, seed_products):
        ok_product, short_product = seed_products[1], seed_products[0]
        groups = [_items(ok_product, 2), _items(short_product, 99)]

        with pytest.raises(InsufficientStockError):
            OrderRepository.create_many(seed_users['buyer'].id, groups)

        db.session.refresh(ok_product)
        assert ok_product.stock == 50
        assert Order.query.count() == 0


class TestRestockOnce:

    def test_repeated_cancel_restocks_only_once(self, db, seed_users, seed_products):
        product = seed_products[0]
        order = OrderRepository.create(seed_users['buyer'].id, _items(product, 2))
        db.session.refresh(product)
        assert product.stock == 8

        OrderRepository.update_status(order, 'cancelled', restock=True)
        db.session.refresh(product)
        assert product.stock == 10

        OrderRepository.update_status(order, 'cancelled', restock=True)
        db.session.refresh(product)
        assert product.stock == 10
