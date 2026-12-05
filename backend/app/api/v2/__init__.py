"""Routes for the iPhone app. Every route except pairing needs a device token (decision D6)."""
from . import crew, devices, navigation, plan, screens

routers = (devices.router, devices.pairing_router, screens.router, plan.router, crew.router, navigation.router)
