import logging
from abc import ABC, abstractmethod

from notification_service.models import Channel

logger = logging.getLogger(__name__)


class SendProvider(ABC):
    @abstractmethod
    def send(self, patient_id: str, payload: dict) -> bool:
        pass


class SmsSender(SendProvider):
    def send(self, patient_id: str, payload: dict) -> bool:
        logger.info("[SMS] Sending to patient %s: %s", patient_id, payload)
        return True


class EmailSender(SendProvider):
    def send(self, patient_id: str, payload: dict) -> bool:
        logger.info("[EMAIL] Sending to patient %s: %s", patient_id, payload)
        return True


class PushSender(SendProvider):
    def send(self, patient_id: str, payload: dict) -> bool:
        logger.info("[PUSH] Sending to patient %s: %s", patient_id, payload)
        return True


class SendProviderFactory:
    def __init__(self):
        self._providers: dict[Channel, SendProvider] = {
            Channel.SMS: SmsSender(),
            Channel.EMAIL: EmailSender(),
            Channel.PUSH: PushSender(),
        }

    def get_provider(self, channel: Channel) -> SendProvider:
        provider = self._providers.get(channel)
        if provider is None:
            raise ValueError(f"No provider registered for channel: {channel}")
        return provider

    def register(self, channel: Channel, provider: SendProvider) -> None:
        self._providers[channel] = provider
