"""Real shipping quotes for a cart.

Sinalite items are quoted live by Sinalite. Store-priced items are shipped by the shop
at a flat rate. The server is the only authority on the price: the customer names an
option by id, and order creation re-quotes and uses its own price.

An option's id is derived from carrier and method (e.g. "ups-ups-ground"), so the same
choice resolves the same way on a later quote.
"""

import logging
import re
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional

from flask import current_app

from server.services.product_identity import resolve_item_product

logger = logging.getLogger(__name__)

STORE_SHIPPING_FLAT = Decimal('5.00')
STORE_SHIPPING_DAYS = 7

MSG_UNAVAILABLE = 'Shipping rates are unavailable right now. Please try again in a moment.'
MSG_ADDRESS = 'Enter a complete shipping address to see shipping options.'
MSG_ITEM = ('An item in your cart could not be matched to a product, so shipping cannot be '
            'calculated. Please remove it and add it again.')

_COUNTRY_ISO2 = {'USA': 'US', 'CAN': 'CA', 'GBR': 'GB', 'AUS': 'AU', 'MEX': 'MX'}


def option_id(carrier_name: str, method_name: str) -> str:
    """Stable id for a shipping option, from its carrier and method."""
    raw = f'{carrier_name} {method_name}'.lower()
    return re.sub(r'[^a-z0-9]+', '-', raw).strip('-')


def _money(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def _failure(message: str) -> Dict[str, Any]:
    return {'success': False, 'options': [], 'error': message}


def _destination(address: Optional[Dict[str, Any]]) -> Optional[Dict[str, str]]:
    address = address or {}
    country = str(address.get('country') or '').strip().upper()
    country = _COUNTRY_ISO2.get(country, country)
    state = str(address.get('state') or '').strip()
    postal = str(address.get('zip_code') or address.get('zip') or address.get('postalCode') or '').strip()
    city = str(address.get('city') or '').strip()
    if not (country and state and postal):
        return None
    shipping = {'ShipCountry': country, 'ShipState': state, 'ShipZip': postal}
    if city:
        shipping['ShipCity'] = city
    return shipping


def quote_cart_shipping(cart, destination_address: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Return {'success', 'options', 'error'} with options sorted cheapest first.

    Each option: id, carrier_name, method_name, price (float), shipping_days (int or None).
    Never returns a guessed price: when Sinalite gives no quote, the result is a failure.
    """
    shipping = _destination(destination_address)
    if shipping is None:
        return _failure(MSG_ADDRESS)

    sinalite_items: List[Dict[str, Any]] = []
    has_store_items = False
    for item in cart.items:
        product, reason = resolve_item_product(item.print_product_id, item.product_id)
        if product is None:
            logger.error('Cannot quote shipping: cart item %s unresolved (%s)', item.id, reason)
            return _failure(MSG_ITEM)
        if product.is_store_priced:
            has_store_items = True
            continue
        if not product.vendor_product_id:
            logger.error('Cannot quote shipping: product %s has no vendor product id', product.id)
            return _failure(MSG_ITEM)
        sinalite_items.append({
            'product_id': int(product.vendor_product_id),
            'selected_options': list(item.selected_options or []),
            'quantity': item.quantity,
        })

    if not sinalite_items and not has_store_items:
        return _failure('Your cart is empty.')

    store_cost = _money(STORE_SHIPPING_FLAT) if has_store_items else Decimal('0.00')

    if not sinalite_items:
        return {'success': True, 'error': None, 'options': [{
            'id': 'standard-shipping',
            'carrier_name': 'Standard',
            'method_name': 'Standard Shipping',
            'price': float(store_cost),
            'shipping_days': STORE_SHIPPING_DAYS,
        }]}

    pricing_service = current_app.extensions.get('pricing_service')
    if pricing_service is None:
        logger.error('Cannot quote shipping: pricing service is not configured')
        return _failure(MSG_UNAVAILABLE)

    quotes = pricing_service.get_shipping_estimates(sinalite_items, shipping)
    if not quotes:
        logger.error('Sinalite returned no shipping quote for the cart; checkout is blocked')
        return _failure(MSG_UNAVAILABLE)

    options: Dict[str, Dict[str, Any]] = {}
    for quote in quotes:
        key = option_id(quote['carrier_name'], quote['method_name'])
        price = _money(quote['price']) + store_cost
        existing = options.get(key)
        if existing is not None and existing['price'] <= float(price):
            continue
        options[key] = {
            'id': key,
            'carrier_name': quote['carrier_name'],
            'method_name': quote['method_name'],
            'price': float(price),
            'shipping_days': quote.get('shipping_days'),
        }

    return {'success': True, 'error': None,
            'options': sorted(options.values(), key=lambda o: o['price'])}
