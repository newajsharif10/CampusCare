"""Equipment names for the isolated demonstration and ordinary campus records."""

from django.conf import settings


def equipment_name(name):
    if not getattr(settings, "IS_RUET_DEMO", False):
        return name
    if name == "Demo — Laboratory Air Conditioner (SE Lab)":
        return "Laboratory air conditioner"
    return str(name).removeprefix("Demo — ")
