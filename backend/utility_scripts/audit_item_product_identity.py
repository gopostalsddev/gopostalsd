"""Read-only: show how every cart and order item resolves to a product.

For rows created before print_product_id existed, `product_id` could be a vendor id or an
internal id. This lists each such row and what product_identity says about it, so ambiguous
legacy orders can be reviewed by hand. It changes nothing.

  sudo docker exec -i gopostal_web python - < backend/utility_scripts/audit_item_product_identity.py
"""

from server import create_server
from server.models.order import Order, OrderItem
from server.models.print_product import PrintProduct
from server.services.product_identity import find_sinalite_products, resolve_item_product

app = create_server(config="production")


def describe(product):
    return f"#{product.id} {product.name!r} (vendor {product.vendor_product_id}, {product.pricing_source})"


with app.app_context():
    items = (OrderItem.query.join(Order).order_by(Order.created_at.desc(), OrderItem.id).all())
    print(f"{len(items)} order item(s)\n")
    problems = 0
    for item in items:
        order = item.order
        product, reason = resolve_item_product(item.print_product_id, item.product_id)
        if item.print_product_id is not None:
            status = "exact"
        elif product is not None:
            status = "legacy-unambiguous"
        else:
            status = f"LEGACY-{reason.upper()}"
            problems += 1
        forwarded = f"sinalite#{order.sinalite_order_id}" if order.sinalite_order_id else "not forwarded"
        print(f"{order.order_number}  item {item.id}  product_id={item.product_id} "
              f"print_product_id={item.print_product_id}  [{status}]  {forwarded}")
        if product is not None:
            print(f"    -> {describe(product)}")
        elif item.product_id is not None:
            as_vendor = find_sinalite_products(item.product_id)
            as_internal = PrintProduct.query.get(item.product_id)
            print(f"    as vendor id : {[describe(p) for p in as_vendor] or 'no product'}")
            print(f"    as internal id: {describe(as_internal) if as_internal else 'no product'}")
    print(f"\n{problems} item(s) need a human decision." if problems else "\nEvery item resolves to exactly one product.")
