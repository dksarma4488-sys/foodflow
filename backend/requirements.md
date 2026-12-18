# Product Requirements

## Purpose
Build a working, responsive food-delivery demonstration using Flask, with a local mock mode and optional AWS integration suitable for a college project and future expansion.

## Customer experience
- Register and sign in with name, email, phone, password, and address; passwords are Werkzeug-hashed, sessions are protected, logout works, and customers can view/update their profile.
- Browse restaurants with image, cuisine, rating, address, delivery estimate, and active status. Browse/search/filter menu items with description, price, availability, and category.
- Add available items from one restaurant to the cart, change quantities/remove items, and see subtotal, delivery fee, and total. Keep checkout validation on the server.
- Place an order with an idempotency token, persisted order summary, delivery address, and timestamps. View order history and a detail/tracking view with Placed, Confirmed, Preparing, Out for Delivery, and Delivered stages. Tracking is explicitly simulated; it is not GPS/live courier location.

## Administrator experience
- Role-based admin dashboard with customer, restaurant, menu-item, and order counts; recent orders; and basic order analytics.
- Admins can view/manage customers, add/edit/deactivate restaurants, add/edit/delete menu items, inspect orders, and advance order status. Customers cannot access admin endpoints.

## Data and integrations
- Mock mode is the default, runnable without AWS, and persists demo data locally. Include 5 restaurants, 5 food categories, 20 menu items, 3 sample customers and sample orders.
- AWS mode uses Boto3 and EC2 instance-profile credentials, DynamoDB Users/Restaurants/MenuItems/Orders tables, efficient queries, validation, and conditional order writes. Orders GSIs support queries by customer and restaurant.
- SNS topic `FoodDeliveryNotifications` receives order-created and status-change events. Notification failures after persistence must not make the order appear unsuccessful. SNS email subscriptions require the subscriber to confirm.
- Provide scoped IAM policy guidance, EC2/Gunicorn/Nginx/HTTPS deployment instructions, and environment-based configuration. Never hardcode AWS keys.

## Security, quality, and compatibility
- Include CSRF protection, secure password hashing, cookie flags (`HttpOnly`, `SameSite=Lax` for local HTTP and `SameSite=None; Secure` for embedded HTTPS Preview/production), role checks, server-side input validation, safe errors, and duplicate-order protection.
- Responsive desktop/mobile UI with orange, white, and dark palette, working links/buttons, accessible semantics, and reduced-motion support.
- Automated tests cover auth, browsing/search, cart, checkout/order placement, order status, admin access controls, notification behavior where testable, and major validation paths.
- Provide `requirements.txt`, full source, README, and a route manifest. No real payment processing or GPS tracking is represented as live functionality.
