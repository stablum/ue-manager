import hashlib
import secrets
from datetime import timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Max, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_http_methods

from .activity import record
from .models import ActivityEntry, Edition, TeamInvite
from .views import edition_page


class InviteForm(forms.Form):
    label = forms.CharField(max_length=100, initial="Team invitation")
    seats = forms.IntegerField(min_value=1, max_value=100, initial=10, label="Accounts allowed")
    expires_in = forms.IntegerField(min_value=1, max_value=30, initial=7, label="Valid for days")


class JoinForm(UserCreationForm):
    code = forms.CharField(max_length=128, label="Invite code",
                           widget=forms.PasswordInput(render_value=True, attrs={"autocomplete": "off"}))
    field_order = ["code", "username", "password1", "password2"]


def invite_digest(code):
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


@login_required
@require_http_methods(["GET", "POST"])
@never_cache
def team_invites(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    form = InviteForm(request.POST if request.method == "POST" else None)
    link = None
    if request.method == "POST" and form.is_valid():
        code = secrets.token_urlsafe(32)
        with transaction.atomic():
            invite = TeamInvite.objects.create(
                label=form.cleaned_data["label"], token_digest=invite_digest(code), issued_by=request.user,
                expires_at=timezone.now() + timedelta(days=form.cleaned_data["expires_in"]),
                max_uses=form.cleaned_data["seats"],
            )
            record(request.user, ActivityEntry.Action.CREATED, "Team invite", invite.label, object_id=invite.pk)
        link = request.build_absolute_uri(reverse("join-team")) + "#" + code
        form = InviteForm()
    now = timezone.now()
    invites = [{"item": invite, "available": invite.available_at(now)} for invite in TeamInvite.objects.all()]
    edition = Edition.objects.exclude(state=Edition.State.ARCHIVED).first() or Edition.objects.first()
    return edition_page(request, edition, "campaigns/team_invites.html", section="team", form=form, invites=invites, link=link)


@login_required
@require_POST
def revoke_invite(request, pk):
    if not request.user.is_superuser:
        raise PermissionDenied
    with transaction.atomic():
        invite = get_object_or_404(TeamInvite.objects.select_for_update(), pk=pk)
        if invite.revoked_at is None:
            invite.revoked_at = timezone.now()
            invite.save(update_fields=["revoked_at"])
            record(request.user, ActivityEntry.Action.REVOKED, "Team invite", invite.label, object_id=invite.pk)
            messages.success(request, "Invite link revoked.")
    return redirect("team-invites")


@require_http_methods(["GET", "POST"])
@never_cache
def join_team(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = JoinForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                invite = TeamInvite.objects.select_for_update().filter(
                    token_digest=invite_digest(form.cleaned_data["code"]),
                ).first()
                if invite is None or not invite.available_at(timezone.now()):
                    form.add_error("code", "This invite link is invalid, expired, revoked, or already full.")
                else:
                    member = form.save()
                    invite.uses += 1
                    invite.save(update_fields=["uses"])
                    record(member, ActivityEntry.Action.JOINED, "Team", invite.label, object_id=invite.pk)
                    login(request, member)
                    return redirect("home")
        except IntegrityError:
            form.add_error("username", "That username is already in use.")
    return render(request, "registration/join_team.html", {"form": form})


@login_required
def activity_feed(request, number=None):
    edition = get_object_or_404(Edition, number=number) if number else None
    entries = ActivityEntry.objects.all()
    if edition:
        entries = entries.filter(edition_number=edition.number)
    query = request.GET.get("q", "").strip()
    if query:
        entries = entries.filter(Q(actor_name__icontains=query) | Q(object_label__icontains=query)
                                 | Q(object_kind__icontains=query))
    actor = request.GET.get("actor", "")
    if actor:
        entries = entries.filter(actor_name=actor)
    page = Paginator(entries, 40).get_page(request.GET.get("page"))
    return edition_page(request, edition, "campaigns/activity_feed.html", section="activity", page=page, query=query, actor=actor)


@login_required
def members(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    accounts = get_user_model().objects.annotate(recent=Max("activityentry__happened_at")).order_by("username")
    edition = Edition.objects.exclude(state=Edition.State.ARCHIVED).first() or Edition.objects.first()
    return edition_page(request, edition, "campaigns/team.html", section="team", accounts=accounts)


@login_required
@require_POST
def member_status(request, pk):
    if not request.user.is_superuser or pk == request.user.pk:
        raise PermissionDenied
    account = get_object_or_404(get_user_model().objects.select_for_update(), pk=pk, is_superuser=False, is_staff=False)
    state = request.POST.get("state")
    if state not in ("activate", "deactivate"):
        raise PermissionDenied
    account.is_active = state == "activate"
    account.save(update_fields=["is_active"])
    messages.success(request, f"{account.username} is now {'active' if account.is_active else 'inactive'}.")
    return redirect("team")
