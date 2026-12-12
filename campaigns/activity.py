from contextvars import ContextVar

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models.signals import m2m_changed, post_save, pre_delete, pre_save
from django.utils.text import capfirst

from . import models


request_actor = ContextVar("campaign_activity_actor", default=None)
STATUS_FIELDS = {"status", "permission", "state", "outcome", "scope", "format", "is_active", "is_staff", "is_superuser", "priority", "assignee", "due"}
SYSTEM_FIELDS = {"id", "updated_at", "updated_on", "source_key", "source_id"}


class ActivityMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method in {"GET", "HEAD", "OPTIONS"} or not request.user.is_authenticated:
            return self.get_response(request)
        actor_token = request_actor.set(request.user)
        try:
            with transaction.atomic():
                response = self.get_response(request)
                if response.status_code >= 400:
                    transaction.set_rollback(True)
                return response
        finally:
            request_actor.reset(actor_token)


def record(actor, action, kind, label, *, object_id=None, edition_number=None, location_id=None, changes=()):
    return models.ActivityEntry.objects.create(
        actor=actor, actor_name=actor.get_username(), action=action,
        object_kind=kind, object_id=object_id, object_label=str(label)[:250],
        edition_number=edition_number, poster_location_id=location_id, changes=list(changes),
    )


def auditable_fields(instance):
    if isinstance(instance, get_user_model()):
        return [instance._meta.get_field(name) for name in ("username", "is_active", "is_staff", "is_superuser")]
    return [field for field in instance._meta.concrete_fields if field.name not in SYSTEM_FIELDS]


def before_save(sender, instance, raw, using, update_fields=None, **kwargs):
    if raw or not request_actor.get() or instance.pk is None:
        return
    fields = auditable_fields(instance)
    if update_fields is not None:
        fields = [field for field in fields if field.name in update_fields or field.attname in update_fields]
    original = sender._base_manager.using(using).select_for_update().filter(pk=instance.pk).values(
        *(field.attname for field in fields),
    ).first() if fields else {}
    instance._activity_before = original or {}


def changes_for(instance, previous):
    changes = []
    for field in auditable_fields(instance):
        value = getattr(instance, field.attname)
        if field.attname not in previous or previous[field.attname] == value:
            continue
        # Django's user field labels can be lazy translations. Store plain text in JSON.
        entry = {"field": capfirst(str(field.verbose_name))}
        if field.name in STATUS_FIELDS:
            choices = dict(field.flatchoices)
            if field.name == "assignee":
                choices = {None: "Unassigned"}
                choices.update(get_user_model().objects.filter(
                    pk__in=[previous[field.attname], value],
                ).values_list("pk", "username"))
            entry["before"] = str(choices.get(previous[field.attname], previous[field.attname]))
            entry["after"] = str(choices.get(value, value))
        changes.append(entry)
    return changes


def subject(instance):
    edition = None
    location = None
    label = str(instance)
    if isinstance(instance, models.Edition):
        edition = instance
    elif isinstance(instance, models.Publication):
        edition = instance.content.edition
    elif isinstance(instance, models.SetRecording):
        edition = instance.edition
        label = f"{instance} · {instance.get_permission_display()}"
    elif isinstance(instance, models.PosterVisit):
        edition = instance.target.edition
        location = instance.target.location
        label = f"{location} · {instance.outcome.replace('_', ' ').capitalize()}"
    elif getattr(instance, "edition_id", None):
        edition = instance.edition

    if isinstance(instance, (models.PosterTarget, models.PosterPermission)):
        location = instance.location
        label = str(location)
        if isinstance(instance, models.PosterPermission):
            label += f" · {instance.get_scope_display()} · {instance.get_outcome_display()}"
    elif isinstance(instance, models.PosterLocation):
        location = instance
    elif isinstance(instance, models.PlaybookDecision):
        label = str(instance.item)
    return label, edition.number if edition else None, location.pk if location else None


def record_instance(instance, action, changes=()):
    actor = request_actor.get()
    if actor is None:
        return
    label, edition, location = subject(instance)
    record(actor, action, capfirst(instance._meta.verbose_name), label, object_id=instance.pk,
           edition_number=edition, location_id=location, changes=changes)


def after_save(sender, instance, created, raw, **kwargs):
    if raw or not request_actor.get():
        return
    if created:
        record_instance(instance, models.ActivityEntry.Action.CREATED)
        return
    changes = changes_for(instance, getattr(instance, "_activity_before", {}))
    if changes:
        record_instance(instance, models.ActivityEntry.Action.UPDATED, changes)


def before_delete(sender, instance, **kwargs):
    record_instance(instance, models.ActivityEntry.Action.DELETED)


def content_credits_changed(sender, instance, action, reverse, pk_set, **kwargs):
    if not request_actor.get() or reverse or action not in {"post_add", "post_remove", "post_clear"}:
        return
    if pk_set or action == "post_clear":
        record_instance(instance, models.ActivityEntry.Action.UPDATED, [{"field": "Featured participants"}])


def connect_activity_signals():
    tracked = [
        models.Task, models.Edition, models.Channel, models.Content, models.Publication, models.Person, models.Role,
        models.RoleRequirement, models.Engagement, models.SetRecording, models.PlaybookItem, models.PlaybookDecision,
        models.PosterLocation, models.PosterTarget, models.PosterVisit, models.PosterPermission, get_user_model(),
    ]
    for model in tracked:
        label = model._meta.label_lower
        pre_save.connect(before_save, sender=model, dispatch_uid=f"activity.before_save.{label}")
        post_save.connect(after_save, sender=model, dispatch_uid=f"activity.after_save.{label}")
        pre_delete.connect(before_delete, sender=model, dispatch_uid=f"activity.before_delete.{label}")
    m2m_changed.connect(content_credits_changed, sender=models.ContentCredit,
                         dispatch_uid="activity.content_credits_changed")
