# Unknown Electronics Management

Organize Unknown Electronics events, assign work across editions and track the team’s progress on invitations, releases, online promotion and poster visits.

## Screenshots

Shown with demo data.

### Campaign overview

See published activity, open checklist items, artist coverage, and poster placements for an edition.

![Dark-mode edition dashboard showing publication counts, checklist gaps, artist coverage, and poster placements](docs/screenshots/overview.jpg)

### Quick actions

Choose what happened. Log a post or listing, update an invitation or recording permission, record a visit or close a task.

![Quick actions and artist contacts for a demo edition](docs/screenshots/quick.jpg)

### My tasks

See work assigned to you across editions or filter by team, edition, deadline and status.

![Personal task list with owners, due dates and priorities](docs/screenshots/tasks.jpg)

### Checklist

Check which channels and formats are covered, what’s due, and where a submission needs follow-up.

![Edition checklist with channel, format, target date, and coverage status](docs/screenshots/checklist.jpg)

### Publications

Track each channel’s status separately, from drafts and scheduled posts to published and verified entries.

![Publication records with filters for channel, format, status, and artist](docs/screenshots/publications.jpg)

### Lineup

Track who still needs an invitation, who’s confirmed, and which artists have been featured in a post.

![Lineup cards for musicians, laser and projection artists, a painter, and a workshop host](docs/screenshots/lineup.jpg)

### Poster map

Find locations by placement status and open a pin to review the venue’s visits and permission history.

![Interactive map of Amsterdam showing demo poster locations by placement status](docs/screenshots/poster-map.jpg)

### Recordings

Open the edition you’re promoting to see the previous lineup. Record each artist’s permission for their set, then track SoundCloud and YouTube separately.

![Recording permissions and release status for six demo artists from the previous edition](docs/screenshots/recordings.jpg)

### Visual guide

Choose a task and follow the links from each step to the relevant page. The guide covers promotion, assignments, lineup booking, poster visits and live sets.

![Four linked steps for promoting a new edition with recordings from the previous one](docs/screenshots/guide.jpg)

## Local development

Use Python 3.14. From this directory in PowerShell:

```powershell
python -m venv .venv
& .venv/Scripts/python -m pip install -r requirements.txt
$env:UE_DEBUG = '1'
& .venv/Scripts/python manage.py migrate
& .venv/Scripts/python manage.py seed_defaults
& .venv/Scripts/python manage.py createsuperuser
& .venv/Scripts/python manage.py runserver localhost:8137
```

Debug mode uses SQLite by default. To rehearse with PostgreSQL, supply `UE_DATABASE_URL` using an empty development database. The starter catalog provides channels, checklist rules, and roles. Create editions and add campaign records through the app.

Run `python tools/check_git_source.py` after staging changes to check the Git index for common credentials, private paths, database files, and image metadata.

## Working in the app

- **Tasks** can be shared across the organization or tied to an edition. Use Assign next to a checklist item or a lineup entry to link a task to it. All signed-in editors can update assignments. Completing a task leaves publication and invitation status unchanged.
- **Checklist** combines due dates relative to each edition with publication status, required invitations, and published artist spotlights. Shared channel defaults can be edited in Settings and skipped per edition with a reason.
- **Channels** is the shared directory, including listing contacts and submission guidance, social platforms, subreddit destinations, newsletter, Linktree, and posters. Use a publication’s status and verification date to record what actually happened.
- **Publications** lets one piece of content have channel-specific timing, evidence, and status. Reuse an existing piece for a cross-post. Check **Artist spotlight** for artist-focused material that should close a roster reminder.
- **Lineup** supports configurable role targets and participant invitations. A contributor can take different roles across editions. The archive leaves unverified support roles and invite dates blank.
- **Recordings** lists confirmed performers in roles marked for artist promotion. Permission belongs to the original set. Each platform’s publication counts toward the next edition. A live post without a recorded grant triggers a warning. Logging a post here never uploads audio.
- **Poster map** shares venue information across editions. Tap Poster hung, Refused or Come back later to record a visit now. Use Detailed visit for other dates or quantities. Placement and visit records belong to one edition. Permission observations can apply to one edition or to the venue across editions and can cover posters, flyers, or both.
- **Team** shows owners each member’s role, access and latest activity. Owners can deactivate and reactivate editors. Team invites let the owner issue private, expiring links with a limit on new editor accounts. The link is displayed once when created and can be revoked.
- **Activity** records the signed-in author and time of changes. Each poster location also shows its recent changes. Archived records from before activity tracking have no retroactive attribution.

## Alwaysdata deployment

Deploy the app out of the web document root. Create a PostgreSQL database for it in **Databases → PostgreSQL** and use an app-specific database user. The Free plan uses the hosting account's assigned `alwaysdata.net` address.

Generate a source-only release with `python -m tools.package_release ue-management.zip`. Upload and extract it under `~/ue-manager`. Keep local archives, database exports, production configuration, and passwords outside version control.

```sh
cd "$HOME/ue-manager"
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python tools/configure_alwaysdata.py YOUR_HOSTING_ACCOUNT
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py seed_defaults
.venv/bin/python manage.py collectstatic --noinput
.venv/bin/python manage.py createsuperuser
.venv/bin/python manage.py check --deploy
```

For an authorized initial migration of records to an empty app database, package privately with `--include-local-data` and load `campaign-data.json` in place of seeding the defaults. Subsequent releases apply migrations and preserve campaign records.

In **Web → Sites**, use the **Python WSGI** site type with the hosting account's assigned address and Python 3.14. The dashboard resolves all three paths from the account home directory. Set application path to `ue-manager/ue_manager/wsgi.py`, working directory to `ue-manager`, and virtualenv to `ue-manager/.venv`. Use the same Python version for the virtual environment and WSGI. Django and WhiteNoise serve the app and versioned static assets over HTTPS. Sign-in is required for edition data and editing.

The initial owner can also be enrolled at `/setup/` with a one-time setup code. Enable the page by setting `UE_SETUP_TOKEN_SHA256` to the SHA-256 hash of a randomly generated code in the server configuration. The page closes automatically when the first account is created.

The included Amsterdam basemap uses OpenStreetMap data. To regenerate it, provide a compatible GeoJSON snapshot at `../poster-locations/basemap.geojson` and run `python tools/make_basemap.py`.
