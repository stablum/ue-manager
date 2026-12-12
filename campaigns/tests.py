from datetime import timedelta
from hashlib import sha256

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .management.commands.seed_defaults import seed_music_prompts
from .models import (
    ActivityEntry, Channel, Content, Edition, Engagement, Format, Person, PosterLocation, PosterTarget,
    PosterVisit, Publication, Role, SetRecording, TeamInvite, Task, PlaybookItem,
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


class RecordingWorkflowTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_user("test-editor"))
        self.source = Edition.objects.create(number=24, state=Edition.State.ARCHIVED)
        self.campaign = Edition.objects.create(number=25)
        seed_music_prompts()
        role = Role.objects.create(slug="music", name="Musician", artist_promo=True)
        self.artist = Person.objects.create(name="Artist One")
        for person in (self.artist, Person.objects.create(name="Artist Two")):
            Engagement.objects.create(edition=self.source, person=person, role=role, status="confirmed")
        self.permission = reverse("recording-permission", args=[25, 24, self.artist.pk])
        self.page = reverse("recordings", args=[25])

    def test_permission_and_posts_belong_to_different_editions(self):
        self.assertContains(self.client.get(self.page), "No post recorded", count=4)
        self.assertFalse(SetRecording.objects.exists())
        self.assertRedirects(self.client.post(self.permission, {"permission": "requested"}), self.page)
        self.assertRedirects(self.client.post(self.permission, {"permission": "granted"}), self.page)
        recording = SetRecording.objects.get(edition=self.source, artist=self.artist)
        change = ActivityEntry.objects.filter(object_kind="Set recording", action="updated").get()
        self.assertEqual((change.actor_name, change.edition_number), ("test-editor", 24))
        self.assertEqual(change.changes, [{"field": "Permission", "before": "Requested", "after": "Granted"}])
        new = reverse("publication-new", args=[25])
        data = {"channel": Channel.objects.get(slug="soundcloud").pk, "status": "published",
                "content-format": "recording", "content-recording_artist": self.artist.pk,
                "content-title": "Artist One live"}
        self.assertRedirects(self.client.post(new, data), self.page)
        content = self.campaign.content.get(recording=recording)
        self.assertFalse(self.source.content.exists())
        youtube = reverse("recording-post", args=[25, 24, self.artist.pk, "youtube"])
        self.assertRedirects(self.client.post(youtube, {"status": "draft"}), self.page)
        results = self.client.get(self.page).context
        self.assertEqual((results["granted"], results["soundcloud"], results["youtube"]), (1, 1, 0))
        self.assertContains(self.client.get(reverse("checklist", args=[25])), "1 of 2 posted")
        self.client.post(self.permission, {"permission": "withdrawn"})
        self.assertContains(self.client.get(self.page), "Review permission for a live post")
        self.assertEqual(content.publications.count(), 2)

    def test_platform_shortcut_saves_one_post_and_never_assumes_permission(self):
        url = reverse("recording-post", args=[25, 24, self.artist.pk, "soundcloud"])
        self.assertContains(self.client.get(url), "Check permission")
        self.assertContains(self.client.post(url, {"status": "scheduled"}), "Set a date and time")
        self.assertFalse(SetRecording.objects.exists())
        self.assertRedirects(self.client.post(url, {"status": "draft"}), self.page)
        data = {"status": "verified", "url": "https://example.com/set"}
        self.assertRedirects(self.client.post(url, data), self.page)
        self.assertRedirects(self.client.post(url, data), self.page)
        post = Publication.objects.get()
        self.assertEqual(post.channel.slug, "soundcloud")
        self.assertEqual(post.content.recording.permission, "unknown")
        self.assertEqual(post.content.recording.artist, self.artist)
        self.assertContains(self.client.get(self.page), "Review permission for a live post")
        self.assertEqual(self.client.get(reverse("recording-post", args=[25, 24, self.artist.pk, "other"])).status_code, 404)

    def test_invalid_source_and_unrelated_artist_are_rejected(self):
        stranger = Person.objects.create(name="Other artist")
        for source, artist in [(25, self.artist), (24, stranger)]:
            url = reverse("recording-permission", args=[25, source, artist.pk])
            self.assertEqual(self.client.post(url, {"permission": "granted"}).status_code, 404)
        self.assertFalse(SetRecording.objects.exists())

    def test_platform_coverage_requires_all_eligible_sets(self):
        def coverage():
            return {row["item"].channel.slug: row["complete"] for row in schedule(self.campaign)[0]
                    if row["item"].format == Format.RECORDING}

        self.client.post(self.permission, {"permission": "granted"})
        post = reverse("recording-post", args=[25, 24, self.artist.pk, "soundcloud"])
        self.client.post(post, {"status": "published"})
        self.assertEqual(coverage(), {"soundcloud": False, "youtube": False})
        other = Person.objects.exclude(pk=self.artist.pk).get()
        self.client.post(reverse("recording-permission", args=[25, 24, other.pk]), {"permission": "declined"})
        self.assertEqual(coverage(), {"soundcloud": True, "youtube": False})
        self.client.post(self.permission, {"permission": "withdrawn"})
        self.assertFalse(coverage()["soundcloud"])

    def test_guide_links_to_both_editions_and_requires_login(self):
        url = reverse("edition-guide", args=[25])
        guide = self.client.get(url, {"topic": "recordings"})
        self.assertContains(guide, reverse("roster", args=[24]))
        self.assertContains(guide, self.page)
        self.client.logout()
        for route in [self.page, self.permission, url]:
            self.assertRedirects(self.client.get(route), reverse("login") + "?next=" + route)


class TeamWorkflowTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.owner = users.create_user("test-owner", is_staff=True, is_superuser=True)
        self.editor = users.create_user("test-editor")
        self.client.force_login(self.owner)

    def test_owner_deactivates_editor_in_admin(self):
        session = Client()
        session.force_login(self.editor)
        url = reverse("admin:auth_user_change", args=[self.editor.pk])
        joined = timezone.localtime(self.editor.date_joined)
        response = self.client.post(url, {
            "username": self.editor.username, "_save": "Save",
            "date_joined_0": joined.date().isoformat(),
            "date_joined_1": joined.strftime("%H:%M:%S"),
        })
        self.assertRedirects(response, reverse("admin:auth_user_changelist"))
        self.editor.refresh_from_db()
        self.assertFalse(self.editor.is_active)
        change = ActivityEntry.objects.get(object_kind="User", object_id=self.editor.pk)
        self.assertEqual(change.actor, self.owner)
        self.assertEqual(change.changes, [{"field": "Active", "before": "True", "after": "False"}])
        self.assertRedirects(session.get(reverse("activity")), reverse("login") + "?next=" + reverse("activity"))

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


class EverydayWorkTests(TestCase):
    def setUp(self):
        self.edition = Edition.objects.create(number=25)
        self.owner = get_user_model().objects.create_user("test-owner", is_superuser=True, is_staff=True)
        self.editor = get_user_model().objects.create_user("test-editor")
        self.client.force_login(self.editor)
        self.data = {"title": "List the event", "assignee": self.editor.pk, "priority": 1,
                     "status": "started", "due": timezone.localdate().isoformat()}

    def test_checklist_assignment_and_coverage_are_independent(self):
        channel = Channel.objects.create(name="Venue", kind="listing", slug="venue")
        item = PlaybookItem.objects.create(channel=channel, format="listing")
        url = reverse("assign", args=[25, "checklist", item.pk])
        self.assertContains(self.client.get(url), "Event listing")
        response = self.client.post(url, self.data)
        assignment = Task.objects.get()
        edit = reverse("task-edit", args=[assignment.pk])
        self.assertRedirects(response, edit)
        self.assertRedirects(self.client.post(url, self.data), edit)
        self.assertEqual(assignment.edition, self.edition)
        self.assertContains(self.client.get(reverse("tasks")), assignment.title)
        dashboard = self.client.get(reverse("overview", args=[25]))
        self.assertEqual(dashboard.context["due_week"], 1)
        self.assertContains(dashboard, assignment.title)
        self.client.force_login(self.owner)
        self.assertNotContains(self.client.get(reverse("tasks")), assignment.title)
        self.assertContains(self.client.get(reverse("tasks"), {"scope": "all"}), assignment.title)
        response = self.client.post(edit, {**self.data, "assignee": self.owner.pk})
        self.assertRedirects(response, edit)
        change = ActivityEntry.objects.get(action="updated", object_kind="Task")
        self.assertIn({"field": "Assignee", "before": "test-editor", "after": "test-owner"}, change.changes)
        finish = reverse("task-finish", args=[assignment.pk])
        self.assertEqual(self.client.get(finish).status_code, 405)
        self.assertRedirects(self.client.post(finish), reverse("tasks"))
        self.assertEqual(Task.objects.get().status, "done")
        self.assertFalse(schedule(self.edition)[0][0]["complete"])

    def test_lineup_assignment_is_scoped_and_inactive_accounts_are_excluded(self):
        entry = Engagement.objects.create(edition=self.edition, person=Person.objects.create(name="Guest"),
                                          role=Role.objects.create(name="Guest", slug="guest"))
        other = Edition.objects.create(number=26)
        self.assertEqual(self.client.get(reverse("assign", args=[26, "lineup", entry.pk])).status_code, 404)
        self.client.post(reverse("assign", args=[25, "lineup", entry.pk]), {**self.data, "edition": other.pk})
        self.assertEqual(Task.objects.get(engagement=entry).edition, self.edition)
        self.assertContains(self.client.get(reverse("roster", args=[25])), "test-editor · In progress")
        inactive = get_user_model().objects.create_user("inactive-editor", is_active=False)
        url = reverse("task-new")
        self.client.post(url, {**self.data, "assignee": inactive.pk})
        self.assertEqual(Task.objects.count(), 1)
        self.client.post(url, self.data)
        self.assertTrue(Task.objects.filter(edition=None).exists())

    def test_fast_visits_update_status_and_block_duplicate_taps(self):
        place = PosterLocation.objects.create(name="Venue", address="Amsterdam")
        url = reverse("poster-visit", args=[25, place.pk])
        for outcome in ("return", "declined", "placed"):
            for _ in range(2):
                response = self.client.post(url, {"quick": outcome, "notes": "Near the door"})
                self.assertRedirects(response, reverse("poster-detail", args=[25, place.pk]))
            self.assertEqual(PosterTarget.objects.get().status, outcome)
            self.assertIsNotNone(PosterVisit.objects.get(outcome=outcome).visited_at)
        self.assertEqual(ActivityEntry.objects.filter(object_kind="Poster visit", actor=self.editor).count(), 3)
        self.assertEqual(self.client.post(url, {"quick": "invalid"}).status_code, 404)

    def test_team_controls_require_owner_and_protect_privileged_users(self):
        team = reverse("team")
        change = reverse("member-status", args=[self.editor.pk])
        self.assertEqual(self.client.get(team).status_code, 403)
        self.assertEqual(self.client.post(change, {"state": "deactivate"}).status_code, 403)
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(team), "test-editor")
        self.assertEqual(self.client.post(reverse("member-status", args=[self.owner.pk]),
                                          {"state": "deactivate"}).status_code, 403)
        for state in ("deactivate", "activate"):
            self.assertRedirects(self.client.post(change, {"state": state}), team)
            self.editor.refresh_from_db()
            self.assertEqual(self.editor.is_active, state == "activate")
        self.assertEqual(ActivityEntry.objects.filter(actor=self.owner, object_kind="User").count(), 2)

    def test_quick_actions_use_correct_defaults(self):
        self.assertContains(self.client.get(reverse("quick", args=[25])), "I posted something")
        url = reverse("publication-new", args=[25])
        post = self.client.get(url, {"quick": "post"})
        self.assertEqual(post.context["form"]["status"].value(), "published")
        self.assertTrue(post.context["form"]["published_at"].value())
        listing = self.client.get(url, {"quick": "listing"})
        self.assertEqual(listing.context["form"]["status"].value(), "submitted")
        self.assertEqual(listing.context["content_form"]["format"].value(), "listing")
        self.client.logout()
        for route in ["tasks", "team", "people", "editions"]:
            self.assertEqual(self.client.get(reverse(route)).status_code, 302)
