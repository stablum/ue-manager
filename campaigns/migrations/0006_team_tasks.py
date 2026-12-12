import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('campaigns', '0005_artist_recordings'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name='postertarget',
            name='status',
            field=models.CharField(choices=[('to_ask', 'To ask'), ('needs_eligibility_check', 'Check eligibility'), ('contacted', 'Contacted'), ('return', 'Come back later'), ('approved', 'Approved'), ('declined', 'Declined'), ('unavailable', 'Unavailable'), ('placed', 'Placed'), ('already_hung', 'Already hung')], default='to_ask', max_length=26),
        ),
        migrations.CreateModel(
            name='Task',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(max_length=200)),
                ('due', models.DateField(blank=True, null=True)),
                ('status', models.CharField(choices=[('open', 'To do'), ('started', 'In progress'), ('waiting', 'Waiting for reply'), ('done', 'Completed')], default='open', max_length=10)),
                ('priority', models.PositiveSmallIntegerField(choices=[(1, 'High'), (2, 'Normal'), (3, 'Low')], default=2)),
                ('notes', models.TextField(blank=True)),
                ('assignee', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
                ('edition', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='tasks', to='campaigns.edition')),
                ('engagement', models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to='campaigns.engagement')),
                ('item', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to='campaigns.playbookitem')),
            ],
            options={
                'ordering': [models.OrderBy(models.F('due'), nulls_last=True), 'priority', 'pk'],
                'constraints': [models.UniqueConstraint(fields=('edition', 'item'), name='task_per_checklist_item'), models.CheckConstraint(condition=models.Q(models.Q(('engagement', None), ('item', None)), models.Q(('edition__isnull', False), models.Q(('item', None), ('engagement', None), _connector='OR')), _connector='OR'), name='task_link_requires_edition')],
            },
        ),
    ]
