"""
Order model and input validation.
"""

import re
from dataclasses import dataclass, asdict
from typing import Optional

STATUS_PENDING = "Pending"
STATUS_PROCESSED = "Processed"

MIN_ORDER_ID = 1
MAX_ORDER_ID = 99999
MAX_QUANTITY = 1000
MAX_AMOUNT = 10_000_000

NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z .'\-]*$")


@dataclass
class Order:
    order_id: int
    customer_name: str
    product_name: str
    quantity: int
    total_amount: float
    status: str = STATUS_PENDING
    created_at: str = ""
    processed_at: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        return cls(
            order_id=row["order_id"],
            customer_name=row["customer_name"],
            product_name=row["product_name"],
            quantity=row["quantity"],
            total_amount=row["total_amount"],
            status=row["status"],
            created_at=row["created_at"],
            processed_at=row["processed_at"],
        )

    def to_dict(self):
        return asdict(self)


class ValidationError(Exception):
    """Raised when submitted order data is invalid. `fields` maps field -> message."""

    def __init__(self, fields):
        super().__init__("Please correct the highlighted fields.")
        self.fields = fields


def _text(data, key):
    value = data.get(key)
    return " ".join(str(value).split()) if value is not None else ""


def validate_order_input(data):
    """Check and clean raw form data. Returns a dict of clean values
    or raises ValidationError listing every problem found."""
    errors = {}
    clean = {}

    # Order ID is optional - left blank, one is generated
    raw_id = _text(data, "order_id")
    if raw_id == "":
        clean["order_id"] = None
    elif not raw_id.isdigit():
        errors["order_id"] = "Order ID must be a whole number."
    else:
        order_id = int(raw_id)
        if not MIN_ORDER_ID <= order_id <= MAX_ORDER_ID:
            errors["order_id"] = f"Order ID must be between {MIN_ORDER_ID} and {MAX_ORDER_ID}."
        else:
            clean["order_id"] = order_id

    customer = _text(data, "customer_name")
    if len(customer) < 2 or len(customer) > 60:
        errors["customer_name"] = "Customer name must be 2 to 60 characters."
    elif not NAME_PATTERN.match(customer):
        errors["customer_name"] = "Use letters, spaces, apostrophes, dots or hyphens only."
    else:
        clean["customer_name"] = customer

    product = _text(data, "product_name")
    if len(product) < 2 or len(product) > 80:
        errors["product_name"] = "Product name must be 2 to 80 characters."
    else:
        clean["product_name"] = product

    raw_qty = _text(data, "quantity")
    if not raw_qty.isdigit() or not 1 <= int(raw_qty) <= MAX_QUANTITY:
        errors["quantity"] = f"Quantity must be a whole number from 1 to {MAX_QUANTITY}."
    else:
        clean["quantity"] = int(raw_qty)

    raw_amount = _text(data, "total_amount").replace(",", "")
    try:
        amount = float(raw_amount)
        if amount != amount or amount in (float("inf"), float("-inf")):
            raise ValueError
        if amount <= 0:
            errors["total_amount"] = "Total amount must be greater than zero."
        elif amount > MAX_AMOUNT:
            errors["total_amount"] = "Total amount is too large."
        elif round(amount, 2) != amount:
            errors["total_amount"] = "Use at most two decimal places."
        else:
            clean["total_amount"] = amount
    except ValueError:
        errors["total_amount"] = "Enter a valid amount, for example 1499.50."

    if errors:
        raise ValidationError(errors)
    return clean
