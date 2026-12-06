"""
Every app Harmony can connect to, with the real endpoints.

Two honest facts shape this file.

**First, Harmony is local.** She runs on the boss's MacBook, not on a server we
control. That is the whole point of her, and it has a consequence for OAuth:
there is no shared client secret to ship. Each provider requires an app
registration that the boss owns, and its secret is stored on his machine. The
catalog says exactly which providers need that and links the console where it is
created. Pretending otherwise would mean either faking connections or shipping a
secret that anyone could extract.

**Second, "connected" is not a decoration.** A provider is marked `wired: True`
only when `actions.py` can actually call its API. The rest are catalogued with
their endpoints ready, and the dashboard says "not wired yet" rather than showing
a green tick that does nothing.

Auth kinds:
  oauth2   — authorisation code flow with PKCE, refresh tokens
  token    — a long-lived token the boss pastes in (bots, API keys)
  none     — no credentials needed
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

# Common Google endpoints, reused by Gmail, Calendar, Meet, Drive and YouTube.
_GOOGLE = {
    "authorize_url": "https://accounts.google.com/o/oauth2/v2/auth",
    "token_url": "https://oauth2.googleapis.com/token",
    "extra_authorize": {"access_type": "offline", "prompt": "consent", "include_granted_scopes": "true"},
}

PROVIDERS: List[Dict[str, Any]] = [
    # ── Google ──────────────────────────────────────────────────────────
    {
        "id": "gmail",
        "name": "Gmail",
        "category": "Mail",
        "auth": "oauth2",
        "group": "google",
        "wired": True,
        "blurb": "Read the inbox, search mail, send and reply.",
        "scopes": [
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/gmail.send",
            "https://www.googleapis.com/auth/gmail.modify",
            "https://www.googleapis.com/auth/userinfo.email",
        ],
        "actions": ["list", "search", "read", "send", "unread_count"],
        "setup": "Create an OAuth client in Google Cloud Console, type Web application, and add the redirect URI shown below.",
        "console": "https://console.cloud.google.com/apis/credentials",
        **_GOOGLE,
    },
    {
        "id": "gcal",
        "name": "Google Calendar",
        "category": "Calendar",
        "auth": "oauth2",
        "group": "google",
        "wired": True,
        "blurb": "See today's schedule, create events, find free time.",
        "scopes": [
            "https://www.googleapis.com/auth/calendar",
            "https://www.googleapis.com/auth/calendar.events",
        ],
        "actions": ["today", "upcoming", "create", "delete", "freebusy"],
        "setup": "Same Google Cloud project as Gmail. Enable the Calendar API.",
        "console": "https://console.cloud.google.com/apis/library/calendar-json.googleapis.com",
        **_GOOGLE,
    },
    {
        "id": "gmeet",
        "name": "Google Meet",
        "category": "Meetings",
        "auth": "oauth2",
        "group": "google",
        "wired": True,
        "blurb": "Create a meeting link and put it on the calendar.",
        "scopes": [
            "https://www.googleapis.com/auth/calendar.events",
            "https://www.googleapis.com/auth/meetings.space.created",
        ],
        "actions": ["create_link"],
        "setup": "Enable the Calendar API and the Meet REST API in the same project.",
        "console": "https://console.cloud.google.com/apis/library/meet.googleapis.com",
        **_GOOGLE,
    },
    {
        "id": "gdrive",
        "name": "Google Drive",
        "category": "Files",
        "auth": "oauth2",
        "group": "google",
        "wired": True,
        "blurb": "List files, search documents, read contents.",
        "scopes": ["https://www.googleapis.com/auth/drive.readonly"],
        "actions": ["list", "search", "read"],
        "setup": "Enable the Drive API in the same Google Cloud project.",
        "console": "https://console.cloud.google.com/apis/library/drive.googleapis.com",
        **_GOOGLE,
    },
    {
        "id": "gtasks",
        "name": "Google Tasks",
        "category": "Tasks",
        "auth": "oauth2",
        "group": "google",
        "wired": True,
        "blurb": "Add and tick off tasks in your default list.",
        "scopes": ["https://www.googleapis.com/auth/tasks"],
        "actions": ["list", "add", "complete"],
        "setup": "Enable the Tasks API in the same Google Cloud project.",
        "console": "https://console.cloud.google.com/apis/library/tasks.googleapis.com",
        **_GOOGLE,
    },
    {
        "id": "youtube",
        "name": "YouTube",
        "category": "Media",
        "auth": "oauth2",
        "group": "google",
        "wired": True,
        "blurb": "Your channel stats and recent uploads.",
        "scopes": ["https://www.googleapis.com/auth/youtube.readonly"],
        "actions": ["channel", "videos"],
        "setup": "Enable the YouTube Data API v3 in the same Google Cloud project.",
        "console": "https://console.cloud.google.com/apis/library/youtube.googleapis.com",
        **_GOOGLE,
    },

    # ── Microsoft ───────────────────────────────────────────────────────
    {
        "id": "outlook",
        "name": "Outlook",
        "category": "Mail",
        "auth": "oauth2",
        "group": "microsoft",
        "wired": True,
        "blurb": "Read and send mail from an Outlook or Hotmail account.",
        "scopes": ["offline_access", "User.Read", "Mail.Read", "Mail.Send"],
        "actions": ["list", "read", "send", "unread_count"],
        "setup": "Register an app in Entra ID, add a Web redirect URI, and grant delegated Mail permissions.",
        "console": "https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade",
        "authorize_url": "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        "token_url": "https://login.microsoftonline.com/common/oauth2/v2.0/token",
    },
    {
        "id": "mscal",
        "name": "Microsoft Calendar",
        "category": "Calendar",
        "auth": "oauth2",
        "group": "microsoft",
        "wired": True,
        "blurb": "Today's meetings and new events.",
        "scopes": ["offline_access", "User.Read", "Calendars.ReadWrite"],
        "actions": ["today", "upcoming", "create"],
        "setup": "Same Entra app. Add delegated Calendars permissions.",
        "console": "https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade",
        "authorize_url": "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        "token_url": "https://login.microsoftonline.com/common/oauth2/v2.0/token",
    },
    {
        "id": "teams",
        "name": "Microsoft Teams",
        "category": "Meetings",
        "auth": "oauth2",
        "group": "microsoft",
        "wired": False,
        "blurb": "Create a Teams meeting link and post to a channel.",
        "scopes": ["offline_access", "User.Read", "OnlineMeetings.ReadWrite", "Chat.ReadWrite"],
        "actions": [],
        "setup": "Same Entra app. OnlineMeetings requires a Teams licence on the account.",
        "console": "https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade",
        "authorize_url": "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        "token_url": "https://login.microsoftonline.com/common/oauth2/v2.0/token",
    },

    # ── Chat ────────────────────────────────────────────────────────────
    {
        "id": "slack",
        "name": "Slack",
        "category": "Chat",
        "auth": "oauth2",
        "wired": True,
        "blurb": "Post messages and read channels.",
        "scopes": ["chat:write", "channels:read", "channels:history", "users:read", "files:write"],
        "actions": ["channels", "post", "history"],
        "setup": "Create a Slack app, add the bot scopes above, and install it to your workspace.",
        "console": "https://api.slack.com/apps",
        "authorize_url": "https://slack.com/oauth/v2/authorize",
        "token_url": "https://slack.com/api/oauth.v2.access",
    },
    {
        "id": "discord",
        "name": "Discord",
        "category": "Chat",
        "auth": "oauth2",
        "wired": True,
        "blurb": "Identify your account and list your servers.",
        "scopes": ["identify", "guilds"],
        "actions": ["me", "guilds"],
        "setup": "Create an application in the Discord Developer Portal and add a redirect URI.",
        "console": "https://discord.com/developers/applications",
        "authorize_url": "https://discord.com/api/oauth2/authorize",
        "token_url": "https://discord.com/api/oauth2/token",
    },
    {
        "id": "telegram",
        "name": "Telegram",
        "category": "Chat",
        "auth": "token",
        "wired": True,
        "blurb": "Send messages through your own bot.",
        "scopes": [],
        "actions": ["me", "send"],
        "setup": "Message @BotFather, create a bot, and paste the token it gives you.",
        "console": "https://t.me/BotFather",
        "token_field": "Bot token",
        "verify_url": "https://api.telegram.org/bot{token}/getMe",
    },
    {
        "id": "whatsapp",
        "name": "WhatsApp",
        "category": "Chat",
        "auth": "token",
        "wired": False,
        "blurb": "Send WhatsApp messages through the Cloud API.",
        "scopes": [],
        "actions": [],
        "setup": "Create a Meta app with the WhatsApp product and use its permanent token.",
        "console": "https://developers.facebook.com/apps",
        "token_field": "Permanent access token",
        "note": "Harmony already has a WhatsApp channel of her own. This entry is for sending from your own business number.",
    },

    # ── Social ──────────────────────────────────────────────────────────
    {
        "id": "instagram",
        "name": "Instagram",
        "category": "Social",
        "auth": "oauth2",
        "wired": True,
        "blurb": "Your profile, recent media and their engagement.",
        "scopes": ["instagram_basic", "instagram_content_publish", "pages_show_list", "pages_read_engagement"],
        "actions": ["profile", "media", "publish"],
        "setup": "Create a Meta app with the Instagram Graph API. A Business or Creator account linked to a Facebook Page is required, and publishing needs App Review.",
        "console": "https://developers.facebook.com/apps",
        "authorize_url": "https://www.facebook.com/v19.0/dialog/oauth",
        "token_url": "https://graph.facebook.com/v19.0/oauth/access_token",
        "note": "Publishing to Instagram requires Meta's app review. Reading your own media works without it.",
    },
    {
        "id": "x",
        "name": "X",
        "category": "Social",
        "auth": "oauth2",
        "wired": True,
        "blurb": "Post a tweet and read your timeline.",
        "scopes": ["tweet.read", "tweet.write", "users.read", "offline.access"],
        "actions": ["me", "post"],
        "setup": "Create a project and app in the X developer portal, enable OAuth 2.0, and set it to a confidential or public client with PKCE.",
        "console": "https://developer.twitter.com/en/portal/dashboard",
        "authorize_url": "https://twitter.com/i/oauth2/authorize",
        "token_url": "https://api.twitter.com/2/oauth2/token",
    },
    {
        "id": "linkedin",
        "name": "LinkedIn",
        "category": "Social",
        "auth": "oauth2",
        "wired": True,
        "blurb": "Read your profile and post an update.",
        "scopes": ["openid", "profile", "w_member_social"],
        "actions": ["me", "post"],
        "setup": "Create an app on the LinkedIn developer portal and request the Share on LinkedIn product.",
        "console": "https://www.linkedin.com/developers/apps",
        "authorize_url": "https://www.linkedin.com/oauth/v2/authorization",
        "token_url": "https://www.linkedin.com/oauth/v2/accessToken",
    },
    {
        "id": "reddit",
        "name": "Reddit",
        "category": "Social",
        "auth": "oauth2",
        "wired": True,
        "blurb": "Read your account and submit a post.",
        "scopes": ["identity", "read", "submit"],
        "actions": ["me", "submit"],
        "setup": "Create an app at reddit.com/prefs/apps and choose the script or web type.",
        "console": "https://www.reddit.com/prefs/apps",
        "authorize_url": "https://www.reddit.com/api/v1/authorize",
        "token_url": "https://www.reddit.com/api/v1/access_token",
        "basic_auth_token": True,
    },
    {
        "id": "facebook",
        "name": "Facebook Pages",
        "category": "Social",
        "auth": "oauth2",
        "wired": False,
        "blurb": "Page posts and insights.",
        "scopes": ["pages_show_list", "pages_read_engagement", "pages_manage_posts"],
        "actions": [],
        "setup": "Same Meta app as Instagram. Page posting needs App Review.",
        "console": "https://developers.facebook.com/apps",
        "authorize_url": "https://www.facebook.com/v19.0/dialog/oauth",
        "token_url": "https://graph.facebook.com/v19.0/oauth/access_token",
    },
    {
        "id": "tiktok",
        "name": "TikTok",
        "category": "Social",
        "auth": "oauth2",
        "wired": False,
        "blurb": "Profile and video upload.",
        "scopes": ["user.info.basic", "video.upload"],
        "actions": [],
        "setup": "Create an app in the TikTok developer portal and request the Content Posting API.",
        "console": "https://developers.tiktok.com/apps",
        "authorize_url": "https://www.tiktok.com/v2/auth/authorize/",
        "token_url": "https://open.tiktokapis.com/v2/oauth/token/",
    },

    # ── Work ────────────────────────────────────────────────────────────
    {
        "id": "github",
        "name": "GitHub",
        "category": "Work",
        "auth": "oauth2",
        "wired": True,
        "blurb": "Repositories, issues, notifications and commits.",
        "scopes": ["repo", "read:user", "notifications"],
        "actions": ["me", "repos", "issues", "notifications", "commits"],
        "setup": "Create an OAuth app in GitHub settings and set the callback URL.",
        "console": "https://github.com/settings/developers",
        "authorize_url": "https://github.com/login/oauth/authorize",
        "token_url": "https://github.com/login/oauth/access_token",
    },
    {
        "id": "notion",
        "name": "Notion",
        "category": "Work",
        "auth": "oauth2",
        "wired": True,
        "blurb": "Search pages and databases, append notes.",
        "scopes": [],
        "actions": ["search", "append"],
        "setup": "Create a public integration in Notion, then authorise it for your workspace.",
        "console": "https://www.notion.so/my-integrations",
        "authorize_url": "https://api.notion.com/v1/oauth/authorize",
        "token_url": "https://api.notion.com/v1/oauth/token",
        "basic_auth_token": True,
        "notion_version": "2022-06-28",
    },
    {
        "id": "linear",
        "name": "Linear",
        "category": "Work",
        "auth": "oauth2",
        "wired": True,
        "blurb": "Issues and projects.",
        "scopes": ["read", "write"],
        "actions": ["me", "issues"],
        "setup": "Create an OAuth application in Linear settings.",
        "console": "https://linear.app/settings/api/applications",
        "authorize_url": "https://linear.app/oauth/authorize",
        "token_url": "https://api.linear.app/oauth/token",
    },
    {
        "id": "todoist",
        "name": "Todoist",
        "category": "Tasks",
        "auth": "oauth2",
        "wired": True,
        "blurb": "Your task list and adding new tasks.",
        "scopes": ["data:read_write"],
        "actions": ["tasks", "add"],
        "setup": "Create an app in the Todoist developer console.",
        "console": "https://developer.todoist.com/appconsole.html",
        "authorize_url": "https://todoist.com/oauth/authorize",
        "token_url": "https://todoist.com/oauth/access_token",
    },
    {
        "id": "trello",
        "name": "Trello",
        "category": "Work",
        "auth": "oauth2",
        "wired": False,
        "blurb": "Boards, lists and cards.",
        "scopes": ["read", "write"],
        "actions": [],
        "setup": "Get an API key from trello.com/app-key. Trello uses a token flow rather than standard OAuth 2.",
        "console": "https://trello.com/app-key",
        "authorize_url": "https://trello.com/1/authorize",
        "token_url": "",
    },

    # ── Media and files ─────────────────────────────────────────────────
    {
        "id": "spotify",
        "name": "Spotify",
        "category": "Media",
        "auth": "oauth2",
        "wired": True,
        "blurb": "Now playing, play, pause, skip.",
        "scopes": ["user-read-playback-state", "user-modify-playback-state", "user-read-currently-playing", "playlist-read-private"],
        "actions": ["now_playing", "play", "pause", "next"],
        "setup": "Create an app in the Spotify developer dashboard and add the redirect URI.",
        "console": "https://developer.spotify.com/dashboard",
        "authorize_url": "https://accounts.spotify.com/authorize",
        "token_url": "https://accounts.spotify.com/api/token",
    },
    {
        "id": "dropbox",
        "name": "Dropbox",
        "category": "Files",
        "auth": "oauth2",
        "wired": True,
        "blurb": "List and search your files.",
        "scopes": ["files.metadata.read", "files.content.read"],
        "actions": ["list", "search"],
        "setup": "Create an app in the Dropbox App Console with scoped access.",
        "console": "https://www.dropbox.com/developers/apps",
        "authorize_url": "https://www.dropbox.com/oauth2/authorize",
        "token_url": "https://api.dropboxapi.com/oauth2/token",
        "extra_authorize": {"token_access_type": "offline"},
    },
    {
        "id": "zoom",
        "name": "Zoom",
        "category": "Meetings",
        "auth": "oauth2",
        "wired": True,
        "blurb": "Create a meeting and get its join link.",
        "scopes": ["meeting:write", "user:read"],
        "actions": ["create_meeting", "me"],
        "setup": "Create an OAuth app in the Zoom App Marketplace.",
        "console": "https://marketplace.zoom.us/develop/create",
        "authorize_url": "https://zoom.us/oauth/authorize",
        "token_url": "https://zoom.us/oauth/token",
    },
    {
        "id": "maps",
        "name": "Google Maps",
        "category": "Maps",
        "auth": "token",
        "wired": False,
        "blurb": "Places, directions and geocoding.",
        "scopes": [],
        "actions": [],
        "setup": "Create an API key in Google Cloud Console and restrict it to your machine.",
        "console": "https://console.cloud.google.com/apis/credentials",
        "token_field": "API key",
        "note": "Atlas already does maps without a key. This is only for Places and premium geocoding.",
    },
    {
        "id": "stripe",
        "name": "Stripe",
        "category": "Payments",
        "auth": "token",
        "wired": False,
        "blurb": "Balance, recent charges, payment links.",
        "scopes": [],
        "actions": [],
        "setup": "Create a restricted API key with read access to charges and balance.",
        "console": "https://dashboard.stripe.com/apikeys",
        "token_field": "Restricted key",
        "note": "Halal income principles apply: Harmony will not create charges or subscriptions without an explicit command.",
    },
]

_BY_ID = {provider["id"]: provider for provider in PROVIDERS}

CATEGORIES = [
    "Mail", "Calendar", "Meetings", "Chat", "Social", "Work",
    "Tasks", "Files", "Media", "Maps", "Payments",
]


def all_providers() -> List[Dict[str, Any]]:
    return [dict(provider) for provider in PROVIDERS]


def get(provider_id: Optional[str]) -> Optional[Dict[str, Any]]:
    return dict(_BY_ID[provider_id]) if provider_id in _BY_ID else None


def exists(provider_id: str) -> bool:
    return (provider_id or "").strip().lower() in _BY_ID


def by_category() -> Dict[str, List[Dict[str, Any]]]:
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for provider in PROVIDERS:
        grouped.setdefault(provider["category"], []).append(dict(provider))
    return grouped


def count() -> int:
    return len(PROVIDERS)


def wired_count() -> int:
    return sum(1 for provider in PROVIDERS if provider.get("wired"))


def summary() -> Dict[str, Any]:
    return {
        "total": count(),
        "wired": wired_count(),
        "catalogued": count() - wired_count(),
        "categories": len(by_category()),
    }
