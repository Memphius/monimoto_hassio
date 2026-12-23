"""The Monimoto cloud integration does not use a Bluetooth adapter."""
import pytest


@pytest.fixture(autouse=True)
def mock_bluetooth_adapters():
    """Avoid an unrelated adapter mock incompatible with newer habluetooth."""
    yield
