from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import (
    Channel, Content, Edition, Engagement, Format, Person, PosterLocation, PosterTarget,
    PosterVisit, Publication, Role,
)
from .services import schedule


class EditionWorkflowTests(TestCase):
    def setUp(self):
        self.edition = Edition.objects.create(number=25)
        self.client.force_login(get_user_model().objects.create_user("test-organizer"))

    def test_visit_creates_a_plan_in_the_current_edition(self):
        other = Edition.objects.create(number=24)
        venue = PosterLocation.objects.create(name="Venue", address="Amsterdam")
        previous = PosterTarget.objects.create(edition=other, location=venue, status="declined")
        response = self.client.post(reverse("poster-visit", args=[25, venue.pk]), {
            "outcome": "placed", "recorded_on": "2026-12-11", "a2_count": 1,
        })
        self.assertRedirects(response, reverse("poster-detail", args=[25, venue.pk]))
        self.assertEqual(PosterVisit.objects.get(target__edition=self.edition).a2_count, 1)
        self.assertEqual(self.edition.poster_targets.get().status, "placed")
        previous.refresh_from_db()
        self.assertEqual(previous.status, "declined")

    def test_publication_reuse_and_spotlight_status(self):
        artist = Engagement.objects.create(
            edition=self.edition, person=Person.objects.create(name="Featured artist"),
            role=Role.objects.create(slug="music", name="Musician", artist_promo=True),
            status=Engagement.Status.CONFIRMED,
        )
        content = Content.objects.create(edition=self.edition, title="Spotlight", format=Format.IMAGE_STORY,
                                         artist_spotlight=True)
        content.featured.add(artist)
        instagram = Channel.objects.create(name="Instagram", slug="instagram", kind=Channel.Kind.SOCIAL)
        facebook = Channel.objects.create(name="Facebook", slug="facebook", kind=Channel.Kind.SOCIAL)
        Publication.objects.create(channel=instagram, content=content, status=Publication.Status.SUBMITTED)
        self.assertFalse(schedule(self.edition)[2][0]["complete"])
        url = reverse("publication-new", args=[25])
        post = {"channel": facebook.pk, "status": "published", "existing_content": content.pk}
        self.assertRedirects(self.client.post(url, post), reverse("publications", args=[25]))
        self.assertTrue(schedule(self.edition)[2][0]["complete"])
        self.assertContains(self.client.post(url, post), "already recorded on that channel")
        self.assertEqual(content.publications.count(), 2)

    def test_public_urls_require_sign_in(self):
        self.client.logout()
        route = reverse("posters", args=[25])
        self.assertRedirects(self.client.get(route), reverse("login") + "?next=" + route)
