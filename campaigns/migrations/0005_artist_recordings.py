import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('campaigns', '0004_music_promotion_options'),
    ]

    operations = [
        migrations.CreateModel(
            name='SetRecording',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('permission', models.CharField(choices=[('unknown', 'Unknown'), ('requested', 'Requested'), ('granted', 'Granted'), ('declined', 'Declined'), ('withdrawn', 'Withdrawn'), ('unavailable', 'No recording')], default='unknown', max_length=12)),
                ('notes', models.TextField(blank=True)),
                ('artist', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='recordings', to='campaigns.person')),
                ('edition', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='recordings', to='campaigns.edition')),
            ],
        ),
        migrations.AddField(
            model_name='content',
            name='recording',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='promotions', to='campaigns.setrecording'),
        ),
        migrations.AddConstraint(
            model_name='content',
            constraint=models.CheckConstraint(condition=models.Q(('recording__isnull', True), ('format', 'recording'), _connector='OR'), name='recording_content_format'),
        ),
        migrations.AddConstraint(
            model_name='content',
            constraint=models.UniqueConstraint(fields=('edition', 'recording'), name='one_set_per_campaign'),
        ),
        migrations.AddConstraint(
            model_name='setrecording',
            constraint=models.UniqueConstraint(fields=('edition', 'artist'), name='one_recording_per_artist_and_edition'),
        ),
    ]
