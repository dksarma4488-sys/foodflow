"""Create FoodFlow DynamoDB tables and required GSIs.

Run with a provisioning identity allowed to create/update DynamoDB tables.
The EC2 application role should not include table-creation permissions.
"""
import os
import time

import boto3
from botocore.exceptions import ClientError


def main():
    region = os.environ.get("AWS_REGION", "us-east-1")
    dynamodb = boto3.client("dynamodb", region_name=region)
    tables = [
        {"TableName": os.environ.get("USERS_TABLE", "Users"),
         "KeySchema": [{"AttributeName": "user_id", "KeyType": "HASH"}],
         "AttributeDefinitions": [{"AttributeName": "user_id", "AttributeType": "S"}, {"AttributeName": "email", "AttributeType": "S"}],
         "GlobalSecondaryIndexes": [{"IndexName": "EmailIndex", "KeySchema": [{"AttributeName": "email", "KeyType": "HASH"}], "Projection": {"ProjectionType": "ALL"}}]},
        {"TableName": os.environ.get("RESTAURANTS_TABLE", "Restaurants"),
         "KeySchema": [{"AttributeName": "restaurant_id", "KeyType": "HASH"}],
         "AttributeDefinitions": [{"AttributeName": "restaurant_id", "AttributeType": "S"}]},
        {"TableName": os.environ.get("MENU_ITEMS_TABLE", "MenuItems"),
         "KeySchema": [{"AttributeName": "item_id", "KeyType": "HASH"}],
         "AttributeDefinitions": [{"AttributeName": "item_id", "AttributeType": "S"}, {"AttributeName": "restaurant_id", "AttributeType": "S"}],
         "GlobalSecondaryIndexes": [{"IndexName": "RestaurantIndex", "KeySchema": [{"AttributeName": "restaurant_id", "KeyType": "HASH"}], "Projection": {"ProjectionType": "ALL"}}]},
        {"TableName": os.environ.get("ORDERS_TABLE", "Orders"),
         "KeySchema": [{"AttributeName": "order_id", "KeyType": "HASH"}],
         "AttributeDefinitions": [{"AttributeName": "order_id", "AttributeType": "S"}, {"AttributeName": "user_id", "AttributeType": "S"}, {"AttributeName": "restaurant_id", "AttributeType": "S"}, {"AttributeName": "created_at", "AttributeType": "S"}],
         "GlobalSecondaryIndexes": [
             {"IndexName": "UserOrdersIndex", "KeySchema": [{"AttributeName": "user_id", "KeyType": "HASH"}, {"AttributeName": "created_at", "KeyType": "RANGE"}], "Projection": {"ProjectionType": "ALL"}},
             {"IndexName": "RestaurantOrdersIndex", "KeySchema": [{"AttributeName": "restaurant_id", "KeyType": "HASH"}, {"AttributeName": "created_at", "KeyType": "RANGE"}], "Projection": {"ProjectionType": "ALL"}},
         ]},
    ]
    for table in tables:
        try:
            dynamodb.create_table(**table, BillingMode="PAY_PER_REQUEST")
            print(f"Created {table['TableName']}")
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "ResourceInUseException":
                raise
            print(f"Already exists: {table['TableName']} (existing schema/indexes are not changed)")
    for table in tables:
        dynamodb.get_waiter("table_exists").wait(TableName=table["TableName"])
        print(f"Ready: {table['TableName']}")


if __name__ == "__main__":
    main()
