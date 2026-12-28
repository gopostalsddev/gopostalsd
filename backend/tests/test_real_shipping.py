"""Real shipping: Sinalite quotes for Sinalite items, flat rate for store items,
re-quoted by the server at order time. No guessed price is ever used."""

from decimal import Decimal
from unittest.mock import Mock

import pytest

from server.config import database as db
from server.models.order import Order
from server.models.pricing import Cart, CartItem, StoreCode
from server.models.print_product import (
    PrintProduct, PrintProductCategory, PrintProductSize, Vendor,
)
from server.services.order_service import OrderService
from server.services.shipping_quote_service import (
    MSG_ADDRESS, MSG_ITEM, MSG_UNAVAILABLE, option_id, quote_cart_shipping,
)

ADDRESS = {"street": "1 Main St", "city": "Sioux Falls", "state": "SD",
           "zip_code": "57104", "country": "US"}
CUSTOMER = {"email": "buyer@example.test", "first_name": "Test", "last_name": "Buyer"}

QUOTES = [
    {'carrier_name': 'UPS', 'method_name': 'UPS Saver', 'price': 26.58, 'shipping_days': 1},
    {'carrier_name': 'UPS', 'method_name': 'UPS Ground', 'price': 13.41, 'shipping_days': 3},
    {'carrier_name': 'Federal Express', 'method_name': 'FedEx ICP', 'price': 14.54, 'shipping_days': None},
]


def _base():
    category = PrintProductCategory.query.first() or PrintProductCategory(name='Cards')
    db.session.add(category)
    vendor = Vendor.query.first() or Vendor(name='V')
    db.session.add(vendor)
    db.session.flush()
    return category, vendor


def _sinalite_product(vendor_id='2'):
    category, vendor = _base()
    product = PrintProduct(name='Cards', sku=f'S{vendor_id}', category_id=category.id, type_id=0,
                           vendor_id=vendor.id, vendor_product_id=vendor_id)
    db.session.add(product)
    db.session.flush()
    return product


def _store_product():
    category, vendor = _base()
    product = PrintProduct(name='Canvas', sku='ST', category_id=category.id, type_id=0,
                           vendor_id=vendor.id, pricing_source='store')
    db.session.add(product)
    db.session.flush()
    product.sizes.append(PrintProductSize(name='Small', price=Decimal('10.00'), sort_order=0))
    db.session.flush()
    return product


def _cart(session_id, *, sinalite=True, store=False):
    cart = Cart(session_id=session_id, store_code=StoreCode.US.value)
    db.session.add(cart)
    db.session.flush()
    if sinalite:
        product = _sinalite_product()
        db.session.add(CartItem(
            cart_id=cart.id, product_id=2, print_product_id=product.id, product_name='Cards',
            quantity=2, selected_options=[133, 9], option_key='k1',
            unit_price=Decimal('50.00'), total_price=Decimal('100.00')))
    if store:
        product = _store_product()
        db.session.add(CartItem(
            cart_id=cart.id, print_product_id=product.id, product_name='Canvas', quantity=1,
            selected_options=[], option_key=f'store:{product.sizes[0].id}',
            unit_price=Decimal('10.00'), total_price=Decimal('10.00')))
    db.session.commit()
    return cart


def _pricing(app, quotes):
    pricing = Mock()
    pricing.get_shipping_estimates.return_value = quotes
    app.extensions['pricing_service'] = pricing
    return pricing


# --- quoting -------------------------------------------------------------------------

def test_sinalite_items_are_quoted_cheapest_first_with_stable_ids(app):
    with app.app_context():
        pricing = _pricing(app, QUOTES)
        cart = _cart('q1')

        result = quote_cart_shipping(cart, ADDRESS)

        assert result['success'] is True
        assert [o['method_name'] for o in result['options']] == ['UPS Ground', 'FedEx ICP', 'UPS Saver']
        assert result['options'][0]['id'] == 'ups-ups-ground'
        assert result['options'][1]['shipping_days'] is None
        items, shipping = pricing.get_shipping_estimates.call_args.args
        assert items == [{'product_id': 2, 'selected_options': [133, 9], 'quantity': 2}]
        assert shipping == {'ShipCountry': 'US', 'ShipState': 'SD', 'ShipZip': '57104', 'ShipCity': 'Sioux Falls'}


def test_three_letter_country_codes_are_sent_as_iso2(app):
    with app.app_context():
        pricing = _pricing(app, QUOTES)

        quote_cart_shipping(_cart('q2'), {**ADDRESS, 'country': 'USA'})

        assert pricing.get_shipping_estimates.call_args.args[1]['ShipCountry'] == 'US'


def test_store_only_cart_gets_the_flat_rate_without_calling_sinalite(app):
    with app.app_context():
        pricing = _pricing(app, QUOTES)

        result = quote_cart_shipping(_cart('q3', sinalite=False, store=True), ADDRESS)

        assert [(o['id'], o['price']) for o in result['options']] == [('standard-shipping', 5.0)]
        pricing.get_shipping_estimates.assert_not_called()


def test_mixed_cart_adds_the_store_items_flat_shipping_to_each_quote(app):
    with app.app_context():
        pricing = _pricing(app, QUOTES)

        result = quote_cart_shipping(_cart('q4', store=True), ADDRESS)

        assert [o['price'] for o in result['options']] == [18.41, 19.54, 31.58]
        items = pricing.get_shipping_estimates.call_args.args[0]
        assert len(items) == 1  # only the Sinalite item is sent to Sinalite


def test_no_quote_from_sinalite_blocks_instead_of_guessing(app):
    with app.app_context():
        _pricing(app, [])

        result = quote_cart_shipping(_cart('q5'), ADDRESS)

        assert result == {'success': False, 'options': [], 'error': MSG_UNAVAILABLE}


@pytest.mark.parametrize('address', [{}, {**ADDRESS, 'zip_code': ''}, {**ADDRESS, 'state': ''}, {**ADDRESS, 'country': ''}])
def test_incomplete_address_is_refused_without_calling_sinalite(app, address):
    with app.app_context():
        pricing = _pricing(app, QUOTES)

        result = quote_cart_shipping(_cart('q6'), address)

        assert result['error'] == MSG_ADDRESS
        pricing.get_shipping_estimates.assert_not_called()


def test_a_cart_item_that_matches_no_product_blocks_shipping(app):
    with app.app_context():
        _pricing(app, QUOTES)
        cart = Cart(session_id='q7', store_code=StoreCode.US.value)
        db.session.add(cart)
        db.session.flush()
        db.session.add(CartItem(cart_id=cart.id, product_id=999, product_name='?', quantity=1,
                                selected_options=[], option_key='k',
                                unit_price=Decimal('1.00'), total_price=Decimal('1.00')))
        db.session.commit()

        assert quote_cart_shipping(cart, ADDRESS)['error'] == MSG_ITEM


def test_duplicate_methods_keep_the_cheaper_price(app):
    with app.app_context():
        _pricing(app, [QUOTES[1], {**QUOTES[1], 'price': 9.99}])

        result = quote_cart_shipping(_cart('q8'), ADDRESS)

        assert [o['price'] for o in result['options']] == [9.99]


def test_option_id_is_derived_from_carrier_and_method():
    assert option_id('UPS', 'UPS Ground') == 'ups-ups-ground'
    assert option_id('Federal Express', 'FedEx ICP') == 'federal-express-fedex-icp'


# --- order creation ------------------------------------------------------------------

def _create(session_id, selected_shipping):
    service = OrderService(Mock(), Mock())
    service._send_order_confirmation_email = Mock(return_value=True)
    return service.create_order_from_cart(
        session_id=session_id, customer_info=CUSTOMER, shipping_address=ADDRESS,
        selected_shipping=selected_shipping)


def test_order_uses_the_servers_quote_for_the_chosen_option(app):
    with app.app_context():
        _pricing(app, QUOTES)
        _cart('o1')

        result = _create('o1', {'id': 'ups-ups-ground', 'price': 13.41})

        assert result['success'] is True, result
        order = result['order']
        assert Decimal(str(order['shipping_cost'])) == Decimal('13.41')
        assert order['shipping_method'] == 'UPS Ground'
        assert Decimal(str(order['total_amount'])) == (
            Decimal(str(order['subtotal'])) + Decimal('13.41') + Decimal(str(order['tax_amount'])))


def test_order_accepts_a_choice_with_no_client_price(app):
    with app.app_context():
        _pricing(app, QUOTES)
        _cart('o2')

        assert _create('o2', {'id': 'ups-ups-saver'})['success'] is True


@pytest.mark.parametrize('selected', [
    {'id': 'ups-ups-ground', 'price': 0},
    {'id': 'ups-ups-ground', 'price': 5.0},
    {'id': 'ups-ups-ground', 'price': 'free'},
], ids=['zero', 'old-flat-rate', 'not-a-number'])
def test_a_price_that_differs_from_the_quote_creates_no_order(app, selected):
    with app.app_context():
        _pricing(app, QUOTES)
        _cart('o3')

        result = _create('o3', selected)

        assert result['success'] is False
        assert 'changed' in result['error']
        assert Order.query.count() == 0
        assert Cart.query.filter_by(session_id='o3').first().items  # cart kept


@pytest.mark.parametrize('selected', [{'id': 'nope', 'price': 1}, {}, None], ids=['unknown', 'empty', 'missing'])
def test_unknown_or_missing_choice_creates_no_order(app, selected):
    with app.app_context():
        _pricing(app, QUOTES)
        _cart('o4')

        result = _create('o4', selected)

        assert result['success'] is False
        assert Order.query.count() == 0


def test_no_order_when_sinalite_gives_no_quote(app):
    with app.app_context():
        _pricing(app, [])
        _cart('o5')

        result = _create('o5', {'id': 'ups-ups-ground', 'price': 13.41})

        assert result == {'success': False, 'error': MSG_UNAVAILABLE}
        assert Order.query.count() == 0
        assert Cart.query.filter_by(session_id='o5').first().items


def test_store_only_order_ships_at_the_flat_rate(app):
    with app.app_context():
        pricing = _pricing(app, QUOTES)
        _cart('o6', sinalite=False, store=True)

        result = _create('o6', {'id': 'standard-shipping', 'price': 5.0})

        assert result['success'] is True, result
        assert Decimal(str(result['order']['shipping_cost'])) == Decimal('5.00')
        pricing.get_shipping_estimates.assert_not_called()
