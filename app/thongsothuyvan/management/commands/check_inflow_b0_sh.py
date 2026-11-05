import json
from django.core.management.base import BaseCommand
from thongsothuyvan.inflow_b0_monitor import check_input


class Command(BaseCommand):
    help = "Check yesterday's production Qve; notify only with --notify."

    def add_arguments(self, parser):
        parser.add_argument("--notify", action="store_true")

    def handle(self, *args, **options):
        self.stdout.write(json.dumps(check_input(manual=True, notify=options["notify"])))
