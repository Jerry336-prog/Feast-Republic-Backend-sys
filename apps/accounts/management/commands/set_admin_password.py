from getpass import getpass
from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError


class Command(BaseCommand):
    help = "Set an existing administrator password using private terminal prompts."

    def add_arguments(self, parser):
        parser.add_argument("email")

    def handle(self, email, **options):
        try:
            user = User.objects.get(username=email.lower(), is_superuser=True)
        except User.DoesNotExist:
            raise CommandError("Administrator not found.")
        first = getpass("New administrator password: ")
        second = getpass("Confirm password: ")
        if first != second:
            raise CommandError("Passwords do not match.")
        try:
            validate_password(first, user)
        except ValidationError as error:
            raise CommandError("; ".join(error.messages))
        user.set_password(first)
        user.save()
        self.stdout.write(self.style.SUCCESS("Administrator password set."))
