"""
Cart Service for Go Postal SD Application

This service provides comprehensive cart management functionality including
adding items, updating quantities, calculating totals, and managing shipping.
"""

import logging
import os
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from server.config import database as db
from server.models.pricing import Cart, CartItem, ShippingOption, StoreCode, ProductOption
from server.models.order import Order, OrderItem, Payment, OrderStatus, PaymentStatus
from server.models.print_product import PrintProduct
from server.models.print_product import PrintProductSize
from server.services.pricing_service import PricingService
from server.services.product_identity import find_sinalite_products
from server.thirdparty.sinalite import SinaliteAdapter

logger = logging.getLogger(__name__)

# Module load logging
IS_DEVELOPMENT = os.getenv('ENVIRONMENT', 'development') in ['development', 'testing']
if IS_DEVELOPMENT:
    logger.debug("[CART_SERVICE] Module loaded")

# Flat-rate shipping. The server is the only authority on shipping price: order
# creation resolves the customer's choice against this list and never trusts a
# client-supplied price.
STANDARD_SHIPPING_OPTION = {
    'id': 1,
    'carrier_name': 'Standard',
    'method_name': 'Standard Shipping',
    'price': 5.00,
    'shipping_days': 7,
}


def available_shipping_options(destination_address: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    destination_address = destination_address or {}
    return [{
        **STANDARD_SHIPPING_OPTION,
        'destination_state': destination_address.get('state', ''),
        'destination_zip': destination_address.get('zip', '') or destination_address.get('zip_code', ''),
        'destination_country': destination_address.get('country', 'CA'),
    }]


class CartService:
    """
    Service for handling cart operations.
    
    This service provides methods for managing shopping carts, including
    adding/removing items, calculating totals, and processing checkouts.
    """
    
    def __init__(self, pricing_service: PricingService, sinalite_adapter: SinaliteAdapter):
        self.pricing_service = pricing_service
        self.sinalite_adapter = sinalite_adapter

    @staticmethod
    def _to_money_decimal(value: Any) -> Decimal:
        """Convert value to 2-decimal money representation."""
        if value is None:
            return Decimal('0.00')
        return Decimal(str(value)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

    @staticmethod
    def _get_print_product(product_id: Any) -> Optional[PrintProduct]:
        """Find the one Sinalite-priced product with this vendor product id.

        Returns None when there is no match or more than one (never an arbitrary first row).
        """
        matches = find_sinalite_products(product_id)
        if len(matches) > 1:
            logger.error(
                "Vendor product id %s is shared by products %s; refusing to pick one",
                product_id, [p.id for p in matches],
            )
            return None
        return matches[0] if matches else None
    
    def get_or_create_cart(self, session_id: str, user_id: Optional[int] = None) -> Cart:
        """
        Get existing cart or create a new one.
        
        Args:
            session_id: Session identifier
            user_id: Optional user ID for logged-in users
            
        Returns:
            Cart object
        """
        try:
            # Try to find existing cart
            cart = Cart.query.filter_by(session_id=session_id).first()
            
            if not cart:
                # Create new cart
                cart = Cart(
                    session_id=session_id,
                    user_id=user_id,
                    store_code=StoreCode.CANADA.value  # Default to Canada
                )
                db.session.add(cart)
                db.session.commit()
                logger.info(f"Created new cart for session {session_id}")
            else:
                # Update user_id if user logged in
                if user_id and not cart.user_id:
                    cart.user_id = user_id
                    db.session.commit()
                    logger.info(f"Associated cart {cart.id} with user {user_id}")
            
            return cart
            
        except IntegrityError:
            # Another concurrent request created the cart first.
            db.session.rollback()
            existing = Cart.query.filter_by(session_id=session_id).first()
            if existing:
                return existing
            raise
        except SQLAlchemyError:
            logger.error("Error getting/creating cart", exc_info=True)
            db.session.rollback()
            raise
    
    def add_item_to_cart(self, 
                        session_id: str, 
                        product_id: int, 
                        selected_options: Dict[str, Any],
                        quantity: int = 1,
                        user_id: Optional[int] = None,
                        customization: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Add item to cart with pricing calculation.
        
        Args:
            session_id: Session identifier
            product_id: Sinalite product ID
            selected_options: Selected product options
            quantity: Quantity to add
            user_id: Optional user ID
            
        Returns:
            Dict containing operation result
        """
        try:
            logger.info(f"Adding product {product_id} to cart for session {session_id}")
            
            # Get or create cart
            cart = self.get_or_create_cart(session_id, user_id)
            
            # Get product details from our database
            if IS_DEVELOPMENT:
                logger.debug("[CART_SERVICE] Looking up product %s in database", product_id)
            
            product = self._get_print_product(product_id)
            
            if not product:
                logger.error(f"Product {product_id} not found in database (vendor_product_id search)")
                return {
                    'success': False,
                    'error': 'Product not found'
                }
            
            if IS_DEVELOPMENT:
                logger.debug("[CART_SERVICE] Found product: %s, SKU: %s", product.name, product.sku)
            
            product_name = product.name
            product_sku = product.sku
            
            # Verify product exists in Sinalite (for pricing)
            # We don't actually need the product details from Sinalite, just verify it exists
            # The pricing service will handle the Sinalite API calls
            
            # Calculate pricing
            pricing_data = self.pricing_service.calculate_product_price(
                product_id=product_id,
                options=selected_options,  # Already a list of option IDs
                store_code=cart.store_code,
                customization=customization,
            )
            
            if not pricing_data:
                logger.error("Pricing calculation failed: No price data returned")
                return {
                    'success': False,
                    'error': 'Unable to price this product at the moment'
                }

            quantity = int(quantity)
            if quantity <= 0:
                return {
                    'success': False,
                    'error': 'Quantity must be greater than zero'
                }

            unit_price = self._to_money_decimal(pricing_data.get('price', 0))
            
            # Generate option key from selected options
            customization_key = ((customization or {}).get('serviceLevel') or 'none')
            option_key = f"{customization_key}:{'-'.join(map(str, sorted(selected_options)))}"
            
            # Check if item already exists in cart
            existing_item = CartItem.query.filter_by(
                cart_id=cart.id,
                print_product_id=product.id,
                option_key=option_key
            ).first()
            
            if existing_item:
                # Update quantity
                existing_item.quantity += quantity
                existing_item.total_price = self._to_money_decimal(existing_item.quantity * existing_item.unit_price)
                existing_item.updated_at = datetime.now(timezone.utc)
                logger.info(f"Updated quantity for existing cart item {existing_item.id}")
            else:
                # Create new cart item
                cart_item = CartItem(
                    cart_id=cart.id,
                    product_id=product_id,
                    print_product_id=product.id,
                    product_name=product_name,
                    product_sku=product_sku,
                    quantity=quantity,
                    selected_options=selected_options,
                    option_key=option_key,
                    unit_price=unit_price,
                    total_price=self._to_money_decimal(unit_price * quantity),
                    package_info=pricing_data.get('packageInfo', {})
                )
                db.session.add(cart_item)
                logger.info(f"Added new item to cart {cart.id}")
            
            db.session.commit()

            cart_result = self.get_cart(session_id)
            return {
                'success': True,
                'cart': cart_result['cart'] if cart_result['success'] else cart.to_dict(),
                'message': 'Item added to cart successfully'
            }

        except (SQLAlchemyError, ValueError, TypeError, InvalidOperation) as e:
            logger.error("Error adding item to cart", exc_info=True)
            db.session.rollback()
            return {
                'success': False,
                'error': 'Failed to add item to cart'
            }
    
    def add_store_item_to_cart(self,
                               session_id: str,
                               print_product_id: int,
                               size_id: int,
                               quantity: int = 1,
                               user_id: Optional[int] = None) -> Dict[str, Any]:
        """Add one size of a store-priced product. The price always comes from the size row."""
        try:
            quantity = int(quantity)
            if quantity <= 0:
                return {'success': False, 'error': 'Quantity must be greater than zero'}

            product = db.session.get(PrintProduct, print_product_id)
            if not product or not product.is_store_priced:
                return {'success': False, 'error': 'Product not found'}

            size = db.session.get(PrintProductSize, size_id)
            if not size or size.product_id != product.id:
                return {'success': False, 'error': 'Size not available for this product'}

            cart = self.get_or_create_cart(session_id, user_id)
            unit_price = self._to_money_decimal(size.price)
            option_key = f"store:{size.id}"

            item = CartItem.query.filter_by(
                cart_id=cart.id,
                print_product_id=product.id,
                option_key=option_key,
            ).first()
            if item:
                item.quantity += quantity
                item.unit_price = unit_price
                item.total_price = self._to_money_decimal(item.quantity * unit_price)
                item.updated_at = datetime.now(timezone.utc)
            else:
                db.session.add(CartItem(
                    cart_id=cart.id,
                    product_id=None,
                    print_product_id=product.id,
                    product_name=product.name,
                    product_sku=product.sku,
                    quantity=quantity,
                    selected_options=[],
                    option_key=option_key,
                    unit_price=unit_price,
                    total_price=self._to_money_decimal(unit_price * quantity),
                    package_info={'source': 'store', 'size_id': size.id, 'size_name': size.name},
                ))
            db.session.commit()

            cart_result = self.get_cart(session_id)
            return {
                'success': True,
                'cart': cart_result['cart'] if cart_result['success'] else cart.to_dict(),
                'message': 'Item added to cart successfully',
            }
        except (SQLAlchemyError, ValueError, TypeError, InvalidOperation):
            logger.error("Error adding store item to cart", exc_info=True)
            db.session.rollback()
            return {'success': False, 'error': 'Failed to add item to cart'}

    def update_cart_item_quantity(self,
                                 session_id: str, 
                                 cart_item_id: int, 
                                 quantity: int) -> Dict[str, Any]:
        """
        Update cart item quantity.
        
        Args:
            session_id: Session identifier
            cart_item_id: Cart item ID
            quantity: New quantity
            
        Returns:
            Dict containing operation result
        """
        try:
            cart = Cart.query.filter_by(session_id=session_id).first()
            if not cart:
                return {
                    'success': False,
                    'error': 'Cart not found'
                }
            
            cart_item = CartItem.query.filter_by(
                id=cart_item_id,
                cart_id=cart.id
            ).first()
            
            if not cart_item:
                return {
                    'success': False,
                    'error': 'Cart item not found'
                }
            
            if quantity <= 0:
                # Remove item if quantity is 0 or negative
                db.session.delete(cart_item)
                logger.info(f"Removed cart item {cart_item_id}")
            else:
                # Update quantity
                cart_item.quantity = quantity
                cart_item.total_price = self._to_money_decimal(quantity * cart_item.unit_price)
                cart_item.updated_at = datetime.now(timezone.utc)
                logger.info(f"Updated quantity for cart item {cart_item_id}")

            db.session.commit()

            cart_result = self.get_cart(session_id)
            return {
                'success': True,
                'cart': cart_result['cart'] if cart_result['success'] else cart.to_dict(),
                'message': 'Cart item updated successfully'
            }
            
        except (SQLAlchemyError, ValueError, TypeError):
            logger.error("Error updating cart item quantity", exc_info=True)
            db.session.rollback()
            return {
                'success': False,
                'error': 'Failed to update cart item'
            }
    
    def remove_cart_item(self, session_id: str, cart_item_id: int) -> Dict[str, Any]:
        """
        Remove item from cart.
        
        Args:
            session_id: Session identifier
            cart_item_id: Cart item ID
            
        Returns:
            Dict containing operation result
        """
        try:
            cart = Cart.query.filter_by(session_id=session_id).first()
            if not cart:
                return {
                    'success': False,
                    'error': 'Cart not found'
                }
            
            cart_item = CartItem.query.filter_by(
                id=cart_item_id,
                cart_id=cart.id
            ).first()
            
            if not cart_item:
                return {
                    'success': False,
                    'error': 'Cart item not found'
                }
            
            db.session.delete(cart_item)
            db.session.commit()

            logger.info(f"Removed cart item {cart_item_id}")

            cart_result = self.get_cart(session_id)
            return {
                'success': True,
                'cart': cart_result['cart'] if cart_result['success'] else cart.to_dict(),
                'message': 'Item removed from cart successfully'
            }

        except SQLAlchemyError:
            logger.error("Error removing cart item", exc_info=True)
            db.session.rollback()
            return {
                'success': False,
                'error': 'Failed to remove cart item'
            }
    
    def get_cart(self, session_id: str) -> Dict[str, Any]:
        """
        Get cart with items and totals.
        
        Args:
            session_id: Session identifier
            
        Returns:
            Dict containing cart data
        """
        try:
            cart = Cart.query.filter_by(session_id=session_id).first()
            if not cart:
                return {
                    'success': True,
                    'cart': {
                        'id': None,
                        'items': [],
                        'subtotal': 0,
                        'shipping_cost': 0,
                        'tax_amount': 0,
                        'total': 0,
                        'item_count': 0
                    }
                }
            
            # Calculate totals - convert all to float to avoid Decimal/float mixing
            subtotal = sum(float(item.total_price) for item in cart.items)
            shipping_cost = self._calculate_shipping_cost(cart)
            tax_amount = self._calculate_tax(subtotal, cart.store_code)
            total = subtotal + shipping_cost + tax_amount
            
            if IS_DEVELOPMENT:
                logger.debug(
                    "[CART_SERVICE] Cart totals: subtotal=%s, shipping=%s, tax=%s, total=%s",
                    subtotal,
                    shipping_cost,
                    tax_amount,
                    total,
                )
                for item in cart.items:
                    logger.debug(
                        "[CART_SERVICE] Item: %s, unit_price=%s, total_price=%s, qty=%s",
                        item.product_name,
                        item.unit_price,
                        item.total_price,
                        item.quantity,
                    )
            
            cart_data = cart.to_dict()
            cart_data.update({
                'subtotal': float(subtotal),
                'shipping_cost': float(shipping_cost),
                'tax_amount': float(tax_amount),
                'total': float(total),
                'item_count': len(cart.items)
            })
            
            return {
                'success': True,
                'cart': cart_data
            }
            
        except SQLAlchemyError:
            logger.error("Error getting cart", exc_info=True)
            return {
                'success': False,
                'error': 'Failed to get cart'
            }
    
    def clear_cart(self, session_id: str) -> Dict[str, Any]:
        """
        Clear all items from cart.
        
        Args:
            session_id: Session identifier
            
        Returns:
            Dict containing operation result
        """
        try:
            cart = Cart.query.filter_by(session_id=session_id).first()
            if not cart:
                return {
                    'success': False,
                    'error': 'Cart not found'
                }
            
            # Delete all cart items
            CartItem.query.filter_by(cart_id=cart.id).delete()
            db.session.commit()
            
            logger.info(f"Cleared cart {cart.id}")
            
            return {
                'success': True,
                'message': 'Cart cleared successfully'
            }
            
        except SQLAlchemyError:
            logger.error("Error clearing cart", exc_info=True)
            db.session.rollback()
            return {
                'success': False,
                'error': 'Failed to clear cart'
            }
    
    def calculate_shipping(self, 
                          session_id: str, 
                          destination_address: Dict[str, Any]) -> Dict[str, Any]:
        """
        Calculate shipping options for cart.
        
        NOTE: Currently using constant $5 shipping fee.
        This method is disabled to avoid Sinalite API issues.
        
        Args:
            session_id: Session identifier
            destination_address: Destination address information
            
        Returns:
            Dict containing shipping options
        """
        return {
            'success': True,
            'shipping_options': available_shipping_options(destination_address)
        }
    
    def _calculate_shipping_cost(self, cart: Cart) -> float:
        """Return the price of the saved ShippingOption for this cart, or 0.00."""
        try:
            shipping_option = ShippingOption.query.filter_by(cart_id=cart.id).first()
            if shipping_option:
                return float(shipping_option.price)
            return 0.00
        except Exception:
            return 0.00
    
    def _calculate_tax(self, subtotal: float, store_code: int) -> float:
        """Calculate tax amount."""
        try:
            # Simple tax calculation - can be enhanced with proper tax service
            if store_code == StoreCode.CANADA.value:
                # Canadian tax rate (simplified)
                return subtotal * 0.13  # 13% HST
            elif store_code == StoreCode.US.value:
                # US tax rate (simplified)
                return subtotal * 0.08  # 8% average
            return 0.0
        except (TypeError, ValueError):
            return 0.0