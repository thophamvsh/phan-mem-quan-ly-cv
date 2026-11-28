from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("thongsothuyvan", "0028_production_qve_audit_trigger")]
    operations = [
        migrations.AddField(
            model_name="songhinhrealtimesnapshot", name="mntlcnn",
            field=models.FloatField(null=True, blank=True),
        ),
        migrations.AddField(
            model_name="songhinhrealtimesnapshot", name="qtranbt",
            field=models.FloatField(null=True, blank=True),
        ),
    ]
