"""Seed the demonstration accounts (no passwords; signed in through the demo account switcher)."""
from django.contrib.auth.hashers import make_password
from django.db import migrations

DEMO_ACCOUNTS = [
    # username, first, last, role
    ("amina", "Amina", "Wanjiru", "requester"),
    ("brian", "Brian", "Otieno", "requester"),
    ("joy", "Joy", "Achieng", "contributor"),
    ("daniel", "Daniel", "Kiprop", "reviewer"),
]


def seed(apps, schema_editor):
    User = apps.get_model("auth", "User")
    Profile = apps.get_model("core", "Profile")
    for username, first, last, role in DEMO_ACCOUNTS:
        user, _ = User.objects.get_or_create(
            username=username,
            defaults={"first_name": first, "last_name": last, "email": f"{username}@demo.invalid",
                      "password": make_password(None)},  # unusable password
        )
        Profile.objects.update_or_create(user=user, defaults={"role": role, "is_demo": True})


def unseed(apps, schema_editor):
    apps.get_model("auth", "User").objects.filter(username__in=[a[0] for a in DEMO_ACCOUNTS]).delete()


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial"), ("auth", "0012_alter_user_first_name_max_length")]
    operations = [migrations.RunPython(seed, unseed)]
