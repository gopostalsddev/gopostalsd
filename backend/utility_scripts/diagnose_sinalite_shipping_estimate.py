"""Read-only: ask the live Sinalite API for shipping estimates in each option format.

The site's estimate dialog sends Sinalite a flat list of integer option IDs; Sinalite's
order endpoint, on the live API, wants named options for some products. This shows which
format the live /order/shippingEstimate accepts. It only requests quotes; it never places
or changes an order.

Run on the VPS inside the running container (no rebuild needed):

  sudo docker exec -i gopostal_web python - [--product 7028] < backend/utility_scripts/diagnose_sinalite_shipping_estimate.py

Options:
  --product ID      Sinalite product id to test (repeatable). Default: up to 3 products that
                    have cached options, plus 7028 when present.
  --options 1,2,3   Test exactly these Sinalite option ids instead of the first option per group.
  --country/--state/--zip   Destination (default US / SD / 57104).
"""

import argparse
import os
import sys

import requests

parser = argparse.ArgumentParser()
parser.add_argument("--product", type=int, action="append", default=[])
parser.add_argument("--options", type=str, default="")
parser.add_argument("--country", default="US")
parser.add_argument("--state", default="SD")
parser.add_argument("--zip", default="57104")
args = parser.parse_args(sys.argv[1:])

BASE_URL = os.environ["SINALITE_BASE_URL"].rstrip("/")
print(f"Sinalite URL: {BASE_URL}")

auth = requests.post(
    f"{BASE_URL}/auth/token",
    data={
        "client_id": os.environ["SINALITE_CLIENT_ID"],
        "client_secret": os.environ["SINALITE_CLIENT_SECRET"],
        "grant_type": "client_credentials",
    },
    timeout=15,
)
if auth.status_code >= 400:
    sys.exit(f"Auth failed: HTTP {auth.status_code}")
HEADERS = {"Authorization": f"Bearer {auth.json()['access_token']}", "Content-Type": "application/json"}
print("Auth: OK\n")

from server import create_server  # noqa: E402
from server.models.pricing import ProductOption  # noqa: E402

app = create_server(config="production")
SHIPPING = {"ShipCountry": args.country, "ShipState": args.state, "ShipZip": args.zip}


def groups_for(product_id):
    rows = (ProductOption.query.filter_by(product_id=product_id)
            .order_by(ProductOption.group, ProductOption.sinalite_option_id).all())
    by_group = {}
    for row in rows:
        by_group.setdefault(row.group, []).append(row)
    return by_group


def pick(by_group):
    if args.options:
        wanted = {int(x) for x in args.options.split(",") if x.strip()}
        return [r for rows in by_group.values() for r in rows if r.sinalite_option_id in wanted]
    return [rows[0] for rows in by_group.values()]


def variants(chosen):
    return {
        "A  list of integer ids (what the backend sends today)": [r.sinalite_option_id for r in chosen],
        "B  {group: id-as-string} (what the product page builds)": {r.group: str(r.sinalite_option_id) for r in chosen},
        "C  {group: name}": {r.group: r.name for r in chosen},
        "D  {group_with_underscores: name} (format /order/new needs)": {
            r.group.strip().lower().replace(" ", "_"): r.name for r in chosen},
    }


def ask(product_id, options):
    body = {"items": [{"productId": product_id, "options": options, "quantity": 1}], "shippingInfo": SHIPPING}
    try:
        resp = requests.post(f"{BASE_URL}/order/shippingEstimate", json=body, headers=HEADERS, timeout=30)
    except requests.RequestException as exc:
        return f"request failed: {exc}"
    text = resp.text.strip().replace("\n", " ")
    try:
        data = resp.json()
        rows = data.get("body") if isinstance(data, dict) else data
        if isinstance(rows, list) and rows:
            return f"HTTP {resp.status_code}  {len(rows)} option(s): " + "; ".join(
                f"{r[0]} {r[1]} ${r[2]} {r[3]}d" for r in rows[:4] if isinstance(r, list) and len(r) >= 4)
    except ValueError:
        pass
    return f"HTTP {resp.status_code}  {text[:240] or '(empty body)'}"


with app.app_context():
    product_ids = args.product
    if not product_ids:
        cached = [pid for (pid,) in
                  ProductOption.query.with_entities(ProductOption.product_id).distinct().order_by(ProductOption.product_id)]
        product_ids = ([7028] if 7028 in cached else []) + [p for p in cached if p != 7028][:3 - (7028 in cached)]
    if not product_ids:
        sys.exit("No cached product options found; pass --product.")

    for product_id in product_ids:
        by_group = groups_for(product_id)
        chosen = pick(by_group)
        print(f"=== Sinalite product {product_id}: {len(by_group)} option group(s), testing {len(chosen)} option(s)")
        print("    selected:", ", ".join(f"{r.group}={r.name}({r.sinalite_option_id})" for r in chosen))
        if not chosen:
            print("    no options to test\n")
            continue
        for label, options in variants(chosen).items():
            print(f"  {label}\n      -> {ask(product_id, options)}")
        print()

print("Note: the first option per group can be a combination Sinalite rejects for its own reasons "
      "(e.g. contradictory shape/size). Re-run with --options for a known-good combination before "
      "concluding a format is wrong.")
