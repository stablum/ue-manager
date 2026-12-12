from datetime import timedelta
from hashlib import sha256

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .management.commands.seed_defaults import seed_music_prompts
from .models import (
    ActivityEntry, Channel, Content, Edition, Engagement, Format, Person, PosterLocation, PosterTarget,
    PosterVisit, Publication, Role, TeamInvite,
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

    def test_optional_music_releases_are_independent_and_do_not_create_deadlines(self):
        self.edition.starts_at = timezone.now() - timedelta(days=1)
        self.edition.save()
        seed_music_prompts()
        seed_music_prompts()
        checklist = reverse("checklist", args=[25])
        response = self.client.get(checklist)
        self.assertContains(response, "Optional promotion ideas")
        self.assertContains(response, "channel=bandcamp&amp;format=compilation")
        self.assertEqual(len(response.context["ideas"]), 3)
        self.assertEqual(self.client.get(reverse("overview", args=[25])).context["open_count"], 0)
        self.assertNotContains(response, "Overdue")
        recording = Content.objects.create(edition=self.edition, title="Previous set", format=Format.RECORDING)
        for channel in ("soundcloud", "youtube"):
            Publication.objects.create(channel=Channel.objects.get(slug=channel), content=recording, status="published")
            remaining = {row["item"].channel.slug for row in self.client.get(checklist).context["ideas"]}
            self.assertNotIn(channel, remaining)
            self.assertIn("bandcamp", remaining)
            if channel == "soundcloud":
                self.assertIn("youtube", remaining)
        self.assertEqual(len(self.client.get(checklist, {"show": "all"}).context["ideas"]), 3)
        archived = Edition.objects.create(number=24, state=Edition.State.ARCHIVED)
        self.assertEqual(schedule(archived)[0], [])


class TeamWorkflowTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.owner = users.create_user("test-owner", is_staff=True, is_superuser=True)
        self.editor = users.create_user("test-editor")
        self.client.force_login(self.owner)

    def test_owner_issues_scoped_invite_with_one_use(self):
        response = self.client.post(reverse("team-invites"), {"label": "Test group", "seats": 1, "expires_in": 7})
        invite = TeamInvite.objects.get()
        code = response.context["link"].split("#", 1)[1]
        self.assertEqual(invite.token_digest, sha256(code.encode()).hexdigest())
        self.assertNotContains(self.client.get(reverse("team-invites")), code)

        guest = Client()
        data = {"username": "new-editor", "code": code,
                "password1": "test-editor-passphrase-53", "password2": "test-editor-passphrase-53"}
        self.assertRedirects(guest.post(reverse("join-team"), data), reverse("home"), fetch_redirect_response=False)
        user = get_user_model().objects.get(username="new-editor")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(ActivityEntry.objects.get(action=ActivityEntry.Action.JOINED).actor, user)
        data["username"] = "extra-editor"
        self.assertContains(Client().post(reverse("join-team"), data), "already full")
        self.assertFalse(get_user_model().objects.filter(username="extra-editor").exists())
        self.assertEqual(TeamInvite.objects.get().uses, 1)

    def test_editor_cannot_manage_invites(self):
        invite = TeamInvite.objects.create(
            label="Test group", token_digest="0" * 64, issued_by=self.owner, max_uses=10,
            expires_at=timezone.now() + timedelta(days=7),
        )
        self.client.force_login(self.editor)
        self.assertEqual(self.client.get(reverse("team-invites")).status_code, 403)
        self.assertEqual(self.client.post(reverse("team-invite-revoke", args=[invite.pk])).status_code, 403)
        self.client.force_login(self.owner)
        self.assertRedirects(self.client.post(reverse("team-invite-revoke", args=[invite.pk])),
                             reverse("team-invites"))
        invite.refresh_from_db()
        self.assertIsNotNone(invite.revoked_at)
        self.assertEqual(ActivityEntry.objects.get(action=ActivityEntry.Action.REVOKED).actor, self.owner)

    def test_signed_in_editor_is_recorded_on_poster_changes(self):
        edition = Edition.objects.create(number=25)
        location = PosterLocation.objects.create(name="Venue", address="Amsterdam")
        PosterTarget.objects.create(edition=edition, location=location)
        self.client.force_login(self.editor)
        url = reverse("poster-detail", args=[25, location.pk])
        post = {"status": "placed", "notes": "Private test note", "actor": self.owner.pk}
        self.assertRedirects(self.client.post(url, post), url)
        change = ActivityEntry.objects.get(object_kind="Poster target")
        self.assertEqual((change.actor, change.edition_number, change.poster_location_id),
                         (self.editor, 25, location.pk))
        self.assertIn({"field": "Status", "before": "To ask", "after": "Placed"}, change.changes)
        self.assertNotIn("Private test note", str(change.changes))
        self.assertContains(self.client.get(url), "test-editor")
        self.assertContains(self.client.get(reverse("edition-activity", args=[25])), "test-editor")
        self.assertRedirects(self.client.post(url, post), url)
        self.assertEqual(ActivityEntry.objects.count(), 1)
