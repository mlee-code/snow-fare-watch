"""Fontes de preço. Para adicionar uma nova, implemente Provider e registre em get_provider."""
from snowfare.providers.base import Offer, Provider, ProviderError


def get_provider(name: str, cfg) -> Provider:
    if name == "mock":
        from snowfare.providers.mock import MockProvider
        return MockProvider(cfg)
    if name == "travelpayouts":
        from snowfare.providers.travelpayouts import TravelpayoutsProvider
        return TravelpayoutsProvider(cfg)
    raise ProviderError(f"PROVIDER desconhecido: {name!r} (use travelpayouts ou mock)")


__all__ = ["Offer", "Provider", "ProviderError", "get_provider"]
