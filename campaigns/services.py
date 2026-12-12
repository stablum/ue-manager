from collections import defaultdict
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from .models import (
    Edition, Engagement, Format, Person, PlaybookItem, PosterPermission, PosterTarget, SetRecording,
    Publication, Role, RoleRequirement,
)


LIVE = {Publication.Status.PUBLISHED, Publication.Status.VERIFIED}
ACTIVE_ENGAGEMENTS = {Engagement.Status.PROPOSED, Engagement.Status.INVITED, Engagement.Status.CONFIRMED}
PLACED = {PosterTarget.Status.PLACED, PosterTarget.Status.ALREADY_HUNG}
SET_PLATFORMS = ("soundcloud", "youtube")


def previous_edition(edition):
    return Edition.objects.filter(number__lt=edition.number).order_by("-number").first()


def recording_artists(source):
    if not source:
        return Person.objects.none()
    performers = source.engagements.filter(status=Engagement.Status.CONFIRMED, role__artist_promo=True)
    return Person.objects.filter(
        Q(pk__in=performers.values("person_id")) | Q(recordings__edition=source)
    ).distinct()


def recording_rows(edition, source):
    if not source:
        return []
    recordings = {item.artist_id: item for item in source.recordings.all()}
    posts = Publication.objects.filter(
        content__edition=edition, content__recording__edition=source, channel__slug__in=SET_PLATFORMS,
    ).select_related("channel", "content")
    by_set = defaultdict(dict)
    for post in posts:
        by_set[post.content.recording_id][post.channel.slug] = post
    rows = []
    for artist in recording_artists(source):
        recording = recordings.get(artist.pk)
        permission = recording.permission if recording else SetRecording.Permission.UNKNOWN
        platforms = by_set[recording.pk] if recording else {}
        live = {slug for slug, post in platforms.items() if post.status in LIVE}
        rows.append({
            "artist": artist, "recording": recording, "permission": permission,
            "permission_label": SetRecording.Permission(permission).label,
            "platforms": [(slug, platforms.get(slug)) for slug in SET_PLATFORMS],
            "live": live, "review": bool(live) and permission != SetRecording.Permission.GRANTED,
        })
    return rows


def recording_progress(rows, platform):
    posted = sum(platform in row["live"] for row in rows)
    exempt = {SetRecording.Permission.DECLINED, SetRecording.Permission.WITHDRAWN,
              SetRecording.Permission.UNAVAILABLE}
    complete = posted > 0
    for row in rows:
        if row["permission"] in exempt and platform not in row["live"]:
            continue
        if row["permission"] != SetRecording.Permission.GRANTED or platform not in row["live"]:
            complete = False
            break
    return complete, f"{posted} of {len(rows)} posted"


def create_role_requirements(edition):
    RoleRequirement.objects.bulk_create(
        [RoleRequirement(edition=edition, role=role, needed=role.default_count) for role in Role.objects.all()],
        ignore_conflicts=True,
    )


def schedule(edition):
    date = timezone.localdate(edition.starts_at) if edition.starts_at else None
    today = timezone.localdate()
    publications = list(Publication.objects.filter(content__edition=edition)
                        .select_related("channel", "channel__parent", "content"))
    by_coverage = defaultdict(list)
    for publication in publications:
        by_coverage[publication.channel_id, publication.content.format].append(publication)
        if publication.channel.parent_id:
            by_coverage[publication.channel.parent_id, publication.content.format].append(publication)

    skipped = {decision.item_id: decision for decision in edition.playbook_decisions.all()}
    has_posters = edition.poster_targets.filter(status__in=PLACED).exists()
    checklist = []
    sets = None
    for item in PlaybookItem.objects.filter(enabled=True, channel__active=True).select_related("channel"):
        matching = by_coverage[item.channel_id, item.format]
        complete = has_posters if item.format == Format.POSTER else any(p.status in LIVE for p in matching)
        optional = item.days_before is None
        if optional and edition.state == edition.State.ARCHIVED and not matching and item.pk not in skipped:
            continue
        due = date - timedelta(days=item.days_before) if date and not optional else None
        progress = ""
        if item.format == Format.RECORDING and item.channel.slug in SET_PLATFORMS:
            if sets is None:
                sets = recording_rows(edition, previous_edition(edition))
            if sets:
                complete, progress = recording_progress(sets, item.channel.slug)
        checklist.append({
            "progress": progress,
            "item": item, "label": str(item), "optional": optional, "due": due, "overdue": bool(due and due < today),
            "complete": complete, "decision": skipped.get(item.pk),
            "publication": matching[0] if matching else None,
        })

    engagements = list(edition.engagements.select_related("person", "role")
                       .prefetch_related("features__publications"))
    needs = {requirement.role_id: requirement for requirement in edition.role_requirements.all()}
    by_role = defaultdict(list)
    for person in engagements:
        by_role[person.role_id].append(person)
    roster = []
    for role in Role.objects.all():
        requirement = needs.get(role.pk)
        count = requirement.needed if requirement else role.default_count
        people = by_role[role.pk]
        if not count and not people:
            continue
        due = date - timedelta(days=role.invite_days_before) if date else None
        active = [person for person in people if person.status in ACTIVE_ENGAGEMENTS]
        roster.append({
            "role": role, "needed": count, "named": len(active), "people": people,
            "invited": sum(person.status != Engagement.Status.PROPOSED for person in active),
            "confirmed": sum(person.status == Engagement.Status.CONFIRMED for person in active),
            "due": due,
        })

    artist_due = date - timedelta(days=7) if date else None
    artists = [{
        "engagement": person, "due": artist_due,
        "complete": any(p.status in LIVE for c in person.features.all() if c.artist_spotlight
                        for p in c.publications.all()),
    } for person in engagements if person.role.artist_promo and person.status == Engagement.Status.CONFIRMED]
    return checklist, roster, artists


def current_permissions(location, edition):
    return location.permissions.filter(Q(edition=edition) | Q(edition__isnull=True)).select_related("edition")
