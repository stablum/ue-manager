from django.contrib import admin

from .models import (
    Channel, Content, Edition, Engagement, Person, PlaybookDecision, PlaybookItem,
    PosterLocation, PosterPermission, PosterTarget, PosterVisit, Publication, Role, RoleRequirement,
)


@admin.register(Channel)
class ChannelAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "parent", "active")
    list_filter = ("kind", "active")
    search_fields = ("name", "guidance")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Publication)
class PublicationAdmin(admin.ModelAdmin):
    list_display = ("content", "channel", "status", "published_at", "checked_on")
    list_filter = ("status", "channel", "content__edition")
    search_fields = ("content__title", "notes", "url")
    list_select_related = ("content", "channel")


@admin.register(PosterLocation)
class PosterLocationAdmin(admin.ModelAdmin):
    list_display = ("name", "district", "address", "priority")
    list_filter = ("district", "priority")
    search_fields = ("name", "address", "approach")


@admin.register(PlaybookItem)
class PlaybookAdmin(admin.ModelAdmin):
    list_display = ("channel", "format", "days_before", "enabled")
    list_filter = ("format", "enabled", "channel__kind")
    list_editable = ("days_before", "enabled")


@admin.register(PosterPermission)
class PosterPermissionAdmin(admin.ModelAdmin):
    list_display = ("location", "edition", "scope", "outcome", "recorded_at")
    list_filter = ("scope", "outcome", "edition")

    def has_change_permission(self, request, obj=None):
        return obj is None and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.site_header = "Unknown Electronics · Management settings"
admin.site.site_title = "UE Management"
admin.site.register([Content, Edition, Engagement, Person, PlaybookDecision,
                     PosterTarget, PosterVisit, Role, RoleRequirement])
