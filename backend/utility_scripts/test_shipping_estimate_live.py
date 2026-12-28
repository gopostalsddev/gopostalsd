"""Live check of the shipping-estimate endpoint across products and destinations.

Read-only: it only requests quotes (nothing is ordered or charged). It calls the app's own
endpoint on localhost inside the container, so it exercises the real code path
(option IDs first, then names), then reports a verdict per case.

  sudo docker exec -i gopostal_web python - [--limit 8] < backend/utility_scripts/test_shipping_estimate_live.py

A case where Sinalite returns no quotes is reported as NO QUOTES, and may mean the
auto-picked option combination is invalid for that product (the first option of each
group is not always a combination Sinalite accepts) rather than a bug. Known-good
combinations for products 7028 and 2 are included as the real pass/fail checks.
"""

import argparse
import sys

import requests

parser = argparse.ArgumentParser()
parser.add_argument("--limit", type=int, default=8, help="how many other cached products to try")
args = parser.parse_args(sys.argv[1:])

from server import create_server  # noqa: E402
from server.models.pricing import ProductOption  # noqa: E402
from server.models.pricing import Cart, CartItem  # noqa: E402
from server.services.product_identity import find_sinalite_products  # noqa: E402
from server.services.shipping_quote_service import quote_cart_shipping  # noqa: E402

URL = "http://127.0.0.1:5000/api/pricing/shipping/estimates"
HEADERS = {"Content-Type": "application/json", "Origin": "https://uzimaprints.com"}

DESTINATIONS = {
    "US  Sioux Falls SD": {"ShipState": "SD", "ShipZip": "57104", "ShipCountry": "US"},
    "CA  Toronto ON": {"ShipState": "ON", "ShipZip": "M5V 2T6", "ShipCountry": "CA"},
}

# Option sets confirmed against live Sinalite on 2026-12-28 (group -> option id).
KNOWN_GOOD = {
    7028: {"color": "6", "diameter": "9", "finishing": "33", "foodcontact": "125", "foodlabel": "105",
           "labels_per_roll": "16", "perforation": "42", "qty": "35", "shape": "1", "stock": "44",
           "turnaround": "129", "wind": "22"},
    2: {"Coating": "133", "qty": "9", "Round Corners": "540", "size": "4", "Stock": "30", "Turnaround": "79"},
}

app = create_server(config="production")
results = []


def first_options(product_id):
    chosen = {}
    rows = (ProductOption.query.filter_by(product_id=product_id)
            .order_by(ProductOption.group, ProductOption.sinalite_option_id).all())
    for row in rows:
        chosen.setdefault(row.group, str(row.sinalite_option_id))
    return chosen


def run(product_id, options, label, must_pass):
    for dest_name, dest in DESTINATIONS.items():
        body = {"items": [{"productId": product_id, "options": options}], "shippingInfo": dest}
        try:
            resp = requests.post(URL, json=body, headers=HEADERS, timeout=90)
            quotes = resp.json() if resp.status_code == 200 else None
        except Exception as exc:  # noqa: BLE001
            quotes, resp = None, exc
        ok = bool(quotes) and all(q.get("price", 0) > 0 for q in quotes)
        no_days = [q["method_name"] for q in (quotes or []) if q.get("shipping_days") is None]
        if ok:
            verdict = "PASS"
        elif must_pass:
            verdict = "FAIL"
        else:
            verdict = "NO QUOTES (combo may be invalid)"
        cheapest = f"{min(q['price'] for q in quotes):.2f}" if ok else "-"
        results.append((verdict, must_pass))
        print(f"{verdict:34} {label:28} {dest_name:20} "
              f"{len(quotes) if quotes else 0} quote(s), cheapest ${cheapest}"
              + (f", no delivery time: {no_days}" if no_days else ""))


with app.app_context():
    print("== Known-good combinations (must pass) ==")
    for pid, opts in KNOWN_GOOD.items():
        run(pid, opts, f"product {pid}", True)

    print("\n== Other cached products, first option of each group (informational) ==")
    pids = [p for (p,) in ProductOption.query.with_entities(ProductOption.product_id)
            .distinct().order_by(ProductOption.product_id) if p not in KNOWN_GOOD][:args.limit]
    for pid in pids:
        run(pid, first_options(pid), f"product {pid}", False)

    print("\n== Checkout quote: what a customer would actually be charged ==")
    print("(built from unsaved in-memory carts; nothing is written to the database)")
    checkout_failures = 0
    for pid, opts in KNOWN_GOOD.items():
        for dest_name, dest in DESTINATIONS.items():
            cart = Cart(session_id="shipping-live-check")
            # Real cart items carry the exact internal product id, so do the same here.
            matches = find_sinalite_products(pid)
            exact_id = matches[0].id if len(matches) == 1 else None
            cart.items = [CartItem(product_id=pid, print_product_id=exact_id,
                                   product_name=f"product {pid}", quantity=1,
                                   selected_options=[int(v) for v in opts.values()], option_key="check",
                                   unit_price=1, total_price=1)]
            address = {"country": dest["ShipCountry"], "state": dest["ShipState"],
                       "zip_code": dest["ShipZip"], "city": "Test"}
            quote = quote_cart_shipping(cart, address)
            if quote["success"]:
                shown = ", ".join(f"{o['method_name']} ${o['price']:.2f}" for o in quote["options"][:3])
                print(f"PASS  product {pid:<5} {dest_name:20} {len(quote['options'])} option(s), cheapest first: {shown}")
            else:
                checkout_failures += 1
                print(f"FAIL  product {pid:<5} {dest_name:20} {quote['error']}")
    results.extend([("FAIL", True)] * checkout_failures)

failed = [r for r in results if r[0] == "FAIL"]
passed = sum(1 for r in results if r[0] == "PASS")
print(f"\n{passed} case(s) passed, {len(failed)} required case(s) failed, "
      f"{sum(1 for r in results if r[0].startswith('NO QUOTES'))} informational case(s) without quotes.")
print("RESULT:", "FAIL" if failed else "PASS (all known-good combinations returned quotes)")
