from flask import request
from flask_restx import Namespace, Resource, reqparse, fields
from werkzeug.datastructures import FileStorage
from server.controllers.print_product_controller import PrintProductController
from server.middleware.auth_middleware import require_role
from server.routes.response_utils import error_response


# Define a namespace for print products
api = Namespace("Print", description="Operations related to print products")

# Define category response model
category_model = api.model("ProductCategory", {
    "id": fields.Integer(description="Category ID"),
    "name": fields.String(description="Category name"),
    "description": fields.String(description="Category description"),
    "image": fields.String(description="Category image URL"),
    "enabled": fields.Boolean(description="Category status"),
    "product_classification_status": fields.Raw(description="Product classification status for this category"),
    "created_at": fields.DateTime(description="Created timestamp"),
    "updated_at": fields.DateTime(description="Updated timestamp"),
})

# Define product type response model
product_type_model = api.model("ProductType", {
    "id": fields.Integer(description="Product Type ID"),
    "name": fields.String(description="Product Type name"),
    "category_id": fields.Integer(description="Category ID this type belongs to"),
    "description": fields.String(description="Product Type description"),
    "image": fields.String(description="Product Type image URL"),
    "created_at": fields.DateTime(description="Created timestamp"),
    "updated_at": fields.DateTime(description="Updated timestamp"),
})

# Define vendor response model
vendor_model = api.model("Vendor", {
    "id": fields.Integer(description="Vendor ID"),
    "name": fields.String(description="Vendor name"),
    "created_at": fields.DateTime(description="Created timestamp"),
    "updated_at": fields.DateTime(description="Updated timestamp"),
})

# Define product response model
product_model = api.model("Product", {
    "id": fields.Integer(description="Product ID"),
    "name": fields.String(description="Product name"),
    "sku": fields.String(description="Stock Keeping Unit"),
    "category_id": fields.Integer(description="Category ID this product belongs to"),
    "type_id": fields.Integer(description="Product Type ID this product belongs to"),
    "description": fields.String(description="Product description"),
    "image": fields.String(description="Product image URL"),
    "vendor_id": fields.Integer(description="Vendor ID this product belongs to"),
    "vendor_product_id": fields.String(description="Vendor's product ID"),
    "created_at": fields.DateTime(description="Created timestamp"),
    "updated_at": fields.DateTime(description="Updated timestamp"),
})

manual_product_model = api.model("ManualProductCreate", {
    "name": fields.String(required=True, description="Product name"),
    "sku": fields.String(required=True, description="Unique SKU"),
    "description": fields.String(description="Product description"),
    "image": fields.String(description="Product image URL"),
    "category_id": fields.Integer(required=True, description="Category ID"),
    "type_id": fields.Integer(description="Product type ID"),
    "vendor_id": fields.Integer(required=True, description="Vendor ID"),
    "vendor_product_id": fields.String(description="Vendor-side product identifier"),
})


@api.route("/products")
class PrintProductResource(Resource):
    """Ressource for fetching print products"""

    @api.doc(description="Fetch list of available print products")
    @api.response(200, "Products retrieved successfully", [product_model])
    @api.response(500, "Server error")
    @require_role("Admin")
    def get(self):
        """Retrieve available print products"""
        result = PrintProductController.get_all_products()

        if result.status:
            return result.data, 200
        else:
            return error_response(result.error, 500, code="PRINT_PRODUCTS_FETCH_ERROR", category="system", retryable=True)

    @api.doc(description="Create a manual product entry for any vendor")
    @api.expect(manual_product_model)
    @api.response(201, "Product created successfully")
    @require_role("Admin")
    def post(self):
        data = request.get_json(silent=True) or {}
        result = PrintProductController.create_manual_product(data)

        if result.status:
            return result.data, 201
        return error_response(result.error, 400, code="MANUAL_PRODUCT_CREATE_ERROR", category="business_logic")
        
@api.route("/categories/all")
class PrintProductCategoriesResource(Resource):
    """Resource to fetch all product categories with classification status"""

    @api.doc(description="Fetch all product categories with their classification status")
    @api.response(200, "Categories retrieved successfully", [category_model])
    @require_role("Admin")
    def get(self):
        """ Retrieve all product categories with classification status"""
        result = PrintProductController.get_all_product_categories_with_status()

        if result.status:
            return result.data, 200
        else:
            return error_response(result.error, 500, code="CATEGORY_STATUS_FETCH_ERROR", category="system", retryable=True)

@api.route("/categories")
class PrintProductCategoriesEnabledResource(Resource):
    """Resource of fetching only enabled categories"""
    
    @api.doc(description="Fetches only enabled product categories")
    @api.response(200, "Enabled categories retrieved successfully", [category_model])
    def get(self):
        """Retrieves enabled product categories"""
      
        result = PrintProductController.get_enabled_product_categories()
        if result.status:
            return result.data, 200
        else:
            return error_response(result.error, 500, code="ENABLED_CATEGORIES_FETCH_ERROR", category="system", retryable=True)

@api.route("/categories/<int:category_id>/status")
class PrintProductCategoryStatusResource(Resource):
    """Enabled and disabling category"""

    @api.doc(description="Enable or disable a product category")
    @api.param("enabled", "Enable (true) or disable (false) the category", type=bool, required=True)
    @require_role("Admin")
    def put(self, category_id):
        """Updates category status"""
        # Get enabled from query params instead of JSON body
        enabled = request.args.get("enabled", type=lambda arg: arg.lower() == "true")
        result = PrintProductController.update_print_product_category_status(category_id, enabled)

        if result.status:
            return result.data, 200
        else:
            return error_response(result.error, 500, code="CATEGORY_STATUS_UPDATE_ERROR", category="business_logic")

@api.route("/categories/sync")
class PrintProductCategorySyncResource(Resource):
    """Resource for syncing categories from Sinalite API"""

    @api.doc(description="Manually sync new categories from Sinalite API")
    @require_role("Admin")
    def post(self):
        """Sync new categories"""
        result = PrintProductController.sync_print_product_categories()
        
        if result.status:
            return result.data, 200
        else:
            return error_response(result.error, 500, code="CATEGORY_SYNC_ERROR", category="external_api", retryable=True)

@api.route("/products/<int:category_id>")
@api.param("category_id", "The category ID of the products to retrieve")
class PrintProductByCategoryEnabledResource(Resource):
    """Resource for fetching print products by category"""

    @api.doc(description="Fetch list of print products listed by category")
    @api.response(200, "Products retrieved successfully")
    @api.response(500, "Server error")
    def get(self, category_id):
        """Retrieve print products by category"""
        result = PrintProductController.get_enabled_products_by_category(category_id)

        if result.status:
            return result.data, 200
        else:
            return error_response(result.error, 404, code="PRODUCTS_BY_CATEGORY_ERROR", category="business_logic")

@api.route("/products/<int:category_id>/all")
@api.param("category_id", "The category ID of the products to retrieve")
class PrintProductByCategoryAllResource(Resource):
    """Resource for fetching print products by category"""

    @api.doc(description="Fetch list of print products listed by category")
    @api.response(200, "Products retrieved successfully")
    @api.response(500, "Server error")
    @require_role("Admin")
    def get(self, category_id):
        """Retrieve print products by category"""

        result = PrintProductController.get_all_products_by_category(category_id)
       
        if result.status:
            return result.data, 200
        else:
            return error_response(result.error, 404, code="ALL_PRODUCTS_BY_CATEGORY_ERROR", category="business_logic")

@api.route("/products/type/<int:type_id>")
@api.param("type_id", "The product type ID of the products to retrieve")
class PrintProductByTypeResource(Resource):
    """Resource for fetching print products by product type"""

    @api.doc(description="Fetch list of print products by product type")
    @api.response(200, "Products retrieved successfully")
    @api.response(500, "Server error")
    def get(self, type_id):
        """Retrieve print products by product type"""
        result = PrintProductController.get_products_by_type(type_id)

        if result.status:
            return result.data, 200
        else:
            return error_response(result.error, 404, code="PRODUCTS_BY_TYPE_ERROR", category="business_logic")

update_category_parser = reqparse.RequestParser()
update_category_parser.add_argument("description", type=str, location="form", required=False, help="New description for the category")
update_category_parser.add_argument("image", type=FileStorage, location='files', required=False, help="New image for the category")

@api.route("/categories/<int:category_id>/update")
class PrintProductCategoryUpdateResource(Resource):
    """Resource for updating a print product category's image or description"""

    @api.doc(description="Update the description or image of a product category")
    @require_role("Admin")
    def put(self, category_id):
        """Update category image and/or description"""
        description = request.form.get("description")
        image = request.files.get("image")

        if not description and not image:
            return error_response("At least one field (description or image) must be provided", 400)

        result = PrintProductController.update_print_product_category(category_id, description, image)

        if result.status:
            return result.data, 200
        else:
            return error_response(result.error, 400, code="CATEGORY_UPDATE_ERROR", category="business_logic")

# Product Type endpoints
create_product_type_parser = reqparse.RequestParser()
create_product_type_parser.add_argument("name", type=str, location="form", required=True, help="Product type name")
create_product_type_parser.add_argument("category_id", type=int, location="form", required=True, help="Category ID this type belongs to")
create_product_type_parser.add_argument("description", type=str, location="form", required=True, help="Product type description")
create_product_type_parser.add_argument("image", type=FileStorage, location="files", required=False, help="Product type image file")

@api.route("/product-types")
class PrintProductTypesResource(Resource):
    """Resource for fetching all product types"""

    @api.doc(description="Fetch all product types")
    @api.response(200, "Product types retrieved successfully", [product_type_model])
    @api.response(500, "Server error")
    def get(self):
        """Retrieve all product types"""
        result = PrintProductController.get_all_print_product_types()

        if result.status:
            return result.data, 200
        else:
            return error_response(result.error, 500, code="PRODUCT_TYPES_FETCH_ERROR", category="system", retryable=True)

    @api.doc(description="Create a new product type")
    @api.expect(create_product_type_parser)
    @api.response(201, "Product type created successfully")
    @api.response(400, "Bad request")
    @api.response(500, "Server error")
    @require_role("Admin")
    def post(self):
        """Create a new product type"""
        args = create_product_type_parser.parse_args()
        
        data = {
            "name": args.get("name"),
            "category_id": args.get("category_id"),
            "description": args.get("description"),
            "image": args.get("image")
        }
        
        result = PrintProductController.create_print_product_type(data)

        if result.status:
            return result.data, 201
        else:
            return error_response(result.error, 400, code="PRODUCT_TYPE_CREATE_ERROR", category="business_logic")


@api.route("/product-types/ensure-defaults")
class PrintProductTypesEnsureDefaultsResource(Resource):
    """Resource for creating default product types for empty categories"""

    @api.doc(description="Ensure each category has at least one product type")
    @api.response(200, "Default product types ensured")
    @api.response(500, "Server error")
    @require_role("Admin")
    def post(self):
        """Create default product types for categories that have none"""
        result = PrintProductController.ensure_default_product_types_for_categories()

        if result.status:
            return result.data, 200
        else:
            return error_response(result.error, 500, code="ENSURE_DEFAULT_TYPES_ERROR", category="system", retryable=True)


@api.route("/categories/enable-all-when-none")
class PrintProductCategoriesEnableAllWhenNoneResource(Resource):
    """Resource for enabling all categories when currently none are enabled"""

    @api.doc(description="Enable all categories if and only if currently none are enabled")
    @api.response(200, "Categories evaluated and updated as needed")
    @api.response(500, "Server error")
    @require_role("Admin")
    def post(self):
        """Enable all categories when no category is currently enabled"""
        result = PrintProductController.enable_all_categories_if_none_enabled()

        if result.status:
            return result.data, 200
        return error_response(result.error, 500, code="ENABLE_ALL_CATEGORIES_ERROR", category="system", retryable=True)

@api.route("/product-types/category/<int:category_id>")
@api.param("category_id", "The category ID to filter product types")
class PrintProductTypesByCategoryResource(Resource):
    """Resource for fetching product types by category"""

    @api.doc(description="Fetch product types for a specific category")
    @api.response(200, "Product types for category retrieved successfully", [product_type_model])
    @api.response(500, "Server error")
    def get(self, category_id):
        """Retrieve product types for a specific category"""
        result = PrintProductController.get_product_types_by_category(category_id)

        if result.status:
            return result.data, 200
        else:
            return error_response(result.error, 500, code="PRODUCT_TYPES_BY_CATEGORY_ERROR", category="system", retryable=True)

    @api.doc(description="Create a new product type")
    @api.expect(create_product_type_parser)
    @api.response(201, "Product type created successfully")
    @api.response(400, "Bad request")
    @api.response(500, "Server error")
    @require_role("Admin")
    def post(self):
        """Create a new product type"""
        args = create_product_type_parser.parse_args()
        
        data = {
            "name": args.get("name"),
            "category_id": args.get("category_id"),
            "description": args.get("description"),
            "image": args.get("image")
        }
        
        result = PrintProductController.create_print_product_type(data)

        if result.status:
            return result.data, 201
        else:
            return error_response(result.error, 400, code="PRODUCT_TYPE_CREATE_ERROR", category="business_logic")

update_product_type_parser = reqparse.RequestParser()
update_product_type_parser.add_argument("description", type=str, location="form", required=False, help="New description for the product type")
update_product_type_parser.add_argument("image", type=FileStorage, location='files', required=False, help="New image for the product type")

@api.route("/product-types/<int:type_id>/update")
class PrintProductTypeUpdateResource(Resource):
    """Resource for updating a product type's description or image"""

    @api.doc(description="Update the description or image of a product type")
    @api.response(200, "Product type updated successfully")
    @api.response(400, "Bad request")
    @api.response(404, "Product type not found")
    @api.response(500, "Server error")
    @require_role("Admin")
    def put(self, type_id):
        """Update product type description and/or image"""
        description = request.form.get("description")
        image = request.files.get("image")

        if not description and not image:
            return error_response("At least one field (description or image) must be provided", 400)

        result = PrintProductController.update_print_product_type(type_id, description, image)

        if result.status:
            return result.data, 200
        else:
            return error_response(result.error, 400, code="PRODUCT_TYPE_UPDATE_ERROR", category="business_logic")

@api.route("/product-types/<int:type_id>/delete")
class PrintProductTypeDeleteResource(Resource):
    """Resource for deleting a product type"""

    @api.doc(description="Delete a product type")
    @api.response(200, "Product type deleted successfully")
    @api.response(404, "Product type not found")
    @api.response(400, "Cannot delete: Product type in use")
    @api.response(500, "Server error")
    @require_role("Admin")
    def delete(self, type_id):
        """Delete a product type"""
        result = PrintProductController.delete_print_product_type(type_id)

        if result.status:
            return result.data, 200
        else:
            if "not found" in result.error.lower():
                return error_response(result.error, 404, code="PRODUCT_TYPE_NOT_FOUND", category="business_logic")
            elif "in use" in result.error.lower():
                return error_response(result.error, 400, code="PRODUCT_TYPE_IN_USE", category="business_logic")
            else:
                return error_response(result.error, 500, code="PRODUCT_TYPE_DELETE_ERROR", category="system", retryable=True)

# Product classification endpoints
assign_type_parser = reqparse.RequestParser()
assign_type_parser.add_argument("type_id", type=int, location="json", required=True, help="Product Type ID to assign")

@api.route("/products/<int:product_id>/assign-type")
class PrintProductAssignTypeResource(Resource):
    """Resource for assigning a product to a product type"""

    @api.doc(description="Assign a product to a product type")
    @api.expect(assign_type_parser)
    @api.response(200, "Product assigned successfully")
    @api.response(400, "Bad request")
    @api.response(404, "Product or product type not found")
    @api.response(500, "Server error")
    @require_role("Admin")
    def put(self, product_id):
        """Assign product to product type"""
        args = assign_type_parser.parse_args()
        type_id = args.get("type_id")
        
        if not type_id:
            return error_response("type_id is required", 400)
        
        result = PrintProductController.assign_product_to_type(product_id, type_id)

        if result.status:
            return result.data, 200
        else:
            if "not found" in result.error.lower():
                return error_response(result.error, 404, code="PRODUCT_OR_TYPE_NOT_FOUND", category="business_logic")
            else:
                return error_response(result.error, 400, code="PRODUCT_ASSIGN_TYPE_ERROR", category="business_logic")

@api.route("/products/<int:product_id>/unassign-type")
class PrintProductUnassignTypeResource(Resource):
    """Resource for unassigning a product from its product type"""

    @api.doc(description="Unassign a product from its product type")
    @api.response(200, "Product unassigned successfully")
    @api.response(404, "Product not found")
    @api.response(500, "Server error")
    @require_role("Admin")
    def put(self, product_id):
        """Unassign product from product type"""
        result = PrintProductController.unassign_product_from_type(product_id)

        if result.status:
            return result.data, 200
        else:
            if "not found" in result.error.lower():
                return error_response(result.error, 404, code="PRODUCT_NOT_FOUND", category="business_logic")
            else:
                return error_response(result.error, 500, code="PRODUCT_UNASSIGN_TYPE_ERROR", category="system", retryable=True)

@api.route("/products/<int:product_id>/update")
class PrintProductUpdateResource(Resource):
    """Resource for updating a product's description or image"""

    @api.doc(description="Update the description or image of a product")
    @api.response(200, "Product updated successfully")
    @api.response(400, "Bad request")
    @api.response(404, "Product not found")
    @api.response(500, "Server error")
    @require_role("Admin")
    def put(self, product_id):
        """Update product description and/or image"""
        description = request.form.get("description")
        image = request.files.get("image")

        if not description and not image:
            return error_response("At least one field (description or image) must be provided", 400)
        
        result = PrintProductController.update_print_product(product_id, description, image)

        if result.status:
            return result.data, 200
        else:
            if "not found" in result.error.lower():
                return error_response(result.error, 404, code="PRODUCT_NOT_FOUND", category="business_logic")
            else:
                return error_response(result.error, 400, code="PRODUCT_UPDATE_ERROR", category="business_logic")

@api.route("/products/<int:product_id>/sizes")
class PrintProductSizesResource(Resource):
    """Resource for editing a store-priced product's sizes and prices"""

    @api.doc(description="Replace the sizes and prices of a store-priced product")
    @api.response(200, "Sizes updated successfully")
    @api.response(400, "Bad request")
    @api.response(404, "Product not found")
    @require_role("Admin")
    def put(self, product_id):
        data = request.get_json(silent=True)
        sizes = data.get("sizes") if isinstance(data, dict) else None
        result = PrintProductController.update_product_sizes(product_id, sizes)

        if result.status:
            return result.data, 200
        if "not found" in result.error.lower():
            return error_response(result.error, 404, code="PRODUCT_NOT_FOUND", category="business_logic")
        return error_response(result.error, 400, code="PRODUCT_SIZES_UPDATE_ERROR", category="business_logic")

@api.route("/categories/<int:category_id>/classification-status")
class PrintProductCategoryClassificationStatusResource(Resource):
    """Resource for checking if all products in a category are classified"""

    @api.doc(description="Check if all products in a category are classified to product types")
    @api.response(200, "Classification status retrieved successfully")
    @api.response(500, "Server error")
    @require_role("Admin")
    def get(self, category_id):
        """Check product classification status for a category"""
        result = PrintProductController.are_all_products_classified(category_id)

        if result.status:
            return result.data, 200
        else:
            return error_response(result.error, 500, code="CATEGORY_CLASSIFICATION_STATUS_ERROR", category="system", retryable=True)

@api.route("/vendors")
class PrintProductVendorsResource(Resource):
    """Resource for retrieving all vendors"""

    @api.doc(description="Get all vendors")
    @api.response(200, "Vendors retrieved successfully")
    @api.response(500, "Server error")
    @require_role("Admin")
    def get(self):
        """Get all vendors"""
        result = PrintProductController.get_all_vendors()

        if result.status:
            return result.data, 200
        else:
            return error_response(result.error, 500, code="VENDORS_FETCH_ERROR", category="system", retryable=True)

@api.route("/categories/<int:category_id>/sync-products")
class PrintProductSyncResource(Resource):
    """Resource for syncing products from Sinalite API for a given category"""

    @api.doc(description="Sync products from Sinalite API for a specific category")
    @api.response(200, "Products synced successfully")
    @api.response(401, "Unauthorized")
    @api.response(403, "Forbidden")
    @api.response(404, "Category not found")
    @api.response(500, "Server error")
    @require_role('Admin')
    def post(self, category_id):
        """Sync products from Sinalite API for a category"""
        result = PrintProductController.sync_print_products(category_id)

        if result.status:
            return result.data, 200
        else:
            if "not found" in result.error.lower():
                return error_response(result.error, 404, code="CATEGORY_NOT_FOUND", category="business_logic")
            else:
                return error_response(result.error, 500, code="PRODUCT_SYNC_ERROR", category="external_api", retryable=True)