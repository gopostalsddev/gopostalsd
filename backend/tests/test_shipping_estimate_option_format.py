"""Sinalite's live shippingEstimate wants option IDs for some products and option names
for others (measured 2026-12-28). A wrong guess comes back as 200 {"error": "Missing
packageInfo"}, not as an HTTP error."""

from unittest.mock import Mock

import pytest

from server.config import database as db
from server.models.pricing import ProductOption
from server.services.pricing_service import PricingService

QUOTES = [["UPS", "UPS Ground", 13.41, 3], ["UPS", "UPS Saver", 26.58, 1]]
MISSING = {"error": "Missing packageInfo"}
SHIP = {"ShipCountry": "US", "ShipState": "SD", "ShipZip": "57104"}


def _service(adapter):
    service = PricingService.__new__(PricingService)
    service.sinalite = adapter
    return service


def _adapter(accepts):
    """Answer with quotes only when the options are in the accepted format."""
    adapter = Mock()

    def estimate(items, shipping):
        options = items[0]['options']
        kind = 'names' if isinstance(options, dict) else 'ids'
        return QUOTES if kind == accepts else MISSING

    adapter.get_shipping_estimate.side_effect = estimate
    return adapter


def _cache_options(product_id=7028):
    db.session.add_all([
        ProductOption(sinalite_option_id=6, product_id=product_id, group='color', name='CMYK'),
        ProductOption(sinalite_option_id=9, product_id=product_id, group='diameter', name='1'),
    ])
    db.session.commit()


def _item(product_id=7028):
    return {'productId': product_id, 'options': {'color': '6', 'diameter': '9'}, 'quantity': 1}


def test_products_that_accept_ids_use_one_request(app):
    with app.app_context():
        adapter = _adapter('ids')

        options = _service(adapter).get_shipping_estimates([_item(2)], SHIP)

        assert [o['method_name'] for o in options] == ['UPS Ground', 'UPS Saver']
        assert adapter.get_shipping_estimate.call_count == 1


def test_products_that_need_names_are_retried_with_names(app):
    with app.app_context():
        _cache_options()
        adapter = _adapter('names')

        options = _service(adapter).get_shipping_estimates([_item()], SHIP)

        assert options[0]['price'] == 13.41
        assert adapter.get_shipping_estimate.call_count == 2
        retry_items = adapter.get_shipping_estimate.call_args_list[1].args[0]
        assert retry_items[0]['options'] == {'color': 'CMYK', 'diameter': '1'}


def test_no_estimate_when_neither_format_works(app):
    with app.app_context():
        _cache_options()

        assert _service(_adapter('nothing')).get_shipping_estimates([_item()], SHIP) == []


def test_no_name_retry_when_an_option_is_not_cached(app):
    with app.app_context():
        db.session.add(ProductOption(sinalite_option_id=6, product_id=7028, group='color', name='CMYK'))
        db.session.commit()
        adapter = _adapter('names')

        assert _service(adapter).get_shipping_estimates([_item()], SHIP) == []
        assert adapter.get_shipping_estimate.call_count == 1  # never sent a partial name set


# The exact quotes the live API returned on 2026-12-28: FedEx ICP has no delivery days.
LIVE_QUOTES = [
    ['UPS', 'UPS Worldwide Expedited', 10.76, 2],
    ['UPS', 'UPS Ground', 13.41, 3],
    ['UPS', 'UPS Three-Day Select', 15.49, 4],
    ['UPS', 'UPS Saver', 26.58, 1],
    ['Federal Express', 'FedEx ICP', 14.54, None],
]


def test_a_quote_without_delivery_days_does_not_discard_the_others(app):
    with app.app_context():
        adapter = Mock()
        adapter.get_shipping_estimate.return_value = LIVE_QUOTES

        options = _service(adapter).get_shipping_estimates([_item(2)], SHIP)

        assert [o['method_name'] for o in options] == [
            'UPS Worldwide Expedited', 'UPS Ground', 'UPS Three-Day Select', 'UPS Saver', 'FedEx ICP']
        assert options[-1]['shipping_days'] is None
        assert options[1]['shipping_days'] == 3


@pytest.mark.parametrize('bad', [
    ['UPS', 'No price', None, 2],
    ['UPS', 'Text price', 'free', 2],
    ['UPS', 'Too short'],
    'not a quote',
])
def test_a_malformed_quote_is_skipped_not_fatal(app, bad):
    with app.app_context():
        adapter = Mock()
        adapter.get_shipping_estimate.return_value = [bad, ['UPS', 'UPS Ground', 13.41, 3]]

        options = _service(adapter).get_shipping_estimates([_item(2)], SHIP)

        assert [o['method_name'] for o in options] == ['UPS Ground']
