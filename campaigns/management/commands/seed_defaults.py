from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify

from campaigns.models import Channel, Edition, Format, PlaybookItem, Role
from campaigns.services import create_role_requirements


ROLES = (
    ("musician", "Live musician", True, 56, 1),
    ("vocals", "Live vocals", True, 56, 0),
    ("lasers", "Laser operator", False, 42, 1),
    ("projection", "Visual projection", False, 42, 1),
    ("live-painting", "Live painting", False, 42, 1),
    ("workshop", "Introductory workshop", False, 42, 1),
)

LISTINGS = (
    "I amsterdam / Amsterdam Uitagenda", "Partyflock", "DJGuide", "Songkick", "Uitagenda.nl",
    "Uitzinnig.nl", "Culturele Uitagenda", "Amsterdam Party Guide", "UitAmsterdam (uitamsterdam.com)",
    "Extra Chill Events", "Diginights", "EILO Radio", "Resident Advisor", "OT301",
    "Amsterdam Alternative", "Cultureel Amsterdam", "Muziekladder",
)

PLATFORMS = (
    ("instagram", "Instagram", Channel.Kind.SOCIAL, "https://www.instagram.com/"),
    ("facebook", "Facebook", Channel.Kind.SOCIAL, "https://www.facebook.com/"),
    ("tiktok", "TikTok", Channel.Kind.SOCIAL, "https://www.tiktok.com/"),
    ("youtube", "YouTube", Channel.Kind.SOCIAL, "https://www.youtube.com/"),
    ("reddit", "Reddit", Channel.Kind.SOCIAL, "https://www.reddit.com/"),
    ("mailchimp", "Mailchimp", Channel.Kind.MAIL, "https://mailchimp.com/"),
    ("linktree", "Linktree", Channel.Kind.LINKS, "https://linktr.ee/"),
    ("posters", "Amsterdam posters", Channel.Kind.PRINT, ""),
)

PROMPTS = (
    ("instagram", Format.IMAGE_POST, 28), ("instagram", Format.VIDEO_POST, 14),
    ("instagram", Format.IMAGE_STORY, 10), ("instagram", Format.VIDEO_STORY, 7),
    ("facebook", Format.LISTING, 28), ("facebook", Format.IMAGE_POST, 15),
    ("facebook", Format.VIDEO_STORY, 5), ("tiktok", Format.SHORT, 10),
    ("youtube", Format.VIDEO, 14), ("youtube", Format.SHORT, 7),
    ("reddit", Format.DISCUSSION, 10), ("reddit", Format.VIDEO_POST, 7),
    ("mailchimp", Format.EMAIL, 14), ("linktree", Format.TICKET_LINK, 28),
    ("posters", Format.POSTER, 21),
)


def seed_music_prompts():
    for slug, name, fmt, guidance in (
        ("soundcloud", "SoundCloud", Format.RECORDING,
         "Share live audio from the previous edition. Credit the artist and link to the next event."),
        ("youtube", "YouTube", Format.RECORDING,
         "Share the previous edition’s live audio with a visual and a link to the next event."),
        ("bandcamp", "Bandcamp", Format.COMPILATION,
         "Consider a release on the Unknown Electronics label showcasing tracks submitted by artists."),
    ):
        channel, _ = Channel.objects.get_or_create(slug=slug, defaults={
            "name": name, "kind": Channel.Kind.SOCIAL, "homepage": f"https://{slug}.com/",
            "guidance": guidance,
        })
        PlaybookItem.objects.get_or_create(channel=channel, format=fmt, defaults={"days_before": None})


class Command(BaseCommand):
    help = "Create the starter channel checklist and lineup roles without campaign data."

    @transaction.atomic
    def handle(self, *args, **options):
        for slug, name, artist, days, count in ROLES:
            Role.objects.get_or_create(slug=slug, defaults={
                "name": name, "artist_promo": artist, "invite_days_before": days, "default_count": count,
            })
        for edition in Edition.objects.all():
            create_role_requirements(edition)

        for name in LISTINGS:
            channel, _ = Channel.objects.get_or_create(slug=slugify(name), defaults={
                "name": name, "kind": Channel.Kind.LISTING,
            })
            PlaybookItem.objects.get_or_create(channel=channel, format=Format.LISTING, defaults={
                "days_before": 28,
            })
        platforms = {}
        for slug, name, kind, site in PLATFORMS:
            platforms[slug], _ = Channel.objects.get_or_create(slug=slug, defaults={
                "name": name, "kind": kind, "homepage": site,
            })
        for slug, fmt, days in PROMPTS:
            PlaybookItem.objects.get_or_create(channel=platforms[slug], format=fmt, defaults={
                "days_before": days,
            })
        seed_music_prompts()
        self.stdout.write(self.style.SUCCESS("Starter checklist and roles are ready."))
