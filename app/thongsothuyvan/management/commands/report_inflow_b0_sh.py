import json
from django.core.management.base import BaseCommand
from thongsothuyvan.inflow_b0_services import b0_report
from thongsothuyvan.inflow_b0_reporting import diagnostics


class Command(BaseCommand):
    help="Read B0 shadow results, scoring the latest actual revision once per forecast."

    def handle(self,*args,**options):
        report = b0_report()
        report["diagnostics"] = diagnostics(report["results"])
        self.stdout.write(json.dumps(report,ensure_ascii=True,indent=2,allow_nan=False))
