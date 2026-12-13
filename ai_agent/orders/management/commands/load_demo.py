"""Load the demo data once, on an empty database. Safe to run on every start.

    python manage.py load_demo          # skips if any user exists
    python manage.py load_demo --force  # load the fixture anyway
"""

import os

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Load demo shops, users and orders on an empty database, then the sample knowledge base."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Load even if users already exist.")

    def handle(self, *args, force=False, **options):
        if User.objects.exists() and not force:
            self.stdout.write("Database already has users: demo data skipped.")
            return
        call_command("loaddata", "demo_data")
        self.stdout.write(self.style.SUCCESS("Demo data loaded. Every demo password is control7."))

        if os.getenv("GOOGLE_API_KEY"):
            call_command("seed_knowledge")
        else:
            self.stdout.write("GOOGLE_API_KEY not set: sample knowledge base skipped (run seed_knowledge later).")
