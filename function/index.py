import json
import datetime

def handler(event, context):
    body = event.get("body", "{}")
    try:
        payload = json.loads(body) if isinstance(body, str) else body
    except Exception:
        payload = {"raw": str(body)}

    timestamp = datetime.datetime.utcnow().isoformat()
    print(f"[{timestamp}] SERVERLESS EVENT RECEIVED: {json.dumps(payload, ensure_ascii=False)}")

    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps({"status": "processed", "timestamp": timestamp})
    }
