from django import forms

from .models import (
    Content, Edition, Engagement, Format, Person, PosterLocation, PosterPermission,
    PosterTarget, PosterVisit, Publication, RoleRequirement, PlaybookDecision, SetRecording,
)
from .services import previous_edition, recording_artists


DATETIME = forms.DateTimeInput(format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"})
DATE = forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})
NOTES = forms.Textarea(attrs={"rows": 4})


class EditionForm(forms.ModelForm):
    class Meta:
        model = Edition
        fields = ["number", "state", "starts_at", "ends_at", "venue", "event_url", "tickets_url"]
        widgets = {"starts_at": DATETIME, "ends_at": DATETIME}


class RecordingPermissionForm(forms.ModelForm):
    class Meta:
        model = SetRecording
        fields = ["permission", "notes"]
        labels = {"permission": "Permission to publish this set", "notes": "Permission notes"}
        help_texts = {"notes": "Record when they replied, any platform limits, or a reference to their message."}
        widgets = {"notes": NOTES}


class ContentForm(forms.ModelForm):
    featured = forms.ModelMultipleChoiceField(queryset=Engagement.objects.none(), required=False)
    recording_artist = forms.ModelChoiceField(queryset=Person.objects.none(), required=False)

    class Meta:
        model = Content
        fields = ["title", "format", "recording_artist", "artist_spotlight", "featured", "notes"]
        widgets = {"notes": NOTES}

    def __init__(self, *args, edition, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["notes"].label = "Shared content notes"
        self.source = previous_edition(edition)
        artist = self.fields["recording_artist"]
        artist.queryset = recording_artists(self.source)
        if self.instance.recording_id:
            artist.queryset = Person.objects.filter(pk=self.instance.recording.artist_id)
            self.source = self.instance.recording.edition
            self.initial["recording_artist"] = self.instance.recording.artist_id
            artist.disabled = True
            self.fields["format"].disabled = True
        if self.source:
            artist.label = f"UE {self.source.number} artist for live recordings"
        else:
            del self.fields["recording_artist"]
        self.fields["featured"].queryset = edition.engagements.select_related("person", "role")
        self.fields["featured"].help_text = "Choose the artists featured in this piece."
        self.fields["artist_spotlight"].help_text = "Counts toward the artist-focused promotion checklist."

    def clean(self):
        data = super().clean()
        if data.get("artist_spotlight") and not data.get("featured"):
            self.add_error("featured", "Choose at least one participant for the artist spotlight.")
        if data.get("format") == Format.RECORDING and self.source:
            artist = data.get("recording_artist")
            if not artist and self.fields["recording_artist"].queryset.exists():
                self.add_error("recording_artist", "Choose the artist whose set was recorded.")
            if artist and Content.objects.filter(
                edition=self.instance.edition, recording__edition=self.source, recording__artist=artist,
            ).exclude(pk=self.instance.pk).exists():
                self.add_error("recording_artist", "This set already exists. Reuse its content for another channel.")
        return data

    def save(self, commit=True):
        artist = self.cleaned_data.get("recording_artist")
        if artist and self.instance.format == Format.RECORDING and not self.instance.recording_id:
            self.instance.recording, _ = SetRecording.objects.get_or_create(edition=self.source, artist=artist)
        return super().save(commit=commit)


class PublicationForm(forms.ModelForm):
    existing_content = forms.ModelChoiceField(
        queryset=Content.objects.none(), required=False, label="Reuse existing content",
        help_text="Select an existing piece to record it on another channel.",
    )

    class Meta:
        model = Publication
        fields = ["channel", "status", "scheduled_for", "published_at", "checked_on", "url", "notes"]
        widgets = {"scheduled_for": DATETIME, "published_at": DATETIME, "checked_on": DATE, "notes": NOTES}
        labels = {"url": "Public URL", "checked_on": "Last verified date"}

    def __init__(self, *args, edition, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["notes"].label = "Channel notes"
        if self.instance.pk:
            del self.fields["existing_content"]
        else:
            self.fields["existing_content"].queryset = edition.content.all()
            self.order_fields(["existing_content", *self.Meta.fields])

    def clean(self):
        data = super().clean()
        if data.get("status") == Publication.Status.SCHEDULED and not data.get("scheduled_for"):
            self.add_error("scheduled_for", "Set a date and time for a scheduled publication.")
        return data


class RecordingPostForm(PublicationForm):
    class Meta(PublicationForm.Meta):
        fields = ["status", "url", "published_at", "scheduled_for", "checked_on", "notes"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields.pop("existing_content", None)


class EngagementForm(forms.ModelForm):
    new_name = forms.CharField(max_length=160, required=False, label="Or enter a new name")

    class Meta:
        model = Engagement
        fields = ["person", "new_name", "role", "status", "invited_on", "starts_at", "notes"]
        widgets = {"invited_on": DATE, "starts_at": DATETIME, "notes": NOTES}
        labels = {"starts_at": "Set or session time", "person": "Artist or contributor"}

    def __init__(self, *args, edition, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.edition = edition
        self.fields["person"].required = False

    def clean(self):
        data = super().clean()
        person, name = data.get("person"), data.get("new_name")
        if bool(person) == bool(name):
            self.add_error("person", "Choose an existing participant or enter a new name.")
        if name:
            data["person"] = Person.objects.filter(name__iexact=name).order_by("id").first()
        if data.get("person") and data.get("role"):
            same = Engagement.objects.filter(
                edition=self.instance.edition, person=data["person"], role=data["role"],
            ).exclude(pk=self.instance.pk)
            if same.exists():
                self.add_error("role", "This participant already has that role in this edition.")
        return data

    def save(self, commit=True):
        if not self.cleaned_data["person"]:
            self.instance.person, _ = Person.objects.get_or_create(name=self.cleaned_data["new_name"])
        return super().save(commit=commit)


class RequirementForm(forms.ModelForm):
    class Meta:
        model = RoleRequirement
        fields = ["needed"]
        labels = {"needed": "People needed"}


class PlaybookDecisionForm(forms.ModelForm):
    class Meta:
        model = PlaybookDecision
        fields = ["skip_reason"]
        labels = {"skip_reason": "Why skip this for this edition?"}


class PosterLocationForm(forms.ModelForm):
    class Meta:
        model = PosterLocation
        fields = ["name", "address", "district", "category", "latitude", "longitude",
                  "website", "priority", "approach", "notes"]
        widgets = {"notes": NOTES, "approach": NOTES}


class PosterTargetForm(forms.ModelForm):
    class Meta:
        model = PosterTarget
        fields = ["status", "notes"]
        widgets = {"notes": NOTES}


class PosterVisitForm(forms.ModelForm):
    outcome = forms.ChoiceField(choices=[
        ("placed", "Placed"), ("return", "Come back later"), ("approved", "Approved"), ("declined", "Declined"),
        ("unavailable", "Unavailable"), ("check", "Checked / no decision"), ("removed", "Removed"),
    ])

    class Meta:
        model = PosterVisit
        fields = ["outcome", "visited_on", "visited_at", "recorded_on", "a1_count", "a2_count", "flyer_count", "fee_eur", "notes"]
        widgets = {"visited_on": DATE, "visited_at": DATETIME, "recorded_on": DATE, "notes": NOTES}


class PosterPermissionForm(forms.ModelForm):
    standing = forms.BooleanField(required=False, label="Applies across editions")

    class Meta:
        model = PosterPermission
        fields = ["scope", "outcome", "occurred_on", "source_text", "notes"]
        widgets = {"occurred_on": DATE, "notes": NOTES, "source_text": NOTES}
        labels = {"source_text": "What was communicated?"}
