"""Routes for the iPhone app. Every route except pairing needs a device token (decision D6)."""
from . import devices, screens

routers = (devices.router, devices.pairing_router, screens.router)
