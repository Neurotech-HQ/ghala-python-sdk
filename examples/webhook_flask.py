"""GHALA_WEBHOOK_SECRET=whsec_... flask --app examples/webhook_flask run"""

import os

from flask import Flask, request

from ghala import GhalaWebhookVerificationError, verify_webhook

app = Flask(__name__)


@app.post("/webhooks/ghala")
def ghala_webhook():
    try:
        # request.get_data() is the exact bytes received. Never parse and re-encode them before this call.
        event = verify_webhook(request.get_data(), request.headers, os.environ["GHALA_WEBHOOK_SECRET"])
    except GhalaWebhookVerificationError:
        return "", 400
    print(event.type, event.id, event.delivery_id)
    return "", 204
