"""Validation and persistence for store-priced products (price per size)."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, List, Optional, Tuple

from server.config import database as db
from server.models.print_product import PrintProduct, PrintProductSize, Vendor

IN_HOUSE_VENDOR_NAME = 'In-house'
MAX_SIZES = 50
MAX_PRICE = Decimal('99999.99')


def get_or_create_in_house_vendor() -> Vendor:
    """Store-priced products are sold by the shop itself, not a vendor integration."""
    vendor = Vendor.query.filter_by(name=IN_HOUSE_VENDOR_NAME).first()
    if vendor is None:
        vendor = Vendor(name=IN_HOUSE_VENDOR_NAME)
        db.session.add(vendor)
        db.session.flush()
    return vendor


def parse_sizes(raw: Any) -> Tuple[Optional[List[dict]], Optional[str]]:
    """Return ([{id, name, price(Decimal), sort_order}], None) or (None, error message)."""
    if not isinstance(raw, list) or not raw:
        return None, 'At least one size with a price is required'
    if len(raw) > MAX_SIZES:
        return None, f'A product can have at most {MAX_SIZES} sizes'

    parsed, seen = [], set()
    for position, entry in enumerate(raw):
        if not isinstance(entry, dict):
            return None, 'Each size must have a name and a price'

        name = (entry.get('name') or '').strip() if isinstance(entry.get('name'), str) else ''
        if not name or len(name) > 100:
            return None, 'Each size needs a name of 1-100 characters'
        if name.lower() in seen:
            return None, f'Size "{name}" is listed more than once'
        seen.add(name.lower())

        raw_price = entry.get('price')
        if isinstance(raw_price, bool) or raw_price is None:
            return None, f'Size "{name}" needs a price'
        try:
            price = Decimal(str(raw_price).strip()).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        except InvalidOperation:
            return None, f'Size "{name}" has an invalid price'
        if not price.is_finite() or price <= 0 or price > MAX_PRICE:
            return None, f'Size "{name}" price must be greater than 0 and at most {MAX_PRICE}'

        size_id = entry.get('id')
        if size_id is not None and (isinstance(size_id, bool) or not isinstance(size_id, int)):
            return None, 'Invalid size id'

        parsed.append({'id': size_id, 'name': name, 'price': price, 'sort_order': position})
    return parsed, None


def apply_sizes(product: PrintProduct, parsed: List[dict]) -> Optional[str]:
    """Make the product's sizes exactly `parsed`, updating by id so existing size ids stay stable."""
    existing = {size.id: size for size in product.sizes}
    keep = set()
    for entry in parsed:
        if entry['id'] is not None:
            size = existing.get(entry['id'])
            if size is None:
                return 'A size does not belong to this product'
            if size.id in keep:
                return 'A size is listed more than once'
            size.name, size.price, size.sort_order = entry['name'], entry['price'], entry['sort_order']
            keep.add(size.id)

    for size in list(product.sizes):
        if size.id not in keep:
            product.sizes.remove(size)
    db.session.flush()

    for entry in parsed:
        if entry['id'] is None:
            product.sizes.append(PrintProductSize(
                name=entry['name'], price=entry['price'], sort_order=entry['sort_order'],
            ))
    db.session.flush()
    return None
