"""
Pricing Service for Go Postal SD Application

This service implements the Strategy and Factory design patterns to handle
product pricing, cart management, and shipping calculations using the Sinalite API.

The service provides a clean abstraction layer for pricing operations and
implements caching strategies to optimize API usage and performance.
"""

import re
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime, timedelta
import logging
from decimal import Decimal, ROUND_UP, InvalidOperation
from flask import current_app
from server import database as db
from server.models.pricing import (
    ProductOption, ProductPricing, 
    ShippingOption, ProductVariant, StoreCode, PricingPolicy
)
from server.thirdparty.sinalite import SinaliteAdapter
from server.exceptions.pricing_exceptions import (
    ProductNotFoundError, PricingCalculationError, 
    InvalidOptionsError, ShippingEstimateError
)
from server.repositories.pricing_repository import PricingRepository

logger = logging.getLogger(__name__)


class PricingStrategy(ABC):
    """
    Abstract base class for pricing strategies.
    Implements the Strategy pattern to allow different pricing approaches.
    """
    
    @abstractmethod
    def calculate_price(self, product_id: int, options: List[int], store_code: int, customization: Optional[Dict] = None) -> Optional[Dict]:
        """Calculate price for a product with given options."""
        pass


class SinalitePricingStrategy(PricingStrategy):
    """
    Concrete pricing strategy that uses the Sinalite API for pricing calculations.
    Implements caching to reduce API calls and improve performance.
    """

    @staticmethod
    def _scale_for_custom_size(base_price: float, custom_dims: dict) -> float:
        """Scale price proportionally from nearest standard size area to custom dimensions."""
        try:
            width = float(custom_dims['width'])
            height = float(custom_dims['height'])
            nearest = custom_dims.get('nearestSizeName', '')
            parts = re.split(r'\s*[xX\xd7]\s*', nearest)
            if len(parts) < 2:
                return base_price
            std_w = float(parts[0].strip())
            std_h = float(parts[1].strip())
            std_area = std_w * std_h
            custom_area = width * height
            if std_area <= 0 or custom_area <= 0:
                return base_price
            return base_price * (custom_area / std_area)
        except (ValueError, TypeError, KeyError):
            return base_price

    def __init__(self, sinalite_adapter: SinaliteAdapter, repository: PricingRepository):
        self.sinalite = sinalite_adapter
        self.repository = repository
        self.cache_duration = timedelta(hours=1)  # Cache pricing for 1 hour

    @staticmethod
    def _to_decimal(value: Any) -> Decimal:
        try:
            parsed = Decimal(str(value or 0))
            if not parsed.is_finite():
                return Decimal('0')
            return parsed
        except (InvalidOperation, ValueError, TypeError):
            return Decimal('0')

    @staticmethod
    def _round_money(value: Decimal) -> Decimal:
        try:
            if not isinstance(value, Decimal):
                value = Decimal(str(value or 0))
            if not value.is_finite():
                return Decimal('0.00')
            return value.quantize(Decimal('0.01'))
        except (InvalidOperation, ValueError, TypeError):
            return Decimal('0.00')

    def _get_pricing_policy(self) -> Dict[str, Any]:
        policy_record = PricingPolicy.get_current()
        markup_percent_source = (
            policy_record.markup_percent
            if policy_record
            else current_app.config.get('PRICING_MARKUP_PERCENT', 30)
        )
        markup_percent = self._to_decimal(markup_percent_source)
        if markup_percent < Decimal('0'):
            markup_percent = Decimal('0')
        if markup_percent > Decimal('95'):
            markup_percent = Decimal('95')
        markup_ratio = markup_percent / Decimal('100')
        return {
            'version': current_app.config.get('PRICING_POLICY_VERSION', 'retail-v1'),
            'vendor_currency': policy_record.vendor_currency if policy_record else current_app.config.get('PRICING_VENDOR_CURRENCY', 'CAD'),
            'display_currency': policy_record.display_currency if policy_record else current_app.config.get('PRICING_DISPLAY_CURRENCY', 'USD'),
            'cad_to_usd_rate': self._to_decimal(policy_record.cad_to_usd_rate if policy_record else current_app.config.get('PRICING_CAD_TO_USD_RATE', 0.74)),
            'exchange_buffer_percent': self._to_decimal(policy_record.exchange_buffer_percent if policy_record else current_app.config.get('PRICING_EXCHANGE_BUFFER_PERCENT', 5)),
            'markup_percent': markup_percent,
            'markup_ratio': markup_ratio,
            'fixed_fee_usd': self._to_decimal(policy_record.fixed_fee_usd if policy_record else current_app.config.get('PRICING_FIXED_FEE_USD', 0)),
            'minimum_profit_usd': self._to_decimal(policy_record.minimum_profit_usd if policy_record else current_app.config.get('PRICING_MINIMUM_PROFIT_USD', 0)),
            'rounding_increment': self._to_decimal(policy_record.rounding_increment if policy_record else current_app.config.get('PRICING_ROUNDING_INCREMENT', '0.05')),
            'customization_fees': {
                'none': Decimal('0'),
                'file_review': self._to_decimal(policy_record.customization_file_review_fee_usd if policy_record else current_app.config.get('CUSTOMIZATION_FILE_REVIEW_FEE_USD', 10)),
                'design_assist': self._to_decimal(policy_record.customization_design_assist_fee_usd if policy_record else current_app.config.get('CUSTOMIZATION_DESIGN_ASSIST_FEE_USD', 35)),
            },
        }

    def _normalize_customization(self, customization: Optional[Dict]) -> Dict[str, Any]:
        customization = customization or {}
        service_level = customization.get('serviceLevel', 'none')
        if service_level not in {'none', 'file_review', 'design_assist'}:
            service_level = 'none'

        artwork_handoff = customization.get('artworkHandoff')
        if artwork_handoff != 'post_order_secure_transfer':
            artwork_handoff = 'unconfirmed'

        # Validate and pass through custom dimensions
        raw_dims = customization.get('customDimensions')
        custom_dims = None
        if isinstance(raw_dims, dict):
            try:
                w = float(raw_dims.get('width', 0))
                h = float(raw_dims.get('height', 0))
                nearest = str(raw_dims.get('nearestSizeName', '')).strip()
                if w > 0 and h > 0:
                    custom_dims = {'width': w, 'height': h, 'nearestSizeName': nearest}
            except (ValueError, TypeError):
                pass

        return {
            'serviceLevel': service_level,
            'designNotes': str(customization.get('designNotes', '') or '').strip()[:1000],
            'artworkHandoff': artwork_handoff,
            'customDimensions': custom_dims,
        }

    def _build_option_key(self, options: List[int], customization: Optional[Dict] = None) -> str:
        policy_version = current_app.config.get('PRICING_POLICY_VERSION', 'retail-v1')
        customization_key = self._normalize_customization(customization).get('serviceLevel', 'none')
        return f"{policy_version}:{customization_key}:{'-'.join(map(str, sorted(options)))}"

    @staticmethod
    def _build_vendor_option_key(options: List[int]) -> str:
        return "-".join(map(str, sorted(options)))

    @staticmethod
    def _normalize_variant_key(key: str) -> str:
        try:
            return "-".join(map(str, sorted(int(part) for part in str(key).split('-') if part != '')))
        except Exception:
            return str(key)

    def _lookup_price_from_variants(self, product_id: int, vendor_option_key: str) -> Optional[Dict]:
        variants = self.repository.get_cached_variants(product_id, 0)
        if not variants:
            variants = self.sinalite.get_product_variants(product_id, 0)
            if variants:
                self.repository.cache_variants(product_id, variants)

        if not variants:
            return None

        MAX_SANE_PRICE = 99_999  # Sinalite uses large sentinels for unavailable variants

        normalized_target_key = self._normalize_variant_key(vendor_option_key)
        for variant in variants:
            variant_key = variant.get('key') or variant.get('variant_key')
            if not variant_key:
                continue
            price = variant.get('price', 0)
            if price is not None and float(price) > MAX_SANE_PRICE:
                continue  # skip sentinel
            if self._normalize_variant_key(variant_key) == normalized_target_key:
                return {'price': price}

        return None

    @staticmethod
    def _extract_price_payload(pricing_data: Any) -> Optional[Dict[str, Any]]:
        """Normalize heterogeneous pricing responses into a consistent shape."""
        if not pricing_data:
            return None

        if isinstance(pricing_data, list) and len(pricing_data) > 0:
            first = pricing_data[0] or {}
            return {
                'price': first.get('price', 0),
                'packageInfo': first.get('packageInfo') or first.get('package_info') or {},
            }

        if isinstance(pricing_data, dict):
            if 'body' in pricing_data and isinstance(pricing_data['body'], list) and len(pricing_data['body']) > 0:
                first = pricing_data['body'][0] or {}
                return {
                    'price': first.get('price', 0),
                    'packageInfo': first.get('packageInfo') or first.get('package_info') or {},
                }

            return {
                'price': pricing_data.get('price', 0),
                'packageInfo': pricing_data.get('packageInfo') or pricing_data.get('package_info') or {},
            }

        return None

    def _apply_retail_pricing(self, vendor_price: Any, options: List[int], package_info: Optional[Dict] = None, customization: Optional[Dict] = None) -> Dict:
        policy = self._get_pricing_policy()
        customization = self._normalize_customization(customization)

        vendor_currency = policy.get('vendor_currency', 'CAD')
        display_currency = policy.get('display_currency', 'USD')
        exchange_rate = self._to_decimal(policy.get('cad_to_usd_rate', 0))
        exchange_buffer_percent = self._to_decimal(policy.get('exchange_buffer_percent', 0))
        markup_percent = self._to_decimal(policy.get('markup_percent', 0))
        markup_ratio = self._to_decimal(policy.get('markup_ratio', markup_percent / Decimal('100')))
        if markup_ratio < Decimal('0'):
            markup_ratio = Decimal('0')
        if markup_ratio > Decimal('0.95'):
            markup_ratio = Decimal('0.95')
        fixed_fee_usd = self._to_decimal(policy.get('fixed_fee_usd', 0))
        minimum_profit_usd = self._to_decimal(policy.get('minimum_profit_usd', 0))
        rounding_increment = self._to_decimal(policy.get('rounding_increment', '0.05'))
        if rounding_increment <= 0:
            rounding_increment = Decimal('0.01')

        customization_fee_map = policy.get('customization_fees', {})
        customization_fee = self._to_decimal(customization_fee_map.get(customization['serviceLevel'], 0))

        try:
            vendor_price_decimal = self._to_decimal(vendor_price)
            buffer_multiplier = Decimal('1') + (exchange_buffer_percent / Decimal('100'))
            converted_cost = vendor_price_decimal * exchange_rate
            buffered_cost = converted_cost * buffer_multiplier
            landed_cost = buffered_cost + fixed_fee_usd + customization_fee

            if markup_ratio >= Decimal('1'):
                price_from_margin = landed_cost
            else:
                price_from_margin = landed_cost / (Decimal('1') - markup_ratio)

            price_from_min_profit = landed_cost + minimum_profit_usd
            pre_rounded_price = max(price_from_margin, price_from_min_profit)

            rounded_price = (pre_rounded_price / rounding_increment).quantize(Decimal('1'), rounding=ROUND_UP) * rounding_increment
        except (InvalidOperation, ValueError, ZeroDivisionError, TypeError) as exc:
            logger.error(
                "Retail pricing math failed for options %s due to invalid numeric values: %s",
                options,
                exc,
            )
            vendor_price_decimal = self._to_decimal(vendor_price)
            exchange_rate = self._to_decimal(policy.get('cad_to_usd_rate', 0))
            converted_cost = vendor_price_decimal * exchange_rate
            buffered_cost = converted_cost
            customization_fee = Decimal('0')
            landed_cost = buffered_cost
            price_from_margin = landed_cost
            price_from_min_profit = landed_cost
            pre_rounded_price = landed_cost
            rounding_increment = Decimal('0.01')
            rounded_price = landed_cost if landed_cost > 0 else Decimal('0')

        explanation = [
            f"Sinalite cost starts in {vendor_currency}.",
            f"That base cost is converted to {display_currency} using the configured exchange rate.",
            f"An FX buffer of {exchange_buffer_percent}% is added to protect margin when CAD/USD moves.",
            f"A markup target of {markup_percent}% is then applied to create the retail sell price.",
        ]
        if fixed_fee_usd > 0:
            explanation.append(f"A fixed fee of {self._round_money(fixed_fee_usd)} {display_currency} is added before markup.")
        if customization_fee > 0:
            explanation.append(
                f"Customization service '{customization['serviceLevel']}' adds {self._round_money(customization_fee)} {display_currency} before markup."
            )
        if minimum_profit_usd > 0:
            explanation.append(f"A minimum profit floor of {self._round_money(minimum_profit_usd)} {display_currency} is enforced.")

        return {
            'price': float(self._round_money(rounded_price)),
            'currency': display_currency,
            'packageInfo': {
                **(package_info or {}),
                'Customization Service': customization['serviceLevel'].replace('_', ' ').title(),
                'Customization Notes': customization['designNotes'],
                'Artwork Handoff': customization['artworkHandoff'],
            },
            'productOptions': options,
            'customization': customization,
            'pricingBreakdown': {
                'vendorCurrency': vendor_currency,
                'displayCurrency': display_currency,
                'vendorBasePrice': float(self._round_money(vendor_price_decimal)),
                'exchangeRate': float(exchange_rate),
                'convertedCost': float(self._round_money(converted_cost)),
                'exchangeBufferPercent': float(exchange_buffer_percent),
                'bufferedCost': float(self._round_money(buffered_cost)),
                'fixedFee': float(self._round_money(fixed_fee_usd)),
                'customizationFee': float(self._round_money(customization_fee)),
                'landedCost': float(self._round_money(landed_cost)),
                'markupPercent': float(markup_percent),
                'minimumProfit': float(self._round_money(minimum_profit_usd)),
                'preRoundedRetailPrice': float(self._round_money(pre_rounded_price)),
                'roundingIncrement': float(rounding_increment),
                'retailPrice': float(self._round_money(rounded_price)),
                'customizationService': customization['serviceLevel'],
                'explanation': explanation,
            },
        }
    
    def calculate_price(self, product_id: int, options: List[int], store_code: int, customization: Optional[Dict] = None) -> Optional[Dict]:
        """
        Calculate price using Sinalite API key-based pricing with caching.
        
        Args:
            product_id: Sinalite product ID
            options: List of selected option IDs
            store_code: Store code (6 for Canada, 9 for US)
            
        Returns:
            Dict containing price and package information, or None if failed
        """
        try:
            # Create option key for caching (sorted for consistency)
            customization = self._normalize_customization(customization)
            option_key = self._build_option_key(options, customization)
            vendor_option_key = self._build_vendor_option_key(options)
            
            # Check cache first
            cached_pricing = self.repository.get_cached_pricing(product_id, store_code, option_key)
            if cached_pricing:
                logger.info(f"Using cached pricing for product {product_id}")
                base_price = cached_pricing.get('price', 0)
                custom_dims = (customization or {}).get('customDimensions')
                if custom_dims:
                    base_price = self._scale_for_custom_size(base_price, custom_dims)
                return self._apply_retail_pricing(
                    base_price,
                    options,
                    cached_pricing.get('packageInfo'),
                    customization,
                )
            
            # Use key-based pricing from Sinalite API
            pricing_data = self.sinalite.get_price_by_key(product_id, vendor_option_key)
            if not pricing_data:
                logger.warning(
                    "Price-by-key failed for product %s with key %s. Falling back to variant lookup.",
                    product_id,
                    vendor_option_key,
                )
                pricing_data = self._lookup_price_from_variants(product_id, vendor_option_key)
                if not pricing_data:
                    logger.warning(
                        "Variant lookup failed for product %s with key %s. Falling back to direct price endpoint.",
                        product_id,
                        vendor_option_key,
                    )
                    pricing_data = self.sinalite.get_product_price(product_id, store_code, options)
                    if not pricing_data:
                        logger.error(f"Failed to get pricing for product {product_id} with key {vendor_option_key}")
                        return None

            extracted_payload = self._extract_price_payload(pricing_data)
            if not extracted_payload:
                logger.error(f"Could not parse pricing payload for product {product_id} with key {vendor_option_key}")
                return None

            price_value = extracted_payload.get('price', 0)
            if not price_value:
                logger.warning(
                    "Sinalite returned price=0 for product %s with key %s — treating as no pricing data",
                    product_id,
                    vendor_option_key,
                )
                return None
            package_info = extracted_payload.get('packageInfo') or {}

            # Format the response to match expected structure
            raw_pricing = {
                'price': price_value,
                'packageInfo': package_info,
                'productOptions': options
            }
            
            # Cache the result
            self.repository.cache_pricing(product_id, store_code, option_key, raw_pricing, options)

            # Scale for custom dimensions if requested (do this after caching standard price)
            custom_dims = (customization or {}).get('customDimensions')
            if custom_dims:
                price_value = self._scale_for_custom_size(price_value, custom_dims)
            return self._apply_retail_pricing(price_value, options, package_info=package_info, customization=customization)
            
        except Exception as e:
            logger.error(f"Error calculating price for product {product_id}: {str(e)}")
            return None
    


class PricingService:
    """
    Main pricing service that coordinates pricing operations.
    Implements the Facade pattern to provide a simple interface for complex operations.
    """
    
    def __init__(self, sinalite_adapter: SinaliteAdapter, repository: PricingRepository):
        self.sinalite = sinalite_adapter
        self.repository = repository
        self.pricing_strategy = SinalitePricingStrategy(sinalite_adapter, repository)
    
    def get_product_options(self, product_id: int, store_code: int) -> List[Dict]:
        """
        Get available options for a product.
        
        Args:
            product_id: Sinalite product ID
            store_code: Store code (6 for Canada, 9 for US)
            
        Returns:
            List of product options grouped by category
        """
        try:
            # Check cache first
            cached_options = self.repository.get_cached_options(product_id)
            if cached_options:
                return self._group_options_by_category(cached_options)
            
            # Fetch from API
            product_details = self.sinalite.get_product_details(product_id, store_code)
            if not product_details or len(product_details) < 1:
                logger.error(f"No product details found for product {product_id}")
                return []
            
            options = product_details[0]  # First array contains options
            
            # Cache the options
            self.repository.cache_options(product_id, options)
            
            # Group options by category
            grouped_options = self._group_options_by_category(options)
            return grouped_options
            
        except Exception as e:
            logger.error(f"Error getting product options for product {product_id}: {str(e)}")
            return []
    
    def get_product_variants(self, product_id: int, offset: int = 0) -> List[Dict]:
        """
        Get product variants with pricing.
        
        Args:
            product_id: Sinalite product ID
            offset: Pagination offset
            
        Returns:
            List of variants with prices and keys
        """
        try:
            # Check cache first
            cached_variants = self.repository.get_cached_variants(product_id, offset)
            if cached_variants:
                return cached_variants

            # Fetch from API
            variants = self.sinalite.get_product_variants(product_id, offset)
            if not variants:
                logger.error(f"No variants found for product {product_id}")
                return []

            # Cache the variants
            self.repository.cache_variants(product_id, variants)

            return variants
            
        except Exception as e:
            logger.error(f"Error getting product variants for product {product_id}: {str(e)}")
            return []
    
    def calculate_product_price(self, product_id: int, options: List[int], store_code: int, customization: Optional[Dict] = None) -> Optional[Dict]:
        """
        Calculate price for a product with selected options.
        
        Args:
            product_id: Sinalite product ID
            options: List of selected option IDs
            store_code: Store code (6 for Canada, 9 for US)
            
        Returns:
            Dict containing price and package information
        """
        return self.pricing_strategy.calculate_price(product_id, options, store_code, customization)
    
    def get_shipping_estimates(self, cart_items: List[Dict], shipping_info: Dict) -> List[Dict]:
        """
        Get shipping estimates for cart items.
        
        Args:
            cart_items: List of cart items with productId and options
            shipping_info: Shipping destination information
            
        Returns:
            List of available shipping options
        """
        try:
            logger.info(f"PricingService.get_shipping_estimates called with:")
            logger.info(f"cart_items: {cart_items}")
            logger.info(f"shipping_info: {shipping_info}")
            
            # Prepare items for API call - handle both old and new formats.
            # Sinalite expects options as a list of integer IDs, e.g. [1, 2, 3].
            # The frontend sends a dict {"Size": "12345", "Qty": "67890"} so we
            # extract the values and coerce to int.
            api_items = []
            for item in cart_items:
                if 'productId' in item:
                    raw_opts = item['options']
                    product_id = item['productId']
                else:
                    raw_opts = item['selected_options']
                    product_id = item['product_id']

                if isinstance(raw_opts, dict):
                    option_ids = [int(v) for v in raw_opts.values() if v is not None and str(v).strip() != '']
                elif isinstance(raw_opts, list):
                    option_ids = [int(v) for v in raw_opts if v is not None]
                else:
                    option_ids = []

                api_items.append({
                    'productId': int(product_id),
                    'options': option_ids,
                    'quantity': item.get('quantity', 1),
                })

            # Normalise shippingInfo field names — the frontend sends PascalCase
            # Sinalite keys (ShipState/ShipZip/ShipCountry) but also may send
            # lowercase keys; accept either and forward a canonical dict.
            country = (
                shipping_info.get('ShipCountry') or
                shipping_info.get('country') or ''
            )
            state = (
                shipping_info.get('ShipState') or
                shipping_info.get('state') or
                shipping_info.get('stateCode') or ''
            )
            postal = (
                shipping_info.get('ShipZip') or
                shipping_info.get('postalCode') or
                shipping_info.get('zip') or ''
            )
            city = shipping_info.get('city') or shipping_info.get('ShipCity') or ''

            normalised_shipping = {
                'ShipCountry': country,
                'ShipState': state,
                'ShipZip': postal,
            }
            if city:
                normalised_shipping['ShipCity'] = city

            logger.info(f"Prepared api_items: {api_items}")
            logger.info(f"Normalised shipping_info: {normalised_shipping}")

            # Sinalite's live API takes option IDs for some products and option NAMES for
            # others, and answers 200 {"error": "Missing packageInfo"} when it gets the
            # wrong kind. Measured against the live API (2026-12-28): business cards
            # accept IDs only; BOPP roll labels accept names only. So try IDs first and
            # retry with names when IDs yield no usable quote.
            shipping_options = self._request_shipping_options(api_items, normalised_shipping)

            if not shipping_options:
                named_items = self._with_option_names(api_items)
                if named_items is not None:
                    shipping_options = self._request_shipping_options(named_items, normalised_shipping)

            if not shipping_options:
                logger.error(
                    "Sinalite returned no usable shipping estimate for products %s with either "
                    "option IDs or option names; the customer will see no estimate",
                    [item['productId'] for item in api_items],
                )
                return self._get_fallback_shipping_options()

            logger.info(f"Formatted shipping_options: {shipping_options}")
            return shipping_options

        except Exception as e:
            logger.error(f"Unexpected error getting shipping estimates: {str(e)}")
            logger.error("This should be investigated for production stability")
            return self._get_fallback_shipping_options()

    def _request_shipping_options(self, api_items: List[Dict], shipping: Dict) -> List[Dict]:
        """One shippingEstimate call; returns parsed options, or [] when Sinalite gave none."""
        estimates = self.sinalite.get_shipping_estimate(api_items, shipping)
        logger.info(f"Raw estimates from Sinalite: {estimates}")

        if not isinstance(estimates, list):
            # e.g. {"error": "Missing packageInfo"}: Sinalite understood the request but not the options
            logger.warning("Sinalite shipping estimate was not a list of quotes: %r", estimates)
            return []

        options = []
        for estimate in estimates:
            option = self._parse_shipping_quote(estimate)
            if option is not None:
                options.append(option)
        return options

    @staticmethod
    def _parse_shipping_quote(estimate) -> Optional[Dict]:
        """One quote [carrier, method, price, days] -> dict, or None if it has no usable price.

        Sinalite sometimes returns a quote with no delivery time (e.g. FedEx ICP has days
        None). That must not discard the other quotes, so days becomes None and the page
        shows the option without a delivery estimate.
        """
        if not isinstance(estimate, (list, tuple)) or len(estimate) < 3:
            logger.warning("Skipping malformed shipping quote: %r", estimate)
            return None
        try:
            price = float(estimate[2])
        except (TypeError, ValueError):
            logger.warning("Skipping shipping quote with no usable price: %r", estimate)
            return None

        days = None
        if len(estimate) >= 4 and estimate[3] is not None:
            try:
                days = int(estimate[3])
            except (TypeError, ValueError):
                logger.warning("Shipping quote has unreadable delivery days: %r", estimate)

        return {
            'carrier_name': estimate[0],
            'method_name': estimate[1],
            'price': price,
            'shipping_days': days,
        }

    def _with_option_names(self, api_items: List[Dict]) -> Optional[List[Dict]]:
        """Copy of api_items with options as {group: name}; None if any option is not cached."""
        from server.models.pricing import ProductOption

        named = []
        for item in api_items:
            ids = [int(i) for i in item['options']]
            rows = ProductOption.query.filter(
                ProductOption.product_id == item['productId'],
                ProductOption.sinalite_option_id.in_(ids),
            ).all() if ids else []
            if len(rows) != len(set(ids)):
                logger.warning(
                    "Cannot retry shipping estimate with names for product %s: %d of %d options cached",
                    item['productId'], len(rows), len(set(ids)),
                )
                return None
            named.append({**item, 'options': {row.group: row.name for row in rows}})
        return named

    def _get_fallback_shipping_options(self) -> List[Dict]:
        """
        Return empty list when Sinalite API is unavailable.
        We don't want to show estimated costs in production as they could be misleading.
        """
        logger.error("Sinalite API unavailable - shipping estimates not available")
        logger.error("This should be investigated and resolved for production use")
        return []
    
    
    def _group_options_by_category(self, options: List[Dict]) -> List[Dict]:
        """Group options by their category/group."""
        grouped = {}
        for option in options:
            group = option.get('group', 'Other')
            if group not in grouped:
                grouped[group] = []
            grouped[group].append(option)
        
        # Convert to list format
        result = []
        for group, group_options in grouped.items():
            result.append({
                'group': group,
                'options': group_options
            })
        
        return result
    


