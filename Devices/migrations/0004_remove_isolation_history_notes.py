# Generated migration to remove notes field from Isolation_History model

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('Devices', '0003_isolation_history_separation'),
    ]

    operations = [
        # Remove the notes field from Isolation_History
        migrations.RemoveField(
            model_name='isolation_history',
            name='notes',
        ),
    ]