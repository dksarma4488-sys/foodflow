# FoodFlow — Next-Gen Online Food Delivery Platform

A responsive, server-rendered Flask prototype for browsing neighbourhood restaurants, adding food to a basket, placing orders, tracking simulated status, and managing the catalog through an administrator dashboard. The interface combines Bootstrap 5 with a project-specific responsive design system. The default **mock mode runs without AWS** and persists demo data locally. Optional AWS mode uses Boto3, DynamoDB and SNS, with the EC2 instance profile for temporary credentials.

> **Prototype scope:** checkout is pay-on-delivery simulation only. Order progress is a timed simulation in mock mode, not courier GPS or live location. SNS email delivery works only after the AWS topic and email subscription are configured and the address is confirmed. Before a production launch, replace public demo accounts, review threat models and operational controls, and load-test your chosen AWS design.

## Features

| Area | Included |
|---|---|
| Customer accounts | Registration, password hashing, login/logout, session cookies, profile and delivery address |
| Restaurant discovery | Five sample restaurants, cuisines, ratings, delivery estimates, search and category filters |
| Menu | Twenty dishes across five categories, availability, descriptions, photos and search |
| Basket and checkout | Single-restaurant cart, quantity changes, server-priced totals, delivery fee and idempotent order ID |
| Order tracking | History, receipt, five requested stages and a visible simulation/no-GPS disclosure |
| Administration | Customer controls; restaurant and menu CRUD; order queue, sequential status updates and basic counts/revenue |
| AWS | DynamoDB repositories, user/menu/order GSIs, conditional order writes, best-effort SNS events and least-privilege IAM example |
| Security | Werkzeug hashes, Flask-WTF CSRF, secure cookies, role checks, server validation, environment-based configuration and safe errors |

## Architecture

```mermaid
flowchart LR
  B[Customer browser] -->|HTML forms / HTTPS| F[Flask + Jinja]
  F --> R[Routes: auth / customer / orders / admin]
  R --> S[Service layer]
  S -->|DATA_BACKEND=mock| M[Local JSON demo repository]
  S -->|DATA_BACKEND=aws| D[(DynamoDB)]
  S -->|best effort| N[SNS FoodDeliveryNotifications]
  I[EC2 instance profile] -. temporary IAM credentials .-> S
  F -->|Gunicorn behind Nginx| EC2[Amazon Linux EC2]
```

Mock data lives in `instance/food_delivery.json` (created on first request; intentionally excluded from Git). AWS mode uses these tables and indexes:

| Table | Partition key | Indexes |
|---|---|---|
| `Users` | `user_id` | `EmailIndex` on `email` for sign-in/duplicate checks |
| `Restaurants` | `restaurant_id` | None |
| `MenuItems` | `item_id` | `RestaurantIndex` on `restaurant_id` |
| `Orders` | `order_id` | `UserOrdersIndex` on `user_id` + `created_at`; `RestaurantOrdersIndex` on `restaurant_id` + `created_at` |

`deploy/create_tables.py` creates these tables with on-demand capacity. Provision tables with a dedicated setup identity; the EC2 role in `deploy/iam-policy.json` is only for runtime access and intentionally has no `CreateTable` permission.

## Project structure

```text
foodflow/
├── app.py                    # Flask app factory, CSRF, filters and route manifest
├── Dockerfile                # Optional non-root Gunicorn container entrypoint
├── config.py                 # Environment-based configuration
├── requirements.txt
├── routes/                   # Authentication, customer, admin and order endpoints
├── services/                 # Mock/DynamoDB repository and best-effort SNS publisher
├── templates/                 # Responsive customer, tracking and admin pages
├── static/css/style.css       # Food-forward responsive design system
├── static/js/script.js        # Menu, notice and simulated tracking interactions
├── static/images/             # Project-local food photography
├── static/images/ASSET_SOURCES.md # Attribution and source notes for bundled photos
├── deploy/                    # DynamoDB, IAM trust/runtime policy, systemd and Nginx examples
├── scripts/seed_demo.py       # Explicit sample-data seeder (AWS demo use only)
├── scripts/create_admin.py    # Hidden-password, interactive admin bootstrap
└── tests/test_app.py          # Auth, browsing, cart, checkout, tracking and RBAC tests
```

## Project structure

```text
foodflow/
├── frontend/
│   ├── templates/             # Jinja HTML pages
│   └── static/                # CSS, JavaScript and images
├── backend/
│   ├── app.py                 # Flask application entry point
│   ├── config.py              # Environment-based configuration
│   ├── routes/                # Authentication, customer, admin and order endpoints
│   ├── services/              # Mock/AWS persistence and SNS adapters
│   ├── tests/                 # Application tests
│   ├── deploy/                # AWS, systemd and Nginx deployment files
│   ├── scripts/               # Admin and demo-data scripts
│   ├── requirements.txt
│   └── Dockerfile
└── README.md
```

## Run locally

From the `foodflow` project directory:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # optional; edit local values, never commit .env
set -a && source .env && set +a
python app.py
```

The Flask app is configured to serve templates and static assets from the sibling `frontend/` folder. The backend runs in mock mode by default. Open `http://127.0.0.1:3000`.

## Docker

Build from the `foodflow` project directory (the build context must include both folders):

```bash
docker build -f backend/Dockerfile -t foodflow .
```

