from app.channels.base import Channel, InboundMessage
from app.channels.simulator import SimulatorChannel
from app.channels.twilio import TwilioWhatsAppChannel
from app.channels.whatsapp import WhatsAppCloudChannel
from app.config import settings

__all__ = [
    "Channel", "InboundMessage", "SimulatorChannel", "TwilioWhatsAppChannel",
    "WhatsAppCloudChannel", "get_channel",
]


def get_channel(name: str | None) -> Channel:
    """Channel for a stored channel name; unknown/legacy names use the configured WhatsApp provider."""
    if name == "simulator":
        return SimulatorChannel()
    if name == "twilio":
        return TwilioWhatsAppChannel()
    if name == "whatsapp":
        return WhatsAppCloudChannel()
    return TwilioWhatsAppChannel() if settings.wa_provider == "twilio" else WhatsAppCloudChannel()

