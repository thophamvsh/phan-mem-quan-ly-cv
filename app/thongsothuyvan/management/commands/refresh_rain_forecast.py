from django.core.management.base import BaseCommand, CommandError
from thongsothuyvan.rain_forecast_services import refresh_forecasts


class Command(BaseCommand):
    help = "Fetch configured forecast points (requires RAIN_FORECAST_ENABLED)."

    def add_arguments(self, parser):
        parser.add_argument("--plant", choices=("songhinh", "vinhson"))

    def handle(self, *args, **options):
        result = refresh_forecasts(plant=options["plant"])
        self.stdout.write(str(result))
        if result["status"] == "partial":
            raise CommandError("Some forecast locations failed; inspect RainForecastFetch")
