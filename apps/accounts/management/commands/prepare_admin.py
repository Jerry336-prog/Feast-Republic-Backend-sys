from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.core.validators import validate_email
from django.db import transaction
from apps.accounts.models import Profile


class Command(BaseCommand):
    help = "Prepare an administrator with no usable password; use set_admin_password privately afterwards."

    def add_arguments(self, parser):
        parser.add_argument("email")

    @transaction.atomic
    def handle(self, email, **options):
        email = email.strip().lower()
        validate_email(email)
        user, created = User.objects.get_or_create(
            username=email,
            defaults={
                "email": email,
                "is_active": True,
                "is_staff": True,
                "is_superuser": True,
            },
        )
        if created:
            user.set_unusable_password()
        user.is_staff = True
        user.is_superuser = True
        user.save()
        profile, _ = Profile.objects.get_or_create(
            user=user, defaults={"name": "Restaurant Administrator", "role": "admin"}
        )
        profile.role = "admin"
        profile.save()
        self.stdout.write(
            self.style.SUCCESS(
                "Administrator prepared. Set its password privately with: python manage.py set_admin_password <email>"
            )
        )
