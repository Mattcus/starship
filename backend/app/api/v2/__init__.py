"""Routes for the iPhone app. Every route except pairing needs a device token (decision D6)."""
from . import backups, bank, bio, comms, contacts, crew, devices, gym, habits, health, kitchen, library, navigation, observatory, plan, quarters, rec, rewards, scout, screens, settings, shuttle, studio, vault, wardrobe, weather, week, work

routers = (devices.router, devices.pairing_router, screens.router, plan.router, crew.router, navigation.router, studio.router, habits.router, shuttle.router, contacts.router, bio.router, scout.router, comms.router, vault.router, wardrobe.router, weather.router, work.router, observatory.router, health.router, kitchen.router, gym.router, quarters.router, rec.router, library.router, rewards.router, backups.router, week.router, settings.router, bank.router)
