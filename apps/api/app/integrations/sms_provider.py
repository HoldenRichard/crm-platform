from __future__ import annotations
from dataclasses import dataclass

@dataclass(frozen=True)
class SendResult:
    provider_msg_id: str

class SmsProvider:
    def send_sms(self, to_phone: str, from_phone: str, body: str) -> SendResult:
        raise NotImplementedError
