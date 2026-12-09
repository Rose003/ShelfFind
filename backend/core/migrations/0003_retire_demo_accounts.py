"""Replace the passwordless demonstration accounts with real sign-up / sign-in.

Demo accounts with no activity are deleted; any that took part in requests are deactivated so history is kept.
"""
from django.db import migrations


def retire(apps, schema_editor):
    User = apps.get_model("auth", "User")
    for user in User.objects.filter(profile__is_demo=True):
        used = (user.availability_requests.exists() or user.contributions.exists() or user.reviews.exists())
        if used:
            user.is_active = False
            user.save(update_fields=["is_active"])
        else:
            user.delete()


class Migration(migrations.Migration):
    dependencies = [("core", "0002_demo_accounts")]
    operations = [migrations.RunPython(retire, migrations.RunPython.noop)]
