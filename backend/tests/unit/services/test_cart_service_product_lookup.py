from server.config import database as db
from server.models.print_product import (
    PrintProduct, PrintProductCategory, Vendor,
)
from server.services.cart_service import CartService


def _product(sku, vendor_product_id, pricing_source='sinalite'):
    category = PrintProductCategory.query.first()
    if category is None:
        category = PrintProductCategory(name='Cards')
        db.session.add(category)
    vendor = Vendor.query.first()
    if vendor is None:
        vendor = Vendor(name='Sinalite')
        db.session.add(vendor)
    db.session.flush()
    product = PrintProduct(
        name=f'Product {sku}', sku=sku, category_id=category.id, type_id=0,
        vendor_id=vendor.id, vendor_product_id=vendor_product_id,
        pricing_source=pricing_source,
    )
    db.session.add(product)
    db.session.commit()
    return product


class TestCartServiceProductLookup:
    def test_get_print_product_matches_the_vendor_product_id(self, app):
        with app.app_context():
            wanted = _product('A', '122')
            _product('B', '123')

            assert CartService._get_print_product(122).id == wanted.id

    def test_get_print_product_does_not_fall_back_to_the_internal_id(self, app):
        with app.app_context():
            product = _product('A', '7028')

            assert CartService._get_print_product(product.id) is None

    def test_get_print_product_refuses_a_shared_vendor_product_id(self, app):
        with app.app_context():
            _product('A', '122')
            _product('B', '122')

            assert CartService._get_print_product(122) is None

    def test_get_print_product_ignores_store_priced_products(self, app):
        with app.app_context():
            _product('A', '122', pricing_source='store')

            assert CartService._get_print_product(122) is None
