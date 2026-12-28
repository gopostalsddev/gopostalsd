"""Store-priced products (price per size) and exact item-to-product identity."""

from decimal import Decimal
from unittest.mock import Mock, patch

import pytest

from server.config import database as db
from server.controllers.print_product_controller import PrintProductController
from server.models.order import Order, OrderItem, OrderStatus, PaymentStatus
from server.models.print_product import (
    PrintProduct, PrintProductCategory, PrintProductSize, Vendor,
)
from server.models.pricing import Cart, CartItem
from server.services.cart_service import CartService
from server.services.fulfillment_service import FulfillmentService
from server.services.product_identity import (
    REASON_AMBIGUOUS, REASON_MISSING, REASON_UNKNOWN, resolve_item_product,
)


def _base():
    category = PrintProductCategory.query.first()
    if category is None:
        category = PrintProductCategory(name='Cards')
        db.session.add(category)
    vendor = Vendor.query.filter_by(name='Sinalite').first()
    if vendor is None:
        vendor = Vendor(name='Sinalite')
        db.session.add(vendor)
    db.session.flush()
    return category, vendor


def _sinalite_product(sku, vendor_product_id, product_id=None):
    category, vendor = _base()
    product = PrintProduct(
        id=product_id, name=f'Product {sku}', sku=sku, category_id=category.id, type_id=0,
        vendor_id=vendor.id, vendor_product_id=vendor_product_id,
    )
    db.session.add(product)
    db.session.commit()
    return product


def _store_product(sku='STORE-1', sizes=(('Small', '10.00'), ('Large', '25.50'))):
    category, vendor = _base()
    product = PrintProduct(
        name=f'Store {sku}', sku=sku, category_id=category.id, type_id=0,
        vendor_id=vendor.id, pricing_source='store',
    )
    db.session.add(product)
    db.session.flush()
    for order, (name, price) in enumerate(sizes):
        product.sizes.append(PrintProductSize(name=name, price=Decimal(price), sort_order=order))
    db.session.commit()
    return product


def _order(number='GP-IDENT-1'):
    order = Order(
        order_number=number, customer_email='b@example.test', customer_first_name='T',
        customer_last_name='B', status=OrderStatus.PROCESSING, subtotal=Decimal('10.00'),
        shipping_cost=Decimal('5.00'), tax_amount=Decimal('0.00'), total_amount=Decimal('15.00'),
        currency='USD', shipping_address={'street': '1 Main', 'country': 'US'},
        billing_address={'country': 'US'}, payment_status=PaymentStatus.COMPLETED,
    )
    db.session.add(order)
    db.session.flush()
    return order


def _item(order, product_id=None, print_product_id=None, options=None):
    db.session.add(OrderItem(
        order_id=order.id, product_id=product_id, print_product_id=print_product_id,
        product_name='Item', quantity=1, selected_options=options or [], option_key='k',
        unit_price=Decimal('10.00'), total_price=Decimal('10.00'),
    ))
    db.session.commit()


# --- identity resolution -------------------------------------------------------------

def test_new_rows_resolve_by_internal_id_even_when_vendor_ids_collide(app):
    with app.app_context():
        # Internal product 2 is BOPP labels (vendor 7028); a different product has vendor id 2.
        labels = _sinalite_product('LABELS', '7028', product_id=2)
        _sinalite_product('CARDS', '2', product_id=3)

        product, reason = resolve_item_product(labels.id, 7028)

        assert reason is None
        assert product.id == labels.id


def test_legacy_row_resolves_when_only_the_vendor_id_matches(app):
    with app.app_context():
        labels = _sinalite_product('LABELS', '7028', product_id=2)

        product, _ = resolve_item_product(None, 7028)

        assert product.id == labels.id


def test_legacy_row_refuses_when_vendor_id_and_internal_id_name_different_products(app):
    with app.app_context():
        _sinalite_product('LABELS', '7028', product_id=2)
        _sinalite_product('CARDS', '2', product_id=3)

        product, reason = resolve_item_product(None, 2)

        assert product is None
        assert reason == REASON_AMBIGUOUS


def test_legacy_row_refuses_a_shared_vendor_id(app):
    with app.app_context():
        _sinalite_product('A', '122')
        _sinalite_product('B', '122')

        assert resolve_item_product(None, 122) == (None, REASON_AMBIGUOUS)


def test_unknown_and_missing_rows_are_reported_not_guessed(app):
    with app.app_context():
        _sinalite_product('A', '122')

        assert resolve_item_product(None, 999) == (None, REASON_UNKNOWN)
        assert resolve_item_product(None, None) == (None, REASON_UNKNOWN)
        assert resolve_item_product(9999, None) == (None, REASON_MISSING)


def test_store_products_are_never_legacy_matches(app):
    with app.app_context():
        store = _store_product()

        assert resolve_item_product(None, store.id) == (None, REASON_UNKNOWN)


# --- cart ---------------------------------------------------------------------------

def _cart_service():
    pricing = Mock()
    pricing.calculate_product_price.return_value = {'price': 12.5, 'packageInfo': {}}
    return CartService(pricing, Mock())


def test_sinalite_cart_items_record_the_internal_product_id(app):
    with app.app_context():
        labels = _sinalite_product('LABELS', '7028', product_id=2)
        _sinalite_product('CARDS', '2', product_id=3)

        result = _cart_service().add_item_to_cart('s1', 7028, [11, 12], 1)

        assert result['success'] is True
        item = CartItem.query.one()
        assert item.product_id == 7028
        assert item.print_product_id == labels.id


def test_store_item_is_priced_from_the_size_row(app):
    with app.app_context():
        product = _store_product()
        large = next(s for s in product.sizes if s.name == 'Large')

        result = _cart_service().add_store_item_to_cart('s1', product.id, large.id, 3)

        assert result['success'] is True
        item = CartItem.query.one()
        assert item.product_id is None
        assert item.print_product_id == product.id
        assert item.unit_price == Decimal('25.50')
        assert item.total_price == Decimal('76.50')
        assert item.package_info['size_name'] == 'Large'


def test_store_item_merges_the_same_size_and_keeps_sizes_apart(app):
    with app.app_context():
        product = _store_product()
        small, large = product.sizes
        service = _cart_service()

        service.add_store_item_to_cart('s1', product.id, small.id, 1)
        service.add_store_item_to_cart('s1', product.id, small.id, 2)
        service.add_store_item_to_cart('s1', product.id, large.id, 1)

        rows = {(i.package_info['size_name']): i.quantity for i in CartItem.query.all()}
        assert rows == {'Small': 3, 'Large': 1}


@pytest.mark.parametrize('quantity', [0, -1])
def test_store_item_rejects_non_positive_quantity(app, quantity):
    with app.app_context():
        product = _store_product()

        result = _cart_service().add_store_item_to_cart('s1', product.id, product.sizes[0].id, quantity)

        assert result['success'] is False
        assert CartItem.query.count() == 0


def test_store_item_rejects_another_products_size_and_sinalite_products(app):
    with app.app_context():
        first, second = _store_product('S1'), _store_product('S2')
        sinalite = _sinalite_product('X', '500')
        service = _cart_service()

        wrong_size = service.add_store_item_to_cart('s1', first.id, second.sizes[0].id, 1)
        not_store = service.add_store_item_to_cart('s1', sinalite.id, first.sizes[0].id, 1)
        no_size = service.add_store_item_to_cart('s1', first.id, 999999, 1)

        assert not wrong_size['success'] and not not_store['success'] and not no_size['success']
        assert CartItem.query.count() == 0


# --- fulfillment --------------------------------------------------------------------

def _forward(order):
    adapter = Mock()
    adapter.place_order.return_value = {'success': True, 'sinalite_order_id': 555, 'error': None}
    with patch('server.services.fulfillment_service.current_app') as flask_app:
        flask_app.extensions = {'sinalite': adapter}
        ok = FulfillmentService().forward_to_sinalite(order)
    return ok, adapter


def test_forwarded_payload_uses_the_vendor_id_of_the_exact_product(app):
    with app.app_context():
        labels = _sinalite_product('LABELS', '7028', product_id=2)
        _sinalite_product('CARDS', '2', product_id=3)
        order = _order()
        _item(order, product_id=7028, print_product_id=labels.id)

        ok, adapter = _forward(order)

        assert ok is True
        (payload,), _ = adapter.place_order.call_args
        assert [i['productId'] for i in payload['items']] == [7028]
        assert order.sinalite_order_id == 555


def test_store_only_order_is_not_sent_to_sinalite(app):
    with app.app_context():
        store = _store_product()
        order = _order()
        _item(order, print_product_id=store.id)

        ok, adapter = _forward(order)

        assert ok is True
        adapter.place_order.assert_not_called()
        assert order.sinalite_order_id is None


def test_mixed_order_sends_only_the_sinalite_items(app):
    with app.app_context():
        labels = _sinalite_product('LABELS', '7028')
        store = _store_product()
        order = _order()
        _item(order, product_id=7028, print_product_id=labels.id)
        _item(order, print_product_id=store.id)

        ok, adapter = _forward(order)

        assert ok is True
        (payload,), _ = adapter.place_order.call_args
        assert [i['productId'] for i in payload['items']] == [7028]


def test_ambiguous_legacy_item_blocks_the_whole_order(app):
    with app.app_context():
        _sinalite_product('LABELS', '7028', product_id=2)
        cards = _sinalite_product('CARDS', '2', product_id=3)
        order = _order()
        _item(order, product_id=2)  # legacy: vendor 2 (cards) or internal 2 (labels)?
        _item(order, product_id=2, print_product_id=cards.id)

        ok, adapter = _forward(order)

        assert ok is False
        adapter.place_order.assert_not_called()
        assert order.sinalite_order_id is None


# --- admin creation and size editing ------------------------------------------------

def _store_payload(**overrides):
    category, _vendor = _base()
    db.session.commit()
    payload = {
        'name': 'Canvas Print', 'sku': 'CANVAS-1', 'category_id': category.id,
        'pricing_source': 'store',
        'sizes': [{'name': '8x10', 'price': '19.99'}, {'name': '16x20', 'price': 45}],
    }
    payload.update(overrides)
    return payload


def test_admin_creates_a_store_product_with_sizes_and_no_vendor(app):
    with app.app_context():
        result = PrintProductController.create_manual_product(_store_payload())

        assert result.status is True, result.error
        assert result.data['pricing_source'] == 'store'
        assert result.data['vendor_product_id'] is None
        assert [(s['name'], s['price']) for s in result.data['sizes']] == [('8x10', 19.99), ('16x20', 45.0)]
        assert Vendor.query.filter_by(name='In-house').count() == 1


@pytest.mark.parametrize('sizes', [
    None, [], 'big',
    [{'name': '', 'price': 5}],
    [{'name': 'A', 'price': 0}],
    [{'name': 'A', 'price': -3}],
    [{'name': 'A', 'price': 'free'}],
    [{'name': 'A', 'price': 'NaN'}],
    [{'name': 'A', 'price': True}],
    [{'name': 'A', 'price': 100000}],
    [{'name': 'A', 'price': 5}, {'name': 'a', 'price': 6}],
])
def test_admin_store_product_rejects_bad_sizes(app, sizes):
    with app.app_context():
        result = PrintProductController.create_manual_product(_store_payload(sizes=sizes))

        assert result.status is False
        assert PrintProduct.query.count() == 0


def test_admin_store_product_cannot_carry_a_vendor_product_id(app):
    with app.app_context():
        result = PrintProductController.create_manual_product(_store_payload(vendor_product_id='7028'))

        assert result.status is False


def test_admin_edits_sizes_in_place_by_id(app):
    with app.app_context():
        product = _store_product()
        small, large = product.sizes

        result = PrintProductController.update_product_sizes(product.id, [
            {'id': small.id, 'name': 'Small', 'price': '12.00'},
            {'name': 'Medium', 'price': '18.00'},
        ])

        assert result.status is True, result.error
        by_name = {s['name']: s for s in result.data['sizes']}
        assert set(by_name) == {'Small', 'Medium'}
        assert by_name['Small']['id'] == small.id and by_name['Small']['price'] == 12.0
        # (SQLite reuses freed row ids, so check by name, not by the removed id.)
        assert PrintProductSize.query.filter_by(product_id=product.id, name='Large').count() == 0


def test_admin_cannot_edit_sizes_of_a_sinalite_product_or_foreign_size_ids(app):
    with app.app_context():
        sinalite = _sinalite_product('X', '500')
        mine, other = _store_product('S1'), _store_product('S2')

        not_store = PrintProductController.update_product_sizes(sinalite.id, [{'name': 'A', 'price': 5}])
        foreign = PrintProductController.update_product_sizes(
            mine.id, [{'id': other.sizes[0].id, 'name': 'A', 'price': 5}])

        assert not_store.status is False
        assert foreign.status is False
        assert [s.name for s in PrintProduct.query.get(mine.id).sizes] == ['Small', 'Large']
