"""Task paths shown in the edition guide."""

from django.urls import reverse


def guide_paths(edition, source):
    number = edition.number
    previous = f"UE {source.number}" if source else "the previous edition"
    return {
        "publication": {
            "label": "Promote the event",
            "icon": "publications",
            "example": "One lineup announcement can have two posts. Publish it on Instagram, then reuse the same content for Facebook. Each post has its own status, date and link.",
            "steps": [
                ("checklist", "Find a gap", "Open the checklist and choose a channel and format that still need coverage.",
                 reverse("checklist", args=[number])),
                ("channels", "Check the channel", "Look up where to submit the listing or post and read the channel’s guidance.",
                 reverse("channels", args=[number])),
                ("publications", "Log the post", "Choose the channel, content and status. Add the public URL once it goes live.",
                 reverse("publication-new", args=[number])),
                ("overview", "Check coverage", "Published or verified posts close matching checklist items. Scheduled posts stay open.",
                 reverse("overview", args=[number])),
            ],
        },
        "tasks": {
            "label": "Share the work",
            "icon": "checklist",
            "example": "Assign a listing to one person. They can set Waiting for reply after submitting it. Completing a task closes the assignment. A listing counts as covered only when you log a published or verified post.",
            "steps": [
                ("checklist", "Pick a reminder", "Choose Assign beside a channel or participant. Open an existing assignment to see who is handling it.", reverse("checklist", args=[number])),
                ("plus", "Create a task", "Give other work a title, owner, due date and priority. Choose Organization-wide for shared work.", reverse("task-new", query={"ue": number})),
                ("lineup", "Find your tasks", "My tasks includes every edition. Filter by status or switch to Entire team to review assignments.", reverse("tasks", query={"ue": number})),
                ("activity", "Record the outcome", "Use Quick actions to log the actual post, visit or reply. Mark the task complete in My tasks.", reverse("quick", args=[number])),
            ],
        },
        "lineup": {
            "label": "Book the lineup",
            "icon": "lineup",
            "example": "A musician who confirms a set still needs a feature. Under More details, tick Artist spotlight and select them under Featured. Publishing that post closes their reminder.",
            "steps": [
                ("lineup", "Set role targets", "Use Edit target to set how many musicians, visual artists or crew members you need.",
                 reverse("roster", args=[number])),
                ("plus", "Add a participant", "Choose an existing person or add a new name, then assign a role.",
                 reverse("engagement-new", args=[number])),
                ("edit", "Record their reply", "Open the participant’s name. Mark Invited when you contact them and Confirmed when they accept.",
                 reverse("roster", args=[number])),
                ("checklist", "Find missing features", "Artist promotion shows the confirmed performers who still need an artist spotlight.",
                 reverse("checklist", args=[number])),
            ],
        },
        "posters": {
            "label": "Hang posters",
            "icon": "pin",
            "example": "A café may allow posters for every edition. Record that permission once as Across editions. When you return with a new poster, log a visit for the current edition.",
            "steps": [
                ("pin", "Find the venue", "Search by name or address and open the location from the map pin or list.",
                 reverse("posters", args=[number])),
                ("edit", "Check permission", "Read the venue history. Log permission for this edition or across editions as appropriate.",
                 reverse("posters", args=[number])),
                ("plus", "Log a visit", "Tap an outcome on the venue page to log a visit now. Choose Detailed visit for other dates or quantities.",
                 reverse("posters", args=[number])),
                ("activity", "Check the result", "Placed locations appear on the map. Activity shows who logged the change and when.",
                 reverse("edition-activity", args=[number])),
            ],
        },
        "recordings": {
            "label": "Release live sets",
            "icon": "recordings",
            "example": f"A set recorded at {previous} can promote UE {number}. If it’s live on SoundCloud and still a draft on YouTube, only SoundCloud counts as posted. Permission stays with the original set.",
            "steps": [
                ("lineup", "Find the performer", f"Check the confirmed artists in {previous}’s lineup. Each performer gets one row.",
                 reverse("roster", args=[source.number]) if source else reverse("edition-new")),
                ("recordings", "Ask about the set", "In Recordings, edit the artist’s permission. Mark Requested when you ask, then save their answer and any limits.",
                 reverse("recordings", args=[number])),
                ("publications", "Log each platform", "Use Log post under SoundCloud or YouTube. Both posts share the same set. Save each status and URL separately.",
                 reverse("recordings", args=[number])),
                ("checklist", "Review progress", "The optional checklist counts releases per platform. Check remaining permissions and missing posts in Recordings.",
                 reverse("checklist", args=[number]) + "?show=all"),
            ],
        },
    }
