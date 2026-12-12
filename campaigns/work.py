from datetime import timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import Edition, Person, Task
from .services import schedule
from .views import edition_page


class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ["title", "edition", "assignee", "due", "priority", "status", "notes"]
        labels = {"assignee": "Assigned to", "due": "Due date"}
        widgets = {"due": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
                   "notes": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["edition"].empty_label = "Organization-wide"
        self.fields["assignee"].empty_label = "Unassigned"
        self.fields["assignee"].queryset = get_user_model().objects.filter(
            Q(is_active=True) | Q(pk=self.instance.assignee_id)
        ).order_by("username")
        if self.instance.item_id or self.instance.engagement_id:
            self.fields["edition"].disabled = True


def context_edition(request):
    number = request.GET.get("ue", "")
    if number.isdecimal() and len(number) <= 9:
        return get_object_or_404(Edition, number=int(number))
    return Edition.objects.exclude(state=Edition.State.ARCHIVED).first() or Edition.objects.first()


@login_required
def tasks(request):
    edition = context_edition(request)
    scope = request.GET.get("scope", "mine")
    records = Task.objects.select_related("edition", "assignee")
    if scope == "edition" and edition:
        records = records.filter(edition=edition)
    elif scope == "free":
        records = records.filter(assignee=None)
    elif scope != "all":
        scope = "mine"
        records = records.filter(assignee=request.user)
    status = request.GET.get("status", "")
    today = timezone.localdate()
    if status in Task.Status.values:
        records = records.filter(status=status)
    else:
        records = records.exclude(status=Task.Status.DONE)
        if status == "late":
            records = records.filter(due__lt=today)
        elif status == "week":
            records = records.filter(due__range=(today, today + timedelta(days=6)))
    return edition_page(request, edition, "campaigns/tasks.html", section="tasks", tasks=records,
                        scope=scope, today=today, status=status, statuses=Task.Status.choices)


@login_required
def edit_task(request, pk=None, number=None, kind=None, source=None):
    edition = get_object_or_404(Edition, number=number) if number else context_edition(request)
    task = Task(edition=edition)
    if pk:
        task = get_object_or_404(Task, pk=pk)
        edition = task.edition or edition
    elif kind:
        items, roles, _ = schedule(edition)
        if kind == "checklist":
            row = next((r for r in items if r["item"].pk == source), None)
            if not row:
                raise Http404
            task.item = row["item"]
            task.title = str(task.item)
            task.due = row["due"]
            existing = edition.tasks.filter(item=task.item).first()
        elif kind == "lineup":
            person = get_object_or_404(edition.engagements, pk=source)
            task.engagement = person
            task.title = f"Contact {person.person} · {person.role}"[:200]
            task.due = next((r["due"] for r in roles if r["role"].pk == person.role_id), None)
            existing = edition.tasks.filter(engagement=person).first()
        else:
            raise Http404
        if existing:
            messages.info(request, "There’s already a task for this. Review the existing assignment.")
            return redirect("task-edit", pk=existing.pk)
    form = TaskForm(request.POST if request.method == "POST" else None, instance=task)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                form.save()
        except IntegrityError:
            form.add_error(None, "This assignment already exists. Reload to review it.")
        else:
            messages.success(request, "Task saved.")
            return redirect("task-edit", pk=task.pk)
    return edition_page(request, edition, "campaigns/task_form.html", section="tasks", form=form, task=task)


@login_required
@require_POST
def finish_task(request, pk):
    task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
    if task.status != Task.Status.DONE:
        task.status = Task.Status.DONE
        task.save(update_fields=["status"])
        messages.success(request, f"Completed · {task.title}")
    filters = {key: request.GET[key] for key in ("ue", "scope", "status") if key in request.GET}
    return redirect(reverse("tasks", query=filters))


@login_required
def people(request):
    edition = context_edition(request)
    query = request.GET.get("q", "").strip()
    people = Person.objects.filter(name__icontains=query).prefetch_related("engagements__edition", "engagements__role")
    return edition_page(request, edition, "campaigns/people.html", people=people, query=query, section="people")


@login_required
def editions(request):
    return edition_page(request, context_edition(request), "campaigns/editions.html", section="editions")


@login_required
def quick(request, number):
    edition = get_object_or_404(Edition, number=number)
    new = reverse("publication-new", args=[number])
    actions = [
        ("publications", "I posted something", "Log a published post or story", new + "?quick=post"),
        ("channels", "I submitted a listing", "Save the submission for follow-up", new + "?quick=listing"),
        ("lineup", "I contacted an artist", "Record an invitation or reply", "#contacts"),
        ("pin", "I hung a poster", "Pick a venue and tap the outcome", reverse("posters", args=[number]) + "#locations"),
        ("recordings", "I heard back about a set", "Record permission or a refusal", reverse("recordings", args=[number])),
        ("checklist", "I completed a task", "Close an assignment", reverse("tasks", query={"ue": number})),
    ]
    contacts = edition.engagements.select_related("role", "person", "task__assignee").order_by("person__name")
    return edition_page(request, edition, "campaigns/quick.html", section="quick", actions=actions, contacts=contacts)
