"""Seed only the designated disposable Phase 07E browser environment."""
import os
from datetime import date, time
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import transaction
from openpyxl import Workbook
from PIL import Image

from catalog.models import Area, Category, City, Venue
from events.workbooks import HEADERS


if (
    not settings.DEBUG
    or os.environ.get("MUK_07E_FIXTURE") != "1"
    or settings.DATABASES["default"]["NAME"] != "muk_phase07e"
):
    raise RuntimeError("Use a designated disposable browser qualification database.")

password = os.environ["DJANGO_SUPERUSER_PASSWORD"]
if len(password) < 32:
    raise RuntimeError("Provide a disposable password with at least 32 characters.")

User = get_user_model()
roles = ("Collector", "Verifier", "Editor", "Publisher")
accounts = [(f"phase07e-{role.lower()}@example.test", role) for role in roles]
if os.environ.get("MUK_07ER_REPETITIONS") == "1":
    accounts.extend(
        (f"phase07er-{role.lower()}-{index}@example.test", role)
        for index in range(10) for role in ("Collector", "Verifier")
    )
with transaction.atomic():
    city = City.objects.get(name="Kampala", country__name="Uganda")
    area, _ = Area.objects.get_or_create(name="Phase 07E area", city=city)
    Venue.objects.get_or_create(name="Phase 07E venue", area=area)
    for alias, role in accounts:
        if not User.objects.filter(email=alias).exists():
            account = User.objects.create_user(email=alias, password=password, display_name=f"Phase 07E {role}")
            account.groups.add(Group.objects.get(name=role))

fixture_root = Path("/tmp/phase07e-workbooks")
fixture_root.mkdir(exist_ok=True)
music = Category.objects.get(code="MUSIC").label
valid = [None, "Phase 07E workbook event", music, date(2026, 12, 11), time(0, 30), time(2),
         "Phase 07E venue", "Phase 07E area", 0, None, None, None, None, None, "Draft"]
for filename, rows in {
    "valid.xlsx": [valid],
    "duplicate.xlsx": [valid, valid],
    "formula.xlsx": [[None, "=1+1", *valid[2:]]],
}.items():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Events"
    sheet.append(HEADERS)
    for row in rows:
        sheet.append(row)
    workbook.save(fixture_root / filename)
    workbook.close()
Image.new("RGB", (64, 64), "#ffd400").save(fixture_root / "synthetic-poster.png")
print("Prepared disposable staff, catalog, workbook and poster fixtures.")
