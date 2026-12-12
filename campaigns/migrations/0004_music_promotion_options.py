from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('campaigns', '0003_activityentry_teaminvite'),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='content',
            name='content_known_format',
        ),
        migrations.AlterField(
            model_name='content',
            name='format',
            field=models.CharField(choices=[('listing', 'Event listing'), ('image_post', 'Image post'), ('video_post', 'Video post'), ('image_story', 'Image story'), ('video_story', 'Video story'), ('short', 'Short / Reel'), ('video', 'Long video'), ('recording', 'Live recording from the previous edition'), ('compilation', 'Label compilation of artist submissions'), ('discussion', 'Community post / comment'), ('email', 'Newsletter'), ('ticket_link', 'Ticket link'), ('poster', 'Poster round')], max_length=20),
        ),
        migrations.AlterField(
            model_name='playbookitem',
            name='days_before',
            field=models.PositiveSmallIntegerField(blank=True, default=14, help_text='Leave blank for an optional idea with no deadline.', null=True),
        ),
        migrations.AlterField(
            model_name='playbookitem',
            name='format',
            field=models.CharField(choices=[('listing', 'Event listing'), ('image_post', 'Image post'), ('video_post', 'Video post'), ('image_story', 'Image story'), ('video_story', 'Video story'), ('short', 'Short / Reel'), ('video', 'Long video'), ('recording', 'Live recording from the previous edition'), ('compilation', 'Label compilation of artist submissions'), ('discussion', 'Community post / comment'), ('email', 'Newsletter'), ('ticket_link', 'Ticket link'), ('poster', 'Poster round')], max_length=20),
        ),
        migrations.AddConstraint(
            model_name='content',
            constraint=models.CheckConstraint(condition=models.Q(('format__in', ['listing', 'image_post', 'video_post', 'image_story', 'video_story', 'short', 'video', 'recording', 'compilation', 'discussion', 'email', 'ticket_link', 'poster'])), name='content_known_format'),
        ),
    ]
