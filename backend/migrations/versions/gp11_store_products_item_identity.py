"""Store-priced products with per-size prices, and unambiguous item product identity.

Revision ID: gp11_store_products_item_identity
Revises: gp10_sinalite_fulfillment

* print_products.pricing_source ('sinalite' | 'store'); every existing row stays 'sinalite'.
* print_product_sizes: one price per size for store-priced products.
* cart_items / order_items gain print_product_id (internal products.id). Existing rows
  stay NULL on purpose: their product_id cannot be proven to be a vendor id or an
  internal id, so product_identity.resolve_item_product refuses ambiguous ones.
* cart_items / order_items.product_id becomes nullable (store products have no vendor id),
  guarded by a CHECK that every row still names a product one way or the other.
"""

from alembic import op
import sqlalchemy as sa


revision = "gp11_store_products_item_identity"
down_revision = "gp10_sinalite_fulfillment"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "print_products",
        sa.Column("pricing_source", sa.String(20), nullable=False, server_default="sinalite"),
    )
    op.create_check_constraint(
        "ck_print_products_pricing_source",
        "print_products",
        "pricing_source IN ('sinalite', 'store')",
    )

    op.create_table(
        "print_product_sizes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("print_products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("price", sa.Numeric(10, 2), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("product_id", "name", name="uq_print_product_sizes_product_name"),
        sa.CheckConstraint("price > 0", name="ck_print_product_sizes_price_positive"),
    )
    op.create_index("ix_print_product_sizes_product_id", "print_product_sizes", ["product_id"])

    for table in ("cart_items", "order_items"):
        op.add_column(
            table,
            sa.Column(
                "print_product_id",
                sa.Integer(),
                sa.ForeignKey("print_products.id", ondelete="SET NULL", name=f"fk_{table}_print_product_id"),
                nullable=True,
            ),
        )
        op.alter_column(table, "product_id", existing_type=sa.Integer(), nullable=True)
        op.create_check_constraint(
            f"ck_{table}_has_product",
            table,
            "product_id IS NOT NULL OR print_product_id IS NOT NULL",
        )


def downgrade():
    for table in ("order_items", "cart_items"):
        op.drop_constraint(f"ck_{table}_has_product", table, type_="check")
        # Rows without a vendor product id (store products) cannot satisfy NOT NULL.
        # Never delete them to make the downgrade pass; stop and let a person decide.
        op.execute(
            "DO $$ BEGIN "
            f"IF EXISTS (SELECT 1 FROM {table} WHERE product_id IS NULL) THEN "
            f"RAISE EXCEPTION 'Cannot downgrade: {table} has store-priced rows with no vendor product id'; "
            "END IF; END $$;"
        )
        op.alter_column(table, "product_id", existing_type=sa.Integer(), nullable=False)
        op.drop_column(table, "print_product_id")

    op.drop_index("ix_print_product_sizes_product_id", table_name="print_product_sizes")
    op.drop_table("print_product_sizes")
    op.drop_constraint("ck_print_products_pricing_source", "print_products", type_="check")
    op.drop_column("print_products", "pricing_source")
