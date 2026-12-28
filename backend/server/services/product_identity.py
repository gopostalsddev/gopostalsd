"""Single authority for mapping a cart/order item to its PrintProduct.

Three different numbers have all been called "product id": the internal
``print_products.id``, the vendor's ``vendor_product_id`` (a Sinalite ID), and the
value stored in ``cart_items.product_id`` / ``order_items.product_id``. Small
integers collide across the first two (internal product 2 can be a different
product from Sinalite product 2), so nothing may guess between them.

* New rows carry ``print_product_id`` (the internal id) and are resolved exactly.
* Legacy rows (``print_product_id`` NULL) only have ``product_id``, documented as
  the vendor id. They resolve only when that is unambiguous; if the vendor-id
  reading and the internal-id reading point at different products, or several
  products share a vendor id, the item is reported ambiguous and nothing is
  inferred.
"""

from typing import Optional, Tuple

from server.config import database as db
from server.models.print_product import PrintProduct

REASON_MISSING = 'print_product_id does not match any product'
REASON_UNKNOWN = 'no product matches this item'
REASON_AMBIGUOUS = 'item could be more than one product'


def find_sinalite_products(vendor_product_id) -> list:
    """Every Sinalite-priced product carrying this vendor product id."""
    return PrintProduct.query.filter_by(
        vendor_product_id=str(vendor_product_id).strip(),
        pricing_source='sinalite',
    ).all()


def resolve_item_product(
    print_product_id: Optional[int],
    legacy_product_id: Optional[int],
) -> Tuple[Optional[PrintProduct], Optional[str]]:
    """Return (product, None) when the item maps to exactly one product, else (None, reason)."""
    if print_product_id is not None:
        product = db.session.get(PrintProduct, print_product_id)
        return (product, None) if product else (None, REASON_MISSING)

    if legacy_product_id is None:
        return None, REASON_UNKNOWN

    candidates = {p.id: p for p in find_sinalite_products(legacy_product_id)}
    by_internal_id = db.session.get(PrintProduct, legacy_product_id)
    # Legacy rows predate store-priced products, so one can never be a legacy match.
    if by_internal_id is not None and by_internal_id.pricing_source == 'sinalite':
        candidates[by_internal_id.id] = by_internal_id

    if len(candidates) == 1:
        return next(iter(candidates.values())), None
    return None, (REASON_AMBIGUOUS if candidates else REASON_UNKNOWN)
