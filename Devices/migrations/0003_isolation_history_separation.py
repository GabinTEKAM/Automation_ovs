# Generated migration for separating isolation_date into Isolation_History table

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('Devices', '0002_interfacce_allowed_vlans'),
    ]

    operations = [
        # Create the new Isolation_History model
        migrations.CreateModel(
            name='Isolation_History',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('isolation_date', models.DateTimeField()),
                ('reinitialization_date', models.DateTimeField(blank=True, null=True)),
                ('notes', models.TextField(blank=True, null=True)),
                ('interface', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='isolation_history', to='Devices.interfacce')),
            ],
            options={
                'verbose_name': 'Isolation History',
                'verbose_name_plural': 'Isolation Histories',
                'ordering': ['-isolation_date'],
            },
        ),
        # Migrate existing isolation_date data to the new table
        migrations.RunSQL(
            """
            INSERT INTO Devices_isolation_history (interface_id, isolation_date)
            SELECT id, isolation_date 
            FROM Devices_interfacce 
            WHERE isolation_date IS NOT NULL;
            """,
            reverse_sql="""
            UPDATE Devices_interfacce 
            SET isolation_date = (
                SELECT isolation_date 
                FROM Devices_isolation_history 
                WHERE interface_id = Devices_interfacce.id 
                AND reinitialization_date IS NULL
                ORDER BY isolation_date DESC 
                LIMIT 1
            );
            """
        ),
        # Remove the isolation_date field from Interfacce
        migrations.RemoveField(
            model_name='interfacce',
            name='isolation_date',
        ),
    ]