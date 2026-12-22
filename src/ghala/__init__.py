"""Official Python SDK for Ghala: SMS, WhatsApp, one-time codes, contacts and wallet."""

from ._version import VERSION
from .client import DEFAULT_BASE_URL, AsyncGhala, Ghala
from .errors import (
    GhalaAuthenticationError,
    GhalaError,
    GhalaRateLimitError,
    GhalaWebhookVerificationError,
    RateLimit,
)
from .models import Contact, LedgerEntry, Loose, Message, Meta, OtpSent, OtpVerified, SendResult, WalletBalance
from .pagination import AsyncPage, Page
from .webhooks import WebhookEvent, verify_webhook

__version__ = VERSION

__all__ = [
    "AsyncGhala",
    "AsyncPage",
    "Contact",
    "DEFAULT_BASE_URL",
    "Ghala",
    "GhalaAuthenticationError",
    "GhalaError",
    "GhalaRateLimitError",
    "GhalaWebhookVerificationError",
    "LedgerEntry",
    "Loose",
    "Message",
    "Meta",
    "OtpSent",
    "OtpVerified",
    "Page",
    "RateLimit",
    "SendResult",
    "VERSION",
    "WalletBalance",
    "WebhookEvent",
    "verify_webhook",
]
