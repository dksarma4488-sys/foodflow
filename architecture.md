# Architecture and Design

## Architecture

The application is a modular Python 3 / Flask prototype with server-rendered Jinja templates and progressively enhanced JavaScript. Flask serves customer, authentication, checkout, order-tracking, and administrator routes. A repository/service layer owns persistence: the default `mock` provider stores JSON under `instance/` for an immediately demonstrable local prototype; the optional `aws` provider uses Boto3 and the EC2 instance profile to query and mutate DynamoDB and publish order events to SNS. No AWS credentials are embedded in source. The session cart is isolated by session, order creation uses idempotency keys, and service failures are translated into safe user-facing errors.

DynamoDB tables are Users, Restaurants, MenuItems, and Orders. The Orders table uses `order_id` as the partition key and GSIs on `user_id` + `created_at` and `restaurant_id` + `created_at`. DynamoDB conditional writes prevent duplicate order IDs. SNS notification errors are recorded/logged without falsely reversing a successfully persisted order. A lightweight background-free simulated order progression demonstrates the five requested stages and is clearly labeled as simulation rather than GPS tracking.

The deployment target is a Linux EC2 instance with Gunicorn behind Nginx and HTTPS termination. Production configuration is environment-based, uses secure cookies, CSRF protection, password hashing, server-side validation, and role checks. The included IAM policy scopes DynamoDB actions to the four named tables and their indexes and SNS publish to the configured topic.

## Project structure

- `app.py`: app factory, configuration, CSRF/session settings, and route registration.
- `config.py`: environment-driven settings.
- `routes/`: authentication, customer, admin, and order workflows.
- `services/`: mock/AWS persistence and SNS adapters.
- `templates/`: shared layout and responsive page templates.
- `static/css/style.css`, `static/js/script.js`, `static/images/`: responsive presentation, interactions, and food photos.
- `tests/`: workflow and access-control tests.
- `deploy/`: least-privilege IAM policy and Nginx/systemd examples.
- `README.md`: local run, AWS setup, testing, and EC2 deployment instructions.

## Design

Three design directions considered: **editorial market** (0.06 probability), **neo-bistro warmth** (0.05), and **minimal delivery utility** (0.04). Chosen: editorial market with the user's requested orange, white, and dark palette.

- **Design Movement:** Contemporary food-market editorial, balancing lively menu photography with crisp utility.
- **Core Principles:** appetizing but uncluttered; fast scanning; clear price and delivery information; accessible mobile-first interactions.
- **Color Philosophy:** vivid orange signals appetite and action; cream-white creates a warm canvas; ink-charcoal anchors navigation and important details.
- **Layout Paradigm:** a left-aligned editorial hero with compact category rail and horizontally rich restaurant rows, followed by focused menu/order panels.
- **Signature Elements:** orange pill CTAs; cream cards with subtle outlines; oversized serif display headlines paired with compact sans-serif labels.
- **Interaction Philosophy:** immediate, reversible cart actions with quantity feedback and clear order-state explanations.
- **Animation:** short opacity/translate entrance for content and restrained hover lift; respect reduced-motion preferences; no animation required to use controls.
- **Typography System:** `DM Sans` for interface and `DM Serif Display` for headlines, with system fallbacks and strong contrast.
- **Brand Essence:** thoughtful neighborhood delivery for people who want a good meal without the wait; warm, assured, hungry.
- **Brand Voice:** short, food-forward, practical headlines and clear service cues. Example: “Good food, on its way.” “The little details make dinner.”
- **Wordmark & Logo:** bold `crumb` lowercase wordmark with a small orange four-point spark/plate mark, composed in CSS.
- **Signature Brand Color:** market orange `#F26A3D`.
