"""Shipping is priced by the server; the client only names an offered option."""

from decimal import Decimal
from unittest.mock import Mock

import pytest

from server.config import database as db
from server.models.pricing import Cart, CartItem, StoreCode
from server.services.cart_service import STANDARD_SHIPPING_OPTION
from server.services.order_service import OrderService

ADDRESS = {
    "street": "1 Main St", "city": "Sioux Falls", "state": "SD",
    "zip_code": "57104", "country": "US",
}
CUSTOMER = {"email": "buyer@example.test", "first_name": "Test", "last_name": "Buyer"}


def _cart(session_id):
    cart = Cart(session_id=session_id, store_code=StoreCode.US.value)
    db.session.add(cart)
    db.session.flush()
    db.session.add(CartItem(
        cart_id=cart.id, product_id=1, product_name="Cards", quantity=1,
        selected_options=[], option_key="k",
        unit_price=Decimal("100.00"), total_price=Decimal("100.00"),
    ))
    db.session.commit()


def _create(session_id, selected_shipping):
    service = OrderService(Mock(), Mock())
    service._send_order_confirmation_email = Mock(return_value=True)
    return service.create_order_from_cart(
        session_id=session_id,
        customer_info=CUSTOMER,
        shipping_address=ADDRESS,
        selected_shipping=selected_shipping,
    )


@pytest.mark.parametrize("selected", [
    {"id": STANDARD_SHIPPING_OPTION["id"], "price": 5.0, "method_name": "Standard Shipping"},
    {"id": STANDARD_SHIPPING_OPTION["id"], "price": 0, "method_name": "Free"},
    {"id": 999, "price": 0.01},
    {},
    None,
], ids=["honest", "client-price-zero", "unknown-id", "empty", "missing"])
def test_shipping_always_uses_the_server_price(app, selected):
    with app.app_context():
        _cart("sess-ship")
        result = _create("sess-ship", selected)

        assert result["success"] is True, result
        order = result["order"]
        expected = Decimal(str(STANDARD_SHIPPING_OPTION["price"]))
        assert Decimal(str(order["shipping_cost"])) == expected
        assert order["shipping_method"] == STANDARD_SHIPPING_OPTION["method_name"]
        assert Decimal(str(order["total_amount"])) == (
            Decimal(str(order["subtotal"])) + expected + Decimal(str(order["tax_amount"]))
        )
