from __future__ import annotations

from app.integrations.sms_provider import SmsProvider, SendResult
from app.settings import settings


class TwilioSmsProvider(SmsProvider):
    def send_sms(self, to_phone: str, from_phone: str, body: str) -> SendResult:
        if settings.sms_provider.lower() == "stub":
            fake_id = f"stub-{abs(hash((to_phone, body))) % 10**12}"
            return SendResult(provider_msg_id=fake_id)

        from twilio.rest import Client
        client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
        message = client.messages.create(
            to=to_phone,
            from_=from_phone,
            body=body,
        )
        return SendResult(provider_msg_id=message.sid)


def validate_twilio_signature(url: str, params: dict, signature: str) -> bool:
    """Returns True if the request genuinely came from Twilio."""
    from twilio.request_validator import RequestValidator
    validator = RequestValidator(settings.twilio_auth_token)
    return validator.validate(url, params, signature)
