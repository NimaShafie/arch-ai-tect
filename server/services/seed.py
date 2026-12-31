# server/services/seed.py
"""Seed a sample project so a fresh instance demonstrates the full workflow
immediately instead of showing an empty state. Idempotent and LLM-free."""
from __future__ import annotations

import json

from sqlmodel import select

from server.db import get_session
from server.models import Project

DEMO_SLUG = "demo-order-processing"
DEMO_NAME = "Demo — Order Processing"

# A complete, hand-authored brief — the same shape "Interpret with AI" produces —
# so the demo project renders real package docs without any LLM configured.
DEMO_BRIEF = {
    "project_name": DEMO_NAME,
    "summary": (
        "An event-driven order-processing service for a small e-commerce store. "
        "Customers place orders, payments are authorised, inventory is reserved, "
        "and fulfilment is notified — each step emitting events for observability."
    ),
    "domain": "E-commerce",
    "actors": [
        {"name": "Customer", "type": "person", "description": "Places and tracks orders"},
        {"name": "Store Admin", "type": "person", "description": "Manages catalog and fulfilment"},
        {"name": "Payment Gateway", "type": "external_service", "description": "Authorises and captures payments"},
        {"name": "Warehouse System", "type": "external_service", "description": "Reserves stock and ships orders"},
    ],
    "primary_flows": [
        {
            "name": "Place order",
            "description": "A customer submits a cart and receives an order confirmation.",
            "steps": [
                "Customer submits cart",
                "Service validates items and pricing",
                "Payment is authorised via the gateway",
                "Inventory is reserved",
                "Order confirmation is returned and an OrderPlaced event is emitted",
            ],
        },
        {
            "name": "Fulfil order",
            "description": "A confirmed order is shipped and the customer is notified.",
            "steps": [
                "Warehouse picks and packs the order",
                "Shipment is created and tracking is recorded",
                "Customer is notified and the order is marked shipped",
            ],
        },
    ],
    "functional_requirements": [
        {"id": "FR-001", "title": "Order creation", "description": "The system shall accept an order with one or more line items and return a unique order id."},
        {"id": "FR-002", "title": "Payment authorisation", "description": "The system shall authorise payment before reserving inventory and shall not confirm an order on authorisation failure."},
        {"id": "FR-003", "title": "Inventory reservation", "description": "The system shall reserve stock for each confirmed order and release it if the order is cancelled."},
        {"id": "FR-004", "title": "Order status tracking", "description": "The system shall expose the current status (placed, paid, shipped, cancelled) for any order id."},
    ],
    "non_functional_requirements": {
        "performance": ["Order placement p95 < 300ms excluding gateway latency"],
        "security": ["OAuth2 for the admin API", "PCI-compliant handling of payment data (no PANs stored)"],
        "scalability": ["Horizontally scalable stateless API", "Event bus absorbs fulfilment spikes"],
        "availability": ["99.9% monthly uptime for order placement"],
        "observability": ["Structured logs", "An event emitted at each state transition"],
    },
    "technical_preferences": {
        "frontend": ["React storefront (out of scope for this service)"],
        "backend": ["Python/FastAPI", "Async workers"],
        "data_storage": ["PostgreSQL for orders", "Redis for idempotency keys"],
        "infrastructure": ["Containers", "A managed message broker (e.g. SNS/SQS or RabbitMQ)"],
    },
    "integration_points": [
        {"name": "Payment Gateway", "type": "external_api", "description": "Authorise/capture payments", "protocol": "REST"},
        {"name": "Warehouse System", "type": "message_queue", "description": "Reservation and shipment events", "protocol": "AMQP"},
    ],
}


def seed_demo_project(force: bool = False) -> bool:
    """Create the demo project (DB row + brief.json + package docs) if absent.

    Returns True if it created or recreated the project, False if it was already
    present and `force` was not set. Never raises on "already exists".
    """
    with get_session() as session:
        existing = session.exec(select(Project).where(Project.slug == DEMO_SLUG)).first()
        if existing and not force:
            return False
        if not existing:
            session.add(Project(slug=DEMO_SLUG, name=DEMO_NAME, nav_title=DEMO_NAME))
            session.commit()

    # Imported lazily: these helpers live in the router module, which pulls in
    # the rest of the app — importing at call time keeps this module light.
    from server.routers.brief import _brief_path, _create_package_scaffolds

    brief_path = _brief_path(DEMO_SLUG)
    brief_path.parent.mkdir(parents=True, exist_ok=True)
    brief_path.write_text(
        json.dumps(DEMO_BRIEF, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    _create_package_scaffolds(DEMO_SLUG, DEMO_BRIEF)
    return True
