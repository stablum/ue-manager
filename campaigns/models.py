from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q


class Edition(models.Model):
    class State(models.TextChoices):
        PLANNING = "planning", "Planning"
        ACTIVE = "active", "Active"
        ARCHIVED = "archived", "Archived"

    number = models.PositiveIntegerField(unique=True, validators=[MinValueValidator(1)])
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    venue = models.CharField(max_length=180, blank=True)
    event_url = models.URLField(max_length=700, blank=True)
    tickets_url = models.URLField(max_length=700, blank=True)
    state = models.CharField(max_length=10, choices=State, default=State.PLANNING)

    class Meta:
        ordering = ["-number"]
        constraints = [
            models.CheckConstraint(condition=Q(number__gt=0), name="edition_positive_number"),
            models.CheckConstraint(
                condition=Q(ends_at__isnull=True) | Q(ends_at__gt=F("starts_at"), starts_at__isnull=False),
                name="edition_end_after_start",
            ),
        ]

    def __str__(self):
        return f"Unknown Electronics {self.number}"


class Channel(models.Model):
    class Kind(models.TextChoices):
        LISTING = "listing", "Event listings"
        SOCIAL = "social", "Social and video"
        MAIL = "mail", "Mailing list"
        LINKS = "links", "Link hub"
        PRINT = "print", "Print and distribution"

    slug = models.SlugField(unique=True, max_length=70)
    name = models.CharField(max_length=120, unique=True)
    kind = models.CharField(max_length=12, choices=Kind)
    parent = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True, related_name="targets")
    homepage = models.URLField(max_length=700, blank=True)
    submission_url = models.URLField(max_length=700, blank=True)
    guidance = models.TextField(blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["kind", "name"]
        constraints = [
            models.CheckConstraint(condition=~Q(parent=F("id")), name="channel_not_own_parent"),
        ]

    def clean(self):
        if self.parent and (self.parent.parent_id or self.parent.kind != self.kind):
            raise ValidationError({"parent": "Choose a top-level channel of the same kind."})
        if self.pk and self.parent_id and self.targets.exists():
            raise ValidationError({"parent": "A channel with targets must remain top-level."})

    def __str__(self):
        return self.name


class Person(models.Model):
    name = models.CharField(max_length=160, unique=True)
    website = models.URLField(max_length=700, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Role(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=100, unique=True)
    artist_promo = models.BooleanField(default=False)
    invite_days_before = models.PositiveSmallIntegerField(default=42)
    default_count = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class RoleRequirement(models.Model):
    edition = models.ForeignKey(Edition, on_delete=models.CASCADE, related_name="role_requirements")
    role = models.ForeignKey(Role, on_delete=models.PROTECT)
    needed = models.PositiveSmallIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["edition", "role"], name="one_requirement_per_role_and_edition"),
        ]

    def __str__(self):
        return f"{self.edition.number} · {self.role}"


class Engagement(models.Model):
    class Status(models.TextChoices):
        PROPOSED = "proposed", "To invite"
        INVITED = "invited", "Invited"
        CONFIRMED = "confirmed", "Confirmed"
        DECLINED = "declined", "Declined"
        CANCELLED = "cancelled", "Cancelled"

    edition = models.ForeignKey(Edition, on_delete=models.CASCADE, related_name="engagements")
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="engagements")
    role = models.ForeignKey(Role, on_delete=models.PROTECT)
    status = models.CharField(max_length=12, choices=Status, default=Status.PROPOSED)
    invited_on = models.DateField(null=True, blank=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["starts_at", "role__name", "person__name"]
        constraints = [
            models.UniqueConstraint(fields=["edition", "person", "role"], name="one_engagement_per_role_and_edition"),
            models.CheckConstraint(condition=Q(status__in=[
                "proposed", "invited", "confirmed", "declined", "cancelled",
            ]), name="engagement_known_status"),
        ]

    def __str__(self):
        return f"{self.person} · {self.role}"


class Format(models.TextChoices):
    LISTING = "listing", "Event listing"
    IMAGE_POST = "image_post", "Image post"
    VIDEO_POST = "video_post", "Video post"
    IMAGE_STORY = "image_story", "Image story"
    VIDEO_STORY = "video_story", "Video story"
    SHORT = "short", "Short / Reel"
    VIDEO = "video", "Long video"
    RECORDING = "recording", "Live recording from the previous edition"
    COMPILATION = "compilation", "Label compilation of artist submissions"
    DISCUSSION = "discussion", "Community post / comment"
    EMAIL = "email", "Newsletter"
    TICKET_LINK = "ticket_link", "Ticket link"
    POSTER = "poster", "Poster round"


class SetRecording(models.Model):
    class Permission(models.TextChoices):
        UNKNOWN = "unknown", "Unknown"
        REQUESTED = "requested", "Requested"
        GRANTED = "granted", "Granted"
        DECLINED = "declined", "Declined"
        WITHDRAWN = "withdrawn", "Withdrawn"
        UNAVAILABLE = "unavailable", "No recording"

    edition = models.ForeignKey(Edition, on_delete=models.PROTECT, related_name="recordings")
    artist = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="recordings")
    permission = models.CharField(max_length=12, choices=Permission, default=Permission.UNKNOWN)
    notes = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["edition", "artist"], name="one_recording_per_artist_and_edition"),
        ]

    def __str__(self):
        return f"{self.artist} · UE {self.edition.number} live set"


class Content(models.Model):
    edition = models.ForeignKey(Edition, on_delete=models.CASCADE, related_name="content")
    title = models.CharField(max_length=200)
    format = models.CharField(max_length=20, choices=Format)
    artist_spotlight = models.BooleanField(default=False)
    recording = models.ForeignKey(SetRecording, on_delete=models.PROTECT, null=True, blank=True,
                                  related_name="promotions")
    featured = models.ManyToManyField(Engagement, through="ContentCredit", blank=True, related_name="features")
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["title", "id"]
        indexes = [models.Index(fields=["edition", "format"])]
        constraints = [
            models.CheckConstraint(condition=Q(format__in=Format.values), name="content_known_format"),
            models.CheckConstraint(condition=Q(recording__isnull=True) | Q(format=Format.RECORDING),
                                   name="recording_content_format"),
            models.UniqueConstraint(fields=["edition", "recording"], name="one_set_per_campaign"),
        ]

    def __str__(self):
        return self.title


class ContentCredit(models.Model):
    content = models.ForeignKey(Content, on_delete=models.CASCADE)
    engagement = models.ForeignKey(Engagement, on_delete=models.CASCADE)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["content", "engagement"], name="content_credit_once"),
        ]

    def clean(self):
        if self.content_id and self.engagement_id and self.content.edition_id != self.engagement.edition_id:
            raise ValidationError("Choose a participant from the content's edition.")


class Publication(models.Model):
    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        DRAFT = "draft", "Draft"
        ATTEMPTED = "attempted", "Attempted"
        SCHEDULED = "scheduled", "Scheduled"
        SUBMITTED = "submitted", "Submitted"
        PUBLISHED = "published", "Published"
        VERIFIED = "verified", "Verified"
        REMOVED = "removed", "Removed"
        BLOCKED = "blocked", "Blocked"
        SKIPPED = "skipped", "Skipped"

    content = models.ForeignKey(Content, on_delete=models.CASCADE, related_name="publications")
    channel = models.ForeignKey(Channel, on_delete=models.PROTECT, related_name="publications")
    status = models.CharField(max_length=12, choices=Status, default=Status.PLANNED)
    scheduled_for = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    checked_on = models.DateField(null=True, blank=True)
    url = models.URLField(max_length=900, blank=True)
    notes = models.TextField(blank=True)
    source_key = models.CharField(max_length=120, null=True, blank=True, unique=True, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["content", "channel"], name="one_publication_per_content_and_channel"),
            models.CheckConstraint(condition=Q(status__in=[
                "planned", "draft", "attempted", "scheduled", "submitted", "published",
                "verified", "removed", "blocked", "skipped",
            ]), name="publication_known_status"),
            models.CheckConstraint(
                condition=~Q(status="scheduled") | Q(scheduled_for__isnull=False),
                name="scheduled_publication_has_time",
            ),
        ]
        indexes = [models.Index(fields=["channel", "status"])]

    def __str__(self):
        return f"{self.content} · {self.channel}"


class PlaybookItem(models.Model):
    channel = models.ForeignKey(Channel, on_delete=models.PROTECT, related_name="playbook")
    format = models.CharField(max_length=20, choices=Format)
    days_before = models.PositiveSmallIntegerField(
        default=14, null=True, blank=True,
        help_text="Leave blank for an optional idea with no deadline.",
    )
    enabled = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["channel", "format"], name="one_playbook_item_per_channel_format"),
        ]
        ordering = ["-days_before", "channel__name", "format"]

    def __str__(self):
        return f"{self.channel} · {self.get_format_display()}"


class PlaybookDecision(models.Model):
    edition = models.ForeignKey(Edition, on_delete=models.CASCADE, related_name="playbook_decisions")
    item = models.ForeignKey(PlaybookItem, on_delete=models.CASCADE)
    skip_reason = models.CharField(max_length=250)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["edition", "item"], name="one_decision_per_edition_playbook_item"),
        ]


class PosterLocation(models.Model):
    name = models.CharField(max_length=200, unique=True)
    address = models.CharField(max_length=250)
    district = models.CharField(max_length=80, blank=True)
    category = models.CharField(max_length=100, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True,
                                   validators=[MinValueValidator(-90), MaxValueValidator(90)])
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True,
                                    validators=[MinValueValidator(-180), MaxValueValidator(180)])
    website = models.URLField(max_length=700, blank=True)
    priority = models.PositiveSmallIntegerField(default=2, validators=[MinValueValidator(1), MaxValueValidator(4)])
    approach = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    researched_on = models.DateField(null=True, blank=True)
    source_id = models.PositiveIntegerField(null=True, blank=True, unique=True, editable=False)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(latitude__isnull=True, longitude__isnull=True) | Q(
                    latitude__range=(-90, 90), longitude__range=(-180, 180),
                    latitude__isnull=False, longitude__isnull=False,
                ),
                name="valid_coordinate_pair",
            ),
            models.CheckConstraint(condition=Q(priority__range=(1, 4)), name="poster_priority_range"),
        ]

    def __str__(self):
        return self.name


class PosterTarget(models.Model):
    class Status(models.TextChoices):
        PROSPECT = "to_ask", "To ask"
        CHECK = "needs_eligibility_check", "Check eligibility"
        CONTACTED = "contacted", "Contacted"
        RETURN = "return", "Come back later"
        APPROVED = "approved", "Approved"
        DECLINED = "declined", "Declined"
        UNAVAILABLE = "unavailable", "Unavailable"
        PLACED = "placed", "Placed"
        ALREADY_HUNG = "already_hung", "Already hung"

    edition = models.ForeignKey(Edition, on_delete=models.CASCADE, related_name="poster_targets")
    location = models.ForeignKey(PosterLocation, on_delete=models.PROTECT, related_name="targets")
    status = models.CharField(max_length=26, choices=Status, default=Status.PROSPECT)
    updated_on = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["edition", "location"], name="one_poster_target_per_edition_location"),
        ]

    def __str__(self):
        return f"{self.location} · UE{self.edition.number}"


class PosterVisit(models.Model):
    target = models.ForeignKey(PosterTarget, on_delete=models.CASCADE, related_name="visits")
    visited_on = models.DateField(null=True, blank=True)
    visited_at = models.DateTimeField(null=True, blank=True)
    recorded_on = models.DateField()
    outcome = models.CharField(max_length=80)
    permission_scope = models.CharField(max_length=120, blank=True)
    a1_count = models.PositiveIntegerField(null=True, blank=True)
    a2_count = models.PositiveIntegerField(null=True, blank=True)
    flyer_count = models.PositiveIntegerField(null=True, blank=True)
    fee_eur = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True,
                                  validators=[MinValueValidator(0)])
    notes = models.TextField(blank=True)
    source_id = models.PositiveIntegerField(null=True, blank=True, unique=True, editable=False)

    class Meta:
        ordering = ["-recorded_on", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(fee_eur__gte=0) | Q(fee_eur__isnull=True), name="nonnegative_visit_fee"),
        ]


class PosterPermission(models.Model):
    class Scope(models.TextChoices):
        POSTERS = "posters", "Posters"
        FLYERS = "flyers", "Flyers"
        ALL = "all_materials", "All materials"

    class Outcome(models.TextChoices):
        APPROVED = "approved", "Approved"
        DECLINED = "declined", "Declined"
        UNKNOWN = "unknown", "Unconfirmed"

    location = models.ForeignKey(PosterLocation, on_delete=models.PROTECT, related_name="permissions")
    edition = models.ForeignKey(Edition, on_delete=models.PROTECT, null=True, blank=True, related_name="poster_permissions")
    scope = models.CharField(max_length=16, choices=Scope)
    outcome = models.CharField(max_length=10, choices=Outcome)
    occurred_on = models.DateField(null=True, blank=True)
    recorded_at = models.DateTimeField()
    source_kind = models.CharField(max_length=40, blank=True)
    source_text = models.TextField(blank=True)
    source_key = models.CharField(max_length=180, null=True, blank=True, unique=True, editable=False)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-recorded_at", "-id"]
        indexes = [models.Index(fields=["location", "edition", "scope"])]


class TeamInvite(models.Model):
    label = models.CharField(max_length=100)
    token_digest = models.CharField(max_length=64, unique=True, editable=False)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False)
    issued_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    max_uses = models.PositiveSmallIntegerField()
    uses = models.PositiveSmallIntegerField(default=0, editable=False)
    revoked_at = models.DateTimeField(null=True, editable=False)

    class Meta:
        ordering = ["-issued_at", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(max_uses__gte=1) & Q(uses__lte=F("max_uses")),
                name="invite_uses_within_limit",
            ),
        ]

    def available_at(self, now):
        return self.revoked_at is None and self.expires_at > now and self.uses < self.max_uses


class ActivityEntry(models.Model):
    class Action(models.TextChoices):
        CREATED = "created", "Created"
        UPDATED = "updated", "Updated"
        DELETED = "deleted", "Deleted"
        JOINED = "joined", "Joined"
        REVOKED = "revoked", "Revoked"

    happened_at = models.DateTimeField(auto_now_add=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    actor_name = models.CharField(max_length=150)
    action = models.CharField(max_length=10, choices=Action)
    object_kind = models.CharField(max_length=45)
    object_id = models.PositiveBigIntegerField(null=True)
    object_label = models.CharField(max_length=250)
    edition_number = models.PositiveIntegerField(null=True)
    poster_location_id = models.PositiveBigIntegerField(null=True)
    changes = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-happened_at", "-pk"]
        indexes = [
            models.Index(fields=["edition_number", "-happened_at"]),
            models.Index(fields=["poster_location_id", "-happened_at"]),
        ]


class Task(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "To do"
        STARTED = "started", "In progress"
        WAITING = "waiting", "Waiting for reply"
        DONE = "done", "Completed"

    class Priority(models.IntegerChoices):
        HIGH = 1, "High"
        NORMAL = 2, "Normal"
        LOW = 3, "Low"

    title = models.CharField(max_length=200)
    edition = models.ForeignKey(Edition, on_delete=models.PROTECT, null=True, blank=True, related_name="tasks")
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    due = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status, default=Status.OPEN)
    priority = models.PositiveSmallIntegerField(choices=Priority, default=Priority.NORMAL)
    notes = models.TextField(blank=True)
    item = models.ForeignKey(PlaybookItem, on_delete=models.PROTECT, null=True, blank=True)
    engagement = models.OneToOneField(Engagement, on_delete=models.PROTECT, null=True, blank=True)

    class Meta:
        ordering = [F("due").asc(nulls_last=True), "priority", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["edition", "item"], name="task_per_checklist_item"),
            models.CheckConstraint(
                condition=Q(item=None, engagement=None) | (
                    Q(edition__isnull=False) & (Q(item=None) | Q(engagement=None))
                ), name="task_link_requires_edition",
            ),
        ]

    def __str__(self):
        return self.title
