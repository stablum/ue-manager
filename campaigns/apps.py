from django.apps import AppConfig


class CampaignsConfig(AppConfig):
    name = "campaigns"

    def ready(self):
        from .activity import connect_activity_signals

        connect_activity_signals()
