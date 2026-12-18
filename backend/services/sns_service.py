"""Best-effort SNS event publishing; persistence is authoritative for orders."""
import json
import logging

from flask import current_app

logger = logging.getLogger(__name__)


def publish_order_event(order, event_type):
    if current_app.config["DATA_BACKEND"] != "aws":
        logger.info("Mock SNS event: %s for order %s", event_type, order.get("order_id"))
        return {"sent": False, "mode": "mock"}
    topic_arn = current_app.config.get("SNS_TOPIC_ARN", "").strip()
    if not topic_arn:
        logger.warning("SNS_TOPIC_ARN is not configured; order %s remains saved without notification", order.get("order_id"))
        return {"sent": False, "mode": "aws", "reason": "topic_not_configured"}
    try:
        import boto3
        client = boto3.client("sns", region_name=current_app.config["AWS_REGION"],
                              endpoint_url=current_app.config.get("AWS_ENDPOINT_URL") or None)
        event = {
            "event": event_type,
            "order_id": order.get("order_id"),
            "status": order.get("order_status"),
            "restaurant": order.get("restaurant_name"),
            "created_at": order.get("created_at"),
        }
        client.publish(
            TopicArn=topic_arn,
            Subject=f"FoodFlow: {event_type} — order {order.get('order_id', '')[:10]}",
            Message=json.dumps(event, default=str),
            MessageAttributes={"event_type": {"DataType": "String", "StringValue": event_type}},
        )
        return {"sent": True, "mode": "aws"}
    except Exception:
        logger.exception("SNS publish failed after order persistence; order %s is still successful", order.get("order_id"))
        return {"sent": False, "mode": "aws", "reason": "publish_failed"}
