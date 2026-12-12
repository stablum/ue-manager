from collections import Counter, defaultdict
from datetime import timedelta
from hashlib import sha256
from itertools import groupby

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.db import IntegrityError, transaction
from django.db.models import Prefetch, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.http import require_POST

from . import forms
from .guide import guide_paths
from .models import (
    ActivityEntry, Channel, Content, Edition, Engagement, Format, PlaybookDecision, PlaybookItem,
    PosterLocation, PosterTarget, Publication, Role, RoleRequirement, SetRecording, Task,
)
from .services import (
    LIVE, PLACED, SET_PLATFORMS, create_role_requirements, current_permissions, previous_edition,
    recording_artists, recording_rows, schedule,
)


def setup_owner(request):
    account_model = get_user_model()
    if not settings.OWNER_SETUP_HASH or account_model.objects.exists() or not Edition.objects.exists():
        raise Http404
    form = UserCreationForm(request.POST if request.method == "POST" else None, initial={"username": "organizer"})
    if request.method == "POST":
        token = request.POST.get("setup_code", "")
        valid_code = constant_time_compare(sha256(token.encode()).hexdigest(), settings.OWNER_SETUP_HASH)
        if not valid_code:
            form.add_error(None, "The setup code does not match.")
        elif form.is_valid():
            with transaction.atomic():
                if Edition.objects.select_for_update().order_by("pk").first() is None or account_model.objects.exists():
                    raise Http404
                owner = form.save(commit=False)
                owner.is_staff = True
                owner.is_superuser = True
                owner.save()
            login(request, owner)
            return redirect("home")
    return render(request, "registration/setup_owner.html", {"form": form})


def edition_page(request, number, template, **context):
    return render(request, template, {
        "edition": number, "editions": Edition.objects.all(), **context,
    })


def save_form(request, form, route, **route_kwargs):
    if request.method != "POST" or not form.is_valid():
        return None
    try:
        with transaction.atomic():
            saved = form.save()
            if isinstance(saved, Edition):
                create_role_requirements(saved)
    except IntegrityError:
        form.add_error(None, "This record conflicts with an existing entry.")
        return None
    messages.success(request, "Saved.")
    if isinstance(saved, Edition):
        route_kwargs["number"] = saved.number
    return redirect(route, **route_kwargs)


@login_required
def home(request):
    selected = Edition.objects.exclude(state=Edition.State.ARCHIVED).first() or Edition.objects.first()
    if selected:
        return redirect("overview", number=selected.number)
    return render(request, "campaigns/empty.html")


@login_required
def edit_edition(request, number=None):
    edition = get_object_or_404(Edition, number=number) if number else None
    form = forms.EditionForm(request.POST if request.method == "POST" else None, instance=edition)
    saved = save_form(request, form, "overview")
    return saved or edition_page(request, edition, "campaigns/form.html",
                                form=form, title="Edit edition" if edition else "New edition")


@login_required
def overview(request, number):
    edition = get_object_or_404(Edition, number=number)
    checklist, roster, artists = schedule(edition)
    open_items = [item for item in checklist if not (item["optional"] or item["complete"] or item["decision"])]
    today = timezone.localdate()
    week = today + timedelta(days=6)
    assignments = edition.tasks.exclude(status=Task.Status.DONE).select_related("assignee")
    mine = assignments.filter(assignee=request.user)
    sets = recording_rows(edition, previous_edition(edition))
    outstanding_roles = [role for role in roster if role["needed"] > role["invited"]]
    publications = Publication.objects.filter(content__edition=edition).select_related("channel", "content")
    return edition_page(
        request, edition, "campaigns/overview.html", section="overview",
        days_left=(timezone.localtime(edition.starts_at).date() - today).days if edition.starts_at else None,
        mine=mine[:4], today=today, due_week=assignments.filter(due__range=(today, week)).count(),
        late=assignments.filter(due__lt=today).count(),
        invited=edition.engagements.filter(status=Engagement.Status.INVITED).count(),
        approved=edition.poster_targets.filter(status=PosterTarget.Status.APPROVED).count(),
        permissions=sum(row["permission"] in ("unknown", "requested") for row in sets),
        reviews=sum(row["review"] for row in sets),
        open_items=open_items[:6], role_gaps=outstanding_roles, recent=publications[:6],
        open_count=len(open_items), overdue_count=sum(item["overdue"] for item in open_items),
        published_count=publications.filter(status__in=LIVE).count(),
        poster_count=edition.poster_targets.filter(status__in=PLACED).count(),
        artist_count=sum(row["complete"] for row in artists), artist_total=len(artists),
    )


@login_required
def checklist(request, number):
    edition = get_object_or_404(Edition, number=number)
    items, roster, artists = schedule(edition)
    tasks = {task.item_id: task for task in edition.tasks.filter(item__isnull=False).select_related("assignee")}
    for row in items:
        row["task"] = tasks.get(row["item"].pk)
    show = request.GET.get("show", "open")
    if show != "all":
        items = [row for row in items if not (row["complete"] or row["decision"])]
        artists = [row for row in artists if not row["complete"]]
    return edition_page(request, edition, "campaigns/checklist.html", section="checklist",
                        items=[row for row in items if not row["optional"]],
                        ideas=[row for row in items if row["optional"]],
                        roster=roster, artists=artists, show=show)


@login_required
def skip_checklist_item(request, number, pk):
    edition = get_object_or_404(Edition, number=number)
    item = get_object_or_404(PlaybookItem, pk=pk)
    decision = PlaybookDecision.objects.filter(edition=edition, item=item).first()
    decision = decision or PlaybookDecision(edition=edition, item=item)
    form = forms.PlaybookDecisionForm(request.POST if request.method == "POST" else None, instance=decision)
    saved = save_form(request, form, "checklist", number=number)
    return saved or edition_page(request, edition, "campaigns/form.html",
                                title=f"Skip {item}", form=form, back="checklist")


@login_required
@require_POST
def restore_checklist_item(request, number, pk):
    get_object_or_404(PlaybookDecision, edition__number=number, item_id=pk).delete()
    return redirect("checklist", number=number)


@login_required
def channels(request, number):
    edition = get_object_or_404(Edition, number=number)
    query = request.GET.get("q", "").strip()
    kind = request.GET.get("kind", "")
    available = Channel.objects.select_related("parent")
    if kind in Channel.Kind.values:
        available = available.filter(kind=kind)
    if query:
        available = available.filter(Q(name__icontains=query) | Q(guidance__icontains=query))
    publications_by_channel = defaultdict(list)
    publications = Publication.objects.filter(content__edition=edition).select_related("content", "channel")
    for record in publications:
        publications_by_channel[record.channel_id].append(record)
        if record.channel.parent_id:
            publications_by_channel[record.channel.parent_id].append(record)
    groups = []
    for category, records in groupby(available, key=lambda channel: channel.get_kind_display()):
        group = []
        for channel in records:
            entries = publications_by_channel[channel.pk]
            group.append({
                "channel": channel, "last": entries[0] if entries else None,
                "live": sum(record.status in LIVE for record in entries), "recorded": len(entries),
            })
        groups.append((category, group))
    return edition_page(request, edition, "campaigns/channels.html", section="channels",
                        groups=groups, kinds=Channel.Kind.choices, kind=kind, query=query)


@login_required
def guide(request, number=None):
    if number is None:
        edition = Edition.objects.exclude(state=Edition.State.ARCHIVED).first() or Edition.objects.first()
        if edition:
            return redirect("edition-guide", number=edition.number)
        return edition_page(request, None, "campaigns/guide.html", section="guide")
    edition = get_object_or_404(Edition, number=number)
    source = previous_edition(edition)
    paths = guide_paths(edition, source)
    topic = request.GET.get("topic", "publication")
    if topic not in paths:
        topic = "publication"
    return edition_page(request, edition, "campaigns/guide.html", section="guide",
                        source=source, paths=paths, topic=topic, selected=paths[topic])


@login_required
def recordings(request, number):
    edition = get_object_or_404(Edition, number=number)
    source = previous_edition(edition)
    rows = recording_rows(edition, source)
    unassigned = edition.content.filter(format=Format.RECORDING, recording__isnull=True).prefetch_related("publications")
    return edition_page(
        request, edition, "campaigns/recordings.html", section="recordings", source=source,
        rows=rows, unassigned=unassigned,
        granted=sum(row["permission"] == SetRecording.Permission.GRANTED for row in rows),
        soundcloud=sum("soundcloud" in row["live"] for row in rows),
        youtube=sum("youtube" in row["live"] for row in rows),
    )


def recording_context(number, source_number, artist_id):
    edition = get_object_or_404(Edition, number=number)
    source = previous_edition(edition)
    if not source or source.number != source_number:
        raise Http404
    artist = get_object_or_404(recording_artists(source), pk=artist_id)
    return edition, source, artist


@login_required
def recording_permission(request, number, source_number, artist_id):
    edition, source, artist = recording_context(number, source_number, artist_id)
    recording = source.recordings.filter(artist=artist).first() or SetRecording(edition=source, artist=artist)
    form = forms.RecordingPermissionForm(request.POST if request.method == "POST" else None, instance=recording)
    saved = save_form(request, form, "recordings", number=number)
    return saved or edition_page(request, edition, "campaigns/form.html", section="recordings",
                                form=form, title=f"Permission · {recording}", back="recordings")


@login_required
def recording_post(request, number, source_number, artist_id, platform):
    edition, source, artist = recording_context(number, source_number, artist_id)
    if platform not in SET_PLATFORMS:
        raise Http404
    channel = get_object_or_404(Channel, slug=platform)
    recording = source.recordings.filter(artist=artist).first()
    content = recording.promotions.filter(edition=edition).first() if recording else None
    post = content.publications.filter(channel=channel).first() if content else None
    form = forms.RecordingPostForm(request.POST if request.method == "POST" else None,
                                   edition=edition, instance=post)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                recording, _ = SetRecording.objects.get_or_create(edition=source, artist=artist)
                content, _ = Content.objects.get_or_create(
                    edition=edition, recording=recording, defaults={"title": str(recording), "format": Format.RECORDING},
                )
                saved = form.save(commit=False)
                saved.content = content
                saved.channel = channel
                saved.save()
        except IntegrityError:
            form.add_error(None, "This post changed while you were editing. Reload to review it.")
        else:
            messages.success(request, f"Saved {artist} on {channel}.")
            return redirect("recordings", number=number)
    return edition_page(request, edition, "campaigns/recording_post.html", section="recordings",
                        source=source, artist=artist, channel=channel, recording=recording, form=form)


@login_required
def publications(request, number):
    edition = get_object_or_404(Edition, number=number)
    records = (Publication.objects.filter(content__edition=edition)
               .select_related("content__recording__artist", "content__recording__edition", "channel")
               .prefetch_related("content__featured__person"))
    filters = {name: request.GET.get(name, "") for name in ("channel", "status", "format", "q")}
    if filters["channel"]:
        records = records.filter(Q(channel__slug=filters["channel"]) | Q(channel__parent__slug=filters["channel"]))
    if filters["status"] in Publication.Status.values:
        records = records.filter(status=filters["status"])
    if filters["format"] in Format.values:
        records = records.filter(content__format=filters["format"])
    if filters["q"]:
        records = records.filter(
            Q(content__title__icontains=filters["q"])
            | Q(notes__icontains=filters["q"])
            | Q(content__featured__person__name__icontains=filters["q"])
            | Q(content__recording__artist__name__icontains=filters["q"]),
        ).distinct()
    return edition_page(request, edition, "campaigns/publications.html", section="publications",
                        records=records, filters=filters, channels=Channel.objects.all(),
                        statuses=Publication.Status.choices, formats=Format.choices)


@login_required
def edit_publication(request, number, pk=None):
    edition = get_object_or_404(Edition, number=number)
    publication = get_object_or_404(Publication.objects.select_related("content"), pk=pk,
                                    content__edition=edition) if pk else None
    content = publication.content if publication else Content(edition=edition)
    values = request.POST if request.method == "POST" else None
    channel = Channel.objects.filter(slug=request.GET.get("channel", "")).first()
    recording = content.recording
    quick = request.GET.get("quick") if not pk else None
    initial = {"channel": channel}
    if quick == "post":
        initial.update(status="published", published_at=timezone.now())
    elif quick == "listing":
        initial["status"] = "submitted"
    form = forms.PublicationForm(values, edition=edition, instance=publication,
                                 initial=initial if not pk else None)
    content_form = forms.ContentForm(values, edition=edition, instance=content, prefix="content",
                                    initial={"format": "listing" if quick == "listing" else request.GET.get("format"),
                                             "artist_spotlight": bool(request.GET.getlist("featured")),
                                             "featured": request.GET.getlist("featured")} if not pk else None)
    if request.method == "POST" and form.is_valid():
        reuse = form.cleaned_data.get("existing_content")
        if reuse or content_form.is_valid():
            try:
                with transaction.atomic():
                    if not reuse:
                        content_form.save()
                    record = form.save(commit=False)
                    record.content = reuse or content
                    record.save()
                messages.success(request, "Publication saved.")
                return redirect("recordings" if record.content.recording_id else "publications", number=number)
            except IntegrityError:
                form.add_error("channel", "This content is already recorded on that channel.")
    return edition_page(request, edition, "campaigns/publication_form.html", section="publications",
                        form=form, content_form=content_form, editing=publication, quick=quick,
                        set_artist=recording.artist if recording else None, recording=recording)


@login_required
def roster(request, number):
    edition = get_object_or_404(Edition, number=number)
    _, requirements, artists = schedule(edition)
    artist_status = {row["engagement"].pk: row["complete"] for row in artists}
    tasks = {task.engagement_id: task for task in edition.tasks.filter(engagement__isnull=False).select_related("assignee")}
    for requirement in requirements:
        requirement["entries"] = [
            {"entry": person, "task": tasks.get(person.pk), "artist_promo": artist_status.get(person.pk)}
            for person in requirement["people"]
        ]
    return edition_page(request, edition, "campaigns/roster.html", section="roster", requirements=requirements)


@login_required
def edit_engagement(request, number, pk=None):
    edition = get_object_or_404(Edition, number=number)
    engagement = get_object_or_404(edition.engagements, pk=pk) if pk else None
    role = Role.objects.filter(slug=request.GET.get("role", "")).first()
    initial = {} if pk else {"role": role}
    if request.GET.get("contact") and (not engagement or engagement.status == Engagement.Status.PROPOSED):
        initial.update(status="invited", invited_on=timezone.localdate())
    form = forms.EngagementForm(request.POST if request.method == "POST" else None,
                                edition=edition, instance=engagement, initial=initial)
    saved = save_form(request, form, "roster", number=number)
    return saved or edition_page(request, edition, "campaigns/form.html", form=form, back="roster",
                                title="Edit participant" if engagement else "Add participant")


@login_required
def edit_requirement(request, number, slug):
    edition = get_object_or_404(Edition, number=number)
    role = get_object_or_404(Role, slug=slug)
    requirement = edition.role_requirements.filter(role=role).first()
    requirement = requirement or RoleRequirement(edition=edition, role=role, needed=role.default_count)
    form = forms.RequirementForm(request.POST if request.method == "POST" else None, instance=requirement)
    saved = save_form(request, form, "roster", number=number)
    return saved or edition_page(request, edition, "campaigns/form.html", title=role.name, form=form, back="roster")


@login_required
def posters(request, number):
    edition = get_object_or_404(Edition, number=number)
    query = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "")
    locations = PosterLocation.objects.prefetch_related(
        Prefetch("targets", queryset=edition.poster_targets.all(), to_attr="for_edition"),
    )
    if query:
        locations = locations.filter(Q(name__icontains=query) | Q(address__icontains=query) | Q(district__icontains=query))
    listing, points, counts = [], [], Counter()
    for location in locations:
        target = next(iter(location.for_edition), None)
        status = target.status if target else "unplanned"
        counts[status] += 1
        if status_filter == "placed" and status not in PLACED:
            continue
        if status_filter and status_filter != "placed" and status != status_filter:
            continue
        label = target.get_status_display() if target else "Unplanned"
        listing.append({"location": location, "status": status, "label": label})
        if location.latitude is not None:
            points.append({
                "id": location.pk, "lat": float(location.latitude), "lng": float(location.longitude),
                "name": location.name, "status": status, "label": label, "address": location.address,
            })
    return edition_page(request, edition, "campaigns/posters.html", section="posters",
                        listing=listing, points=points, status_filter=status_filter, query=query,
                        placed=sum(counts[status] for status in PLACED), total=sum(counts.values()))


@login_required
def edit_location(request, number, pk=None):
    edition = get_object_or_404(Edition, number=number)
    location = get_object_or_404(PosterLocation, pk=pk) if pk else None
    form = forms.PosterLocationForm(request.POST if request.method == "POST" else None, instance=location)
    saved = save_form(request, form, "posters", number=number)
    return saved or edition_page(request, edition, "campaigns/form.html", form=form, back="posters",
                                title="Edit poster location" if location else "Add poster location")


@login_required
def poster_detail(request, number, pk):
    edition = get_object_or_404(Edition, number=number)
    location = get_object_or_404(PosterLocation, pk=pk)
    target = edition.poster_targets.filter(location=location).first()
    if target is None:
        target = PosterTarget(edition=edition, location=location)
    form = forms.PosterTargetForm(request.POST if request.method == "POST" else None, instance=target)
    if request.method == "POST" and form.is_valid():
        edition.poster_targets.update_or_create(
            location=location, defaults={**form.cleaned_data, "updated_on": timezone.localdate()},
        )
        messages.success(request, "Poster plan saved.")
        return redirect("poster-detail", number=number, pk=pk)
    return edition_page(request, edition, "campaigns/poster_detail.html", section="posters",
                        location=location, target=target, form=form,
                        visits=target.visits.all() if target.pk else [],
                        permissions=current_permissions(location, edition),
                        changes=ActivityEntry.objects.filter(poster_location_id=location.pk).filter(
                            Q(edition_number=edition.number) | Q(edition_number__isnull=True),
                        )[:10])


@login_required
def log_visit(request, number, pk):
    edition = get_object_or_404(Edition, number=number)
    location = get_object_or_404(PosterLocation, pk=pk)
    quick = request.POST.get("quick")
    values = request.POST if request.method == "POST" else None
    if quick:
        if quick not in ("placed", "declined", "return"):
            raise Http404
        now = timezone.now()
        today = timezone.localdate(now)
        values = {"outcome": quick, "visited_on": today, "visited_at": now,
                  "recorded_on": today, "notes": request.POST.get("notes", "")}
    form = forms.PosterVisitForm(values,
                                initial={"recorded_on": timezone.localdate()})
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            target, _ = PosterTarget.objects.select_for_update().get_or_create(edition=edition, location=location)
            if quick and target.status == quick and target.visits.filter(
                outcome=quick, visited_at__gte=now - timedelta(seconds=10), notes=values["notes"],
            ).exists():
                messages.info(request, "This visit was just recorded.")
                return redirect("poster-detail", number=number, pk=pk)
            visit = form.save(commit=False)
            visit.target = target
            visit.save()
            if visit.outcome in PosterTarget.Status.values and (
                target.updated_on is None or visit.recorded_on >= target.updated_on
            ):
                target.status = visit.outcome
                target.updated_on = visit.recorded_on
                target.save(update_fields=["status", "updated_on"])
        messages.success(request, "Visit recorded.")
        return redirect("poster-detail", number=number, pk=pk)
    return edition_page(request, edition, "campaigns/form.html", title=f"Log a visit · {location}",
                        form=form, back="posters")


@login_required
def log_permission(request, number, pk):
    edition = get_object_or_404(Edition, number=number)
    location = get_object_or_404(PosterLocation, pk=pk)
    form = forms.PosterPermissionForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        record = form.save(commit=False)
        record.location = location
        record.edition = None if form.cleaned_data["standing"] else edition
        record.recorded_at = timezone.now()
        record.save()
        messages.success(request, "Permission observation recorded.")
        return redirect("poster-detail", number=number, pk=pk)
    return edition_page(request, edition, "campaigns/form.html", title=f"Log permission · {location}",
                        form=form, back="posters")
