import unittest

from notification_service.models import Channel
from notification_service.providers import (
    SmsSender,
    EmailSender,
    PushSender,
    SendProvider,
    SendProviderFactory,
)


class TestSendProviders(unittest.TestCase):
    def test_sms_sender_returns_true(self):
        result = SmsSender().send("p1", {"msg": "hello"})
        self.assertTrue(result)

    def test_email_sender_returns_true(self):
        result = EmailSender().send("p1", {"msg": "hello"})
        self.assertTrue(result)

    def test_push_sender_returns_true(self):
        result = PushSender().send("p1", {"msg": "hello"})
        self.assertTrue(result)


class TestSendProviderFactory(unittest.TestCase):
    def setUp(self):
        self.factory = SendProviderFactory()

    def test_returns_sms_for_sms_channel(self):
        provider = self.factory.get_provider(Channel.SMS)
        self.assertIsInstance(provider, SmsSender)

    def test_returns_email_for_email_channel(self):
        provider = self.factory.get_provider(Channel.EMAIL)
        self.assertIsInstance(provider, EmailSender)

    def test_returns_push_for_push_channel(self):
        provider = self.factory.get_provider(Channel.PUSH)
        self.assertIsInstance(provider, PushSender)

    def test_register_custom_provider(self):
        class MockProvider(SendProvider):
            def send(self, patient_id: str, payload: dict) -> bool:
                return False

        mock = MockProvider()
        self.factory.register(Channel.SMS, mock)
        provider = self.factory.get_provider(Channel.SMS)
        self.assertIs(provider, mock)
        self.assertFalse(provider.send("p1", {}))


if __name__ == "__main__":
    unittest.main()
