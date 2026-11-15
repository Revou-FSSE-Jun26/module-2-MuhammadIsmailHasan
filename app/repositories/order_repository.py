from sqlalchemy.orm import selectinload

from app.models.orders import Order, OrderItem, OrderStatusHistory
from app.models.products import Product
from app.models.product_images import ProductImage
from app.extensions import db
from app.utils.timezone import now_wib
from app.validation import RESTOCK_STATUSES
from decimal import Decimal


class InsufficientStockError(Exception):
    pass


class OrderRepository:

    _detail_load = (
        selectinload(Order.items)
        .selectinload(OrderItem.product)
        .options(selectinload(Product.images), selectinload(Product.seller))
    )
    _history_load = selectinload(Order.status_history).selectinload(
        OrderStatusHistory.changed_by_user
    )
    _items_load = (
        selectinload(Order.items)
        .selectinload(OrderItem.product)
        .options(selectinload(Product.images), selectinload(Product.seller))
    )

    @staticmethod
    def get_all(user_id=None, seller_id=None, filters=None, sort_by='id', order='desc', page=1, limit=10):
        query = Order.query.options(OrderRepository._items_load)

        if user_id is not None:
            query = query.filter_by(user_id=user_id)

        if seller_id is not None:
            query = query.join(
                OrderItem, OrderItem.order_id == Order.id
            ).join(
                Product, OrderItem.product_id == Product.id
            ).filter(
                Product.seller_id == seller_id
            ).distinct()

        if filters:
            include_deleted = filters.get('include_deleted', False)
            if not include_deleted:
                query = query.filter(Order.is_active == True)

            if filters.get('status'):
                query = query.filter(Order.status == filters['status'])

        sort_columns = {
            'id': Order.id,
            'total_amount': Order.total_amount,
            'ordered_at': Order.ordered_at,
        }
        sort_column = sort_columns.get(sort_by, Order.id)

        if order == 'asc':
            query = query.order_by(sort_column.asc())
        else:
            query = query.order_by(sort_column.desc())

        return query.paginate(page=page, per_page=limit, error_out=False)

    @staticmethod
    def get_by_id(order_id, for_update=False):
        query = (
            Order.query
            .options(OrderRepository._detail_load, OrderRepository._history_load)
            .filter_by(id=order_id)
        )
        if for_update:
            query = query.with_for_update().populate_existing()
        return query.first()

    @staticmethod
    def get_active_by_id(order_id):
        return Order.query.filter_by(id=order_id, is_active=True).first()

    @staticmethod
    def _add(user_id, items_data, shipping=None):
        total_amount = sum(item['sub_total'] for item in items_data)

        order = Order(
            user_id=user_id,
            total_amount=total_amount,
            **(shipping or {}),
        )
        db.session.add(order)
        db.session.flush()

        db.session.add(OrderStatusHistory(
            order_id=order.id,
            from_status=None,
            to_status=order.status or 'waiting_for_payment',
            changed_by=user_id,
        ))

        for item_data in items_data:
            order_item = OrderItem(
                order_id=order.id,
                product_id=item_data['product_id'],
                unit_price=item_data['unit_price'],
                quantity=item_data['quantity'],
                sub_total=item_data['sub_total'],
            )
            db.session.add(order_item)
            OrderRepository._decrement_stock(
                item_data['product'], item_data['quantity']
            )

        return order

    @staticmethod
    def _decrement_stock(product, quantity):
        updated = (
            Product.query
            .filter(Product.id == product.id, Product.stock >= quantity)
            .update({Product.stock: Product.stock - quantity}, synchronize_session=False)
        )
        if updated == 0:
            db.session.refresh(product)
            raise InsufficientStockError(
                f"insufficient stock for product {product.name} "
                f"(available: {product.stock}, requested: {quantity})"
            )

    @staticmethod
    def restock_items(order):
        for item in order.items:
            Product.query.filter_by(id=item.product_id).update(
                {Product.stock: Product.stock + item.quantity},
                synchronize_session=False,
            )

    @staticmethod
    def create(user_id, items_data, shipping=None):
        try:
            order = OrderRepository._add(user_id, items_data, shipping)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise
        return order

    @staticmethod
    def create_many(user_id, groups, shipping=None):
        try:
            orders = [OrderRepository._add(user_id, items, shipping) for items in groups]
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise
        return orders

    @staticmethod
    def update_shipping(order, shipping):
        for field, value in shipping.items():
            setattr(order, field, value)
        db.session.commit()
        return order

    @staticmethod
    def update_status(order, new_status, updated_by=None, tracking_id=None, restock=False):
        previous_status = order.status
        order.status = new_status
        order.updated_by = updated_by
        db.session.add(OrderStatusHistory(
            order_id=order.id,
            from_status=previous_status,
            to_status=new_status,
            changed_by=updated_by,
            tracking_id=tracking_id,
        ))
        if tracking_id is not None:
            order.tracking_id = tracking_id

        if restock and previous_status not in RESTOCK_STATUSES:
            OrderRepository.restock_items(order)

        db.session.commit()
        return order

    @staticmethod
    def delete_order(order, updated_by=None):
        order.is_active = False
        order.updated_by = updated_by
        order.deleted_at = now_wib()
        
        db.session.commit()
        return order

    @staticmethod
    def get_product_by_id(product_id):
        return Product.query.filter_by(id=product_id, is_active=True).first()

    @staticmethod
    def order_has_seller_product(order_id, seller_id):
        exists = db.session.query(OrderItem.id).join(
            Product, OrderItem.product_id == Product.id
        ).filter(
            OrderItem.order_id == order_id,
            Product.seller_id == seller_id,
        ).first()

        return exists is not None
