"""
What Harmony can actually do with each connected app.

Every function here calls a real API with the stored token. Nothing is simulated
and nothing returns a placeholder success: if a call fails, the error is returned
as an error with the provider's own words in it.

The action names match the `actions` list in `providers.py`. If an action is not
here, the provider is not marked wired, and the dashboard says so.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import httpx

from . import oauth
from . import providers as provider_catalog


class ActionError(Exception):
    """A sentence that can be shown to the boss without a stack trace."""


# ─────────────────────────────────────────────────────────────────────────────
# HTTP helpers
# ─────────────────────────────────────────────────────────────────────────────

def _token(provider_id: str) -> str:
    token = oauth.access_token(provider_id)
    if not token:
        raise ActionError(
            f"{provider_catalog.get(provider_id)['name']} is not connected, or the "
            f"connection has expired. Reconnect it in Apps."
        )
    return token


def _request(
    method: str,
    url: str,
    token: str,
    provider_id: str,
    params: Optional[Dict[str, Any]] = None,
    json_body: Optional[Dict[str, Any]] = None,
    data: Optional[Dict[str, Any]] = None,
    extra_headers: Optional[Dict[str, str]] = None,
) -> Any:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }

    provider = provider_catalog.get(provider_id) or {}
    if provider.get("notion_version"):
        headers["Notion-Version"] = provider["notion_version"]

    if extra_headers:
        headers.update(extra_headers)

    try:
        with httpx.Client(timeout=30, follow_redirects=True) as client:
            response = client.request(
                method, url, headers=headers,
                params=params, json=json_body, data=data,
            )
    except httpx.TimeoutException:
        raise ActionError("The request timed out.") from None
    except httpx.HTTPError as exc:
        raise ActionError(f"Could not reach the API: {type(exc).__name__}") from None

    if response.status_code == 401:
        raise ActionError("The connection was rejected. Reconnect the app.")
    if response.status_code >= 400:
        raise ActionError(f"The API answered {response.status_code}: {response.text[:180]}")

    if not response.content:
        return {}

    try:
        return response.json()
    except ValueError:
        return {"raw": response.text[:2000]}


# ─────────────────────────────────────────────────────────────────────────────
# Google
# ─────────────────────────────────────────────────────────────────────────────

def _gmail(action: str, params: Dict[str, Any]) -> Any:
    token = _token("gmail")
    base = "https://gmail.googleapis.com/gmail/v1/users/me"

    if action == "unread_count":
        data = _request("GET", f"{base}/messages", token, "gmail",
                        params={"q": "is:unread", "maxResults": 1})
        return {"unread": data.get("resultSizeEstimate", 0)}

    if action in ("list", "search"):
        query = params.get("query") or params.get("q") or ""
        if action == "list":
            query = query or "in:inbox"
        limit = int(params.get("limit", 10))

        listing = _request("GET", f"{base}/messages", token, "gmail",
                           params={"q": query, "maxResults": min(limit, 25)})

        messages: List[Dict[str, Any]] = []
        for stub in (listing.get("messages") or [])[:limit]:
            detail = _request("GET", f"{base}/messages/{stub['id']}", token, "gmail",
                              params={"format": "metadata",
                                      "metadataHeaders": ["Subject", "From", "Date"]})
            headers = {
                h["name"].lower(): h["value"]
                for h in (detail.get("payload", {}).get("headers") or [])
            }
            messages.append({
                "id": stub["id"],
                "subject": headers.get("subject", "(no subject)"),
                "from": headers.get("from", ""),
                "date": headers.get("date", ""),
                "snippet": detail.get("snippet", ""),
                "unread": "UNREAD" in (detail.get("labelIds") or []),
            })

        return {"query": query, "count": len(messages), "messages": messages}

    if action == "read":
        message_id = params.get("id")
        if not message_id:
            raise ActionError("Which message? Give an id from the list.")
        detail = _request("GET", f"{base}/messages/{message_id}", token, "gmail",
                          params={"format": "full"})
        return {"id": message_id, "snippet": detail.get("snippet", ""),
                "labels": detail.get("labelIds", [])}

    if action == "send":
        to = params.get("to")
        subject = params.get("subject") or ""
        body = params.get("body") or ""
        if not to:
            raise ActionError("Who should I send it to?")

        import base64
        from email.message import EmailMessage

        message = EmailMessage()
        message["To"] = to
        message["Subject"] = subject
        message.set_content(body)

        raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
        sent = _request("POST", f"{base}/messages/send", token, "gmail",
                        json_body={"raw": raw})
        return {"sent": True, "id": sent.get("id"), "to": to, "subject": subject}

    raise ActionError(f"Gmail does not have an action called {action}.")


def _gcal(action: str, params: Dict[str, Any]) -> Any:
    token = _token("gcal")
    base = "https://www.googleapis.com/calendar/v3"

    def _events(time_min: str, time_max: str, limit: int) -> Dict[str, Any]:
        return _request("GET", f"{base}/calendars/primary/events", token, "gcal",
                        params={"timeMin": time_min, "timeMax": time_max,
                                "singleEvents": "true", "orderBy": "startTime",
                                "maxResults": limit})

    def _simplify(item: Dict[str, Any]) -> Dict[str, Any]:
        start = item.get("start", {})
        return {
            "id": item.get("id"),
            "title": item.get("summary", "(no title)"),
            "start": start.get("dateTime") or start.get("date"),
            "end": (item.get("end", {}).get("dateTime") or item.get("end", {}).get("date")),
            "location": item.get("location"),
            "link": item.get("htmlLink"),
        }

    if action in ("today", "upcoming"):
        now = time.time()
        span = 86400 if action == "today" else 7 * 86400
        start = time.strftime("%Y-%m-%dT00:00:00Z", time.gmtime(now))
        end = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + span))

        data = _events(start, end, int(params.get("limit", 10)))
        events = [_simplify(item) for item in (data.get("items") or [])]
        return {"count": len(events), "events": events}

    if action == "create":
        title = params.get("title")
        start = params.get("start")
        end = params.get("end")
        if not title or not start:
            raise ActionError("I need at least a title and a start time.")

        body: Dict[str, Any] = {
            "summary": title,
            "start": {"dateTime": start},
            "end": {"dateTime": end or start},
        }
        if params.get("description"):
            body["description"] = params["description"]
        if params.get("location"):
            body["location"] = params["location"]

        created = _request("POST", f"{base}/calendars/primary/events", token, "gcal",
                           json_body=body)
        return {"created": True, "id": created.get("id"), "link": created.get("htmlLink")}

    if action == "delete":
        event_id = params.get("id")
        if not event_id:
            raise ActionError("Which event? Give an id.")
        _request("DELETE", f"{base}/calendars/primary/events/{event_id}", token, "gcal")
        return {"deleted": True, "id": event_id}

    if action == "freebusy":
        now = time.time()
        start = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))
        end = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + 86400))
        data = _request("POST", f"{base}/freeBusy", token, "gcal",
                        json_body={"timeMin": start, "timeMax": end,
                                   "items": [{"id": "primary"}]})
        busy = (((data.get("calendars") or {}).get("primary") or {}).get("busy") or [])
        return {"busy_blocks": busy}

    raise ActionError(f"Calendar does not have an action called {action}.")


def _gmeet(action: str, params: Dict[str, Any]) -> Any:
    if action != "create_link":
        raise ActionError(f"Meet does not have an action called {action}.")

    token = _token("gcal")
    title = params.get("title") or "Harmony meeting"
    start = params.get("start") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    body = {
        "summary": title,
        "start": {"dateTime": start},
        "end": {"dateTime": params.get("end") or start},
        "conferenceData": {
            "createRequest": {
                "requestId": f"harmony-{int(time.time())}",
                "conferenceSolutionKey": {"type": "hangoutsMeet"},
            }
        },
    }

    created = _request(
        "POST",
        "https://www.googleapis.com/calendar/v3/calendars/primary/events",
        token, "gcal",
        params={"conferenceDataVersion": 1},
        json_body=body,
    )

    link = created.get("hangoutLink")
    return {"created": True, "title": title, "link": link, "id": created.get("id")}


def _gdrive(action: str, params: Dict[str, Any]) -> Any:
    token = _token("gdrive")
    base = "https://www.googleapis.com/drive/v3/files"

    if action in ("list", "search"):
        query = params.get("query") or ""
        if action == "search" and query:
            query = f"name contains '{query}' and trashed = false"
        else:
            query = "trashed = false"

        data = _request("GET", base, token, "gdrive",
                        params={"q": query, "pageSize": int(params.get("limit", 15)),
                                "fields": "files(id,name,mimeType,modifiedTime,size)"})
        return {"count": len(data.get("files") or []), "files": data.get("files") or []}

    if action == "read":
        file_id = params.get("id")
        if not file_id:
            raise ActionError("Which file? Give an id from the list.")
        content = _request("GET", f"{base}/{file_id}/export", token, "gdrive",
                           params={"mimeType": "text/plain"})
        return {"id": file_id, "content": content if isinstance(content, str) else str(content)[:4000]}

    raise ActionError(f"Drive does not have an action called {action}.")


def _gtasks(action: str, params: Dict[str, Any]) -> Any:
    token = _token("gtasks")
    base = "https://tasks.googleapis.com/tasks/v1/lists/@default/tasks"

    if action == "list":
        data = _request("GET", base, token, "gtasks",
                        params={"maxResults": int(params.get("limit", 20))})
        return {"count": len(data.get("items") or []), "tasks": data.get("items") or []}

    if action == "add":
        title = params.get("title")
        if not title:
            raise ActionError("What should the task say?")
        created = _request("POST", base, token, "gtasks", json_body={"title": title})
        return {"added": True, "id": created.get("id"), "title": title}

    if action == "complete":
        task_id = params.get("id")
        if not task_id:
            raise ActionError("Which task? Give an id.")
        _request("PATCH", f"{base}/{task_id}", token, "gtasks",
                 json_body={"status": "completed"})
        return {"completed": True, "id": task_id}

    raise ActionError(f"Tasks does not have an action called {action}.")


def _youtube(action: str, params: Dict[str, Any]) -> Any:
    token = _token("youtube")

    if action == "channel":
        data = _request("GET", "https://www.googleapis.com/youtube/v3/channels", token, "youtube",
                        params={"part": "snippet,statistics", "mine": "true"})
        items = data.get("items") or []
        if not items:
            return {"found": False}
        channel = items[0]
        return {
            "title": channel["snippet"]["title"],
            "subscribers": channel["statistics"].get("subscriberCount"),
            "videos": channel["statistics"].get("videoCount"),
            "views": channel["statistics"].get("viewCount"),
        }

    if action == "videos":
        data = _request("GET", "https://www.googleapis.com/youtube/v3/search", token, "youtube",
                        params={"part": "snippet", "forMine": "true", "type": "video",
                                "maxResults": int(params.get("limit", 10))})
        return {"count": len(data.get("items") or []), "videos": data.get("items") or []}

    raise ActionError(f"YouTube does not have an action called {action}.")


# ─────────────────────────────────────────────────────────────────────────────
# Microsoft
# ─────────────────────────────────────────────────────────────────────────────

def _outlook(action: str, params: Dict[str, Any]) -> Any:
    token = _token("outlook")
    base = "https://graph.microsoft.com/v1.0/me"

    if action == "unread_count":
        data = _request("GET", f"{base}/mailFolders/inbox", token, "outlook")
        return {"unread": data.get("unreadItemCount", 0)}

    if action in ("list", "search"):
        if action == "search" and params.get("query"):
            url = f"{base}/messages"
            query_params = {"$search": f'"{params["query"]}"', "$top": int(params.get("limit", 10))}
        else:
            url = f"{base}/mailFolders/inbox/messages"
            query_params = {"$top": int(params.get("limit", 10)),
                            "$select": "id,subject,from,receivedDateTime,isRead,bodyPreview"}

        data = _request("GET", url, token, "outlook", params=query_params)
        messages = [
            {
                "id": item.get("id"),
                "subject": item.get("subject", "(no subject)"),
                "from": ((item.get("from") or {}).get("emailAddress") or {}).get("address", ""),
                "date": item.get("receivedDateTime"),
                "snippet": item.get("bodyPreview", ""),
                "unread": not item.get("isRead", True),
            }
            for item in (data.get("value") or [])
        ]
        return {"count": len(messages), "messages": messages}

    if action == "read":
        message_id = params.get("id")
        if not message_id:
            raise ActionError("Which message? Give an id.")
        data = _request("GET", f"{base}/messages/{message_id}", token, "outlook")
        return {"id": message_id, "subject": data.get("subject"),
                "body": ((data.get("body") or {}).get("content") or "")[:4000]}

    if action == "send":
        to = params.get("to")
        if not to:
            raise ActionError("Who should I send it to?")
        _request("POST", f"{base}/sendMail", token, "outlook", json_body={
            "message": {
                "subject": params.get("subject") or "",
                "body": {"contentType": "Text", "content": params.get("body") or ""},
                "toRecipients": [{"emailAddress": {"address": to}}],
            }
        })
        return {"sent": True, "to": to}

    raise ActionError(f"Outlook does not have an action called {action}.")


def _mscal(action: str, params: Dict[str, Any]) -> Any:
    token = _token("mscal")
    base = "https://graph.microsoft.com/v1.0/me"

    if action in ("today", "upcoming"):
        now = time.time()
        span = 86400 if action == "today" else 7 * 86400
        start = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))
        end = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + span))

        data = _request("GET", f"{base}/calendarView", token, "mscal",
                        params={"startDateTime": start, "endDateTime": end,
                                "$top": int(params.get("limit", 10)),
                                "$orderby": "start/dateTime"})
        events = [
            {
                "id": item.get("id"),
                "title": item.get("subject", "(no title)"),
                "start": (item.get("start") or {}).get("dateTime"),
                "end": (item.get("end") or {}).get("dateTime"),
                "link": item.get("webLink"),
            }
            for item in (data.get("value") or [])
        ]
        return {"count": len(events), "events": events}

    if action == "create":
        title = params.get("title")
        start = params.get("start")
        if not title or not start:
            raise ActionError("I need a title and a start time.")
        created = _request("POST", f"{base}/events", token, "mscal", json_body={
            "subject": title,
            "start": {"dateTime": start, "timeZone": params.get("timezone", "UTC")},
            "end": {"dateTime": params.get("end") or start,
                    "timeZone": params.get("timezone", "UTC")},
        })
        return {"created": True, "id": created.get("id"), "link": created.get("webLink")}

    raise ActionError(f"Calendar does not have an action called {action}.")


# ─────────────────────────────────────────────────────────────────────────────
# Chat
# ─────────────────────────────────────────────────────────────────────────────

def _slack(action: str, params: Dict[str, Any]) -> Any:
    token = _token("slack")

    if action == "channels":
        data = _request("GET", "https://slack.com/api/conversations.list", token, "slack",
                        params={"limit": 50, "exclude_archived": "true"})
        if not data.get("ok"):
            raise ActionError(f"Slack said: {data.get('error', 'unknown error')}")
        channels = [
            {"id": item["id"], "name": item["name"], "members": item.get("num_members")}
            for item in (data.get("channels") or [])
        ]
        return {"count": len(channels), "channels": channels}

    if action == "post":
        channel = params.get("channel")
        text = params.get("text")
        if not channel or not text:
            raise ActionError("I need a channel and a message.")
        data = _request("POST", "https://slack.com/api/chat.postMessage", token, "slack",
                        json_body={"channel": channel, "text": text})
        if not data.get("ok"):
            raise ActionError(f"Slack said: {data.get('error', 'unknown error')}")
        return {"posted": True, "channel": channel, "ts": data.get("ts")}

    if action == "history":
        channel = params.get("channel")
        if not channel:
            raise ActionError("Which channel?")
        data = _request("GET", "https://slack.com/api/conversations.history", token, "slack",
                        params={"channel": channel, "limit": int(params.get("limit", 20))})
        if not data.get("ok"):
            raise ActionError(f"Slack said: {data.get('error', 'unknown error')}")
        return {"count": len(data.get("messages") or []), "messages": data.get("messages") or []}

    raise ActionError(f"Slack does not have an action called {action}.")


def _discord(action: str, params: Dict[str, Any]) -> Any:
    token = _token("discord")

    if action == "me":
        data = _request("GET", "https://discord.com/api/users/@me", token, "discord")
        return {"username": data.get("username"), "id": data.get("id")}

    if action == "guilds":
        data = _request("GET", "https://discord.com/api/users/@me/guilds", token, "discord")
        return {"count": len(data or []), "guilds": data or []}

    raise ActionError(f"Discord does not have an action called {action}.")


def _telegram(action: str, params: Dict[str, Any]) -> Any:
    token = _token("telegram")
    base = f"https://api.telegram.org/bot{token}"

    if action == "me":
        data = _request("GET", f"{base}/getMe", "", "telegram",
                        extra_headers={"Authorization": ""})
        return data.get("result") or {}

    if action == "send":
        chat_id = params.get("chat_id")
        text = params.get("text")
        if not chat_id or not text:
            raise ActionError("I need a chat id and a message.")
        data = _request("POST", f"{base}/sendMessage", "", "telegram",
                        json_body={"chat_id": chat_id, "text": text},
                        extra_headers={"Authorization": ""})
        return {"sent": bool(data.get("ok")), "result": data.get("result")}

    raise ActionError(f"Telegram does not have an action called {action}.")


# ─────────────────────────────────────────────────────────────────────────────
# Social
# ─────────────────────────────────────────────────────────────────────────────

def _instagram(action: str, params: Dict[str, Any]) -> Any:
    token = _token("instagram")
    base = "https://graph.facebook.com/v19.0"

    if action == "profile":
        pages = _request("GET", f"{base}/me/accounts", token, "instagram")
        return {"pages": (pages.get("data") or [])}

    if action == "media":
        user_id = params.get("user_id")
        if not user_id:
            raise ActionError("Which Instagram account? Pass the id from the profile call.")
        data = _request("GET", f"{base}/{user_id}/media", token, "instagram",
                        params={"fields": "id,caption,media_type,like_count,comments_count,timestamp",
                                "limit": int(params.get("limit", 10))})
        return {"count": len(data.get("data") or []), "media": data.get("data") or []}

    if action == "publish":
        raise ActionError(
            "Publishing to Instagram needs Meta's app review, and a public image URL. "
            "Reading your own media works now; publishing has to be approved first."
        )

    raise ActionError(f"Instagram does not have an action called {action}.")


def _x(action: str, params: Dict[str, Any]) -> Any:
    token = _token("x")

    if action == "me":
        data = _request("GET", "https://api.twitter.com/2/users/me", token, "x")
        return data.get("data") or {}

    if action == "post":
        text = params.get("text")
        if not text:
            raise ActionError("What should the post say?")
        if len(text) > 280:
            raise ActionError("That is over 280 characters.")

        me = _request("GET", "https://api.twitter.com/2/users/me", token, "x")
        user_id = (me.get("data") or {}).get("id")
        if not user_id:
            raise ActionError("Could not read your X account id.")

        data = _request("POST", "https://api.twitter.com/2/tweets", token, "x",
                        json_body={"text": text})
        return {"posted": True, "id": (data.get("data") or {}).get("id")}

    raise ActionError(f"X does not have an action called {action}.")


def _linkedin(action: str, params: Dict[str, Any]) -> Any:
    token = _token("linkedin")

    if action == "me":
        data = _request("GET", "https://api.linkedin.com/v2/userinfo", token, "linkedin")
        return {"name": data.get("name"), "sub": data.get("sub"), "email": data.get("email")}

    if action == "post":
        text = params.get("text")
        if not text:
            raise ActionError("What should the post say?")

        me = _request("GET", "https://api.linkedin.com/v2/userinfo", token, "linkedin")
        author = f"urn:li:person:{me.get('sub')}"

        data = _request("POST", "https://api.linkedin.com/v2/ugcPosts", token, "linkedin",
                        json_body={
                            "author": author,
                            "lifecycleState": "PUBLISHED",
                            "specificContent": {
                                "com.linkedin.ugc.ShareContent": {
                                    "shareCommentary": {"text": text},
                                    "shareMediaCategory": "NONE",
                                }
                            },
                            "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
                        })
        return {"posted": True, "id": data.get("id")}

    raise ActionError(f"LinkedIn does not have an action called {action}.")


def _reddit(action: str, params: Dict[str, Any]) -> Any:
    token = _token("reddit")
    headers = {"User-Agent": "HarmonyAI/1.5 (personal assistant)"}

    if action == "me":
        data = _request("GET", "https://oauth.reddit.com/api/v1/me", token, "reddit",
                        extra_headers=headers)
        return {"name": data.get("name"), "karma": data.get("total_karma")}

    if action == "submit":
        subreddit = params.get("subreddit")
        title = params.get("title")
        if not subreddit or not title:
            raise ActionError("I need a subreddit and a title.")
        data = _request("POST", "https://oauth.reddit.com/api/submit", token, "reddit",
                        data={"sr": subreddit, "title": title,
                              "kind": "self", "text": params.get("text", "")},
                        extra_headers=headers)
        return {"submitted": True, "response": data}

    raise ActionError(f"Reddit does not have an action called {action}.")


# ─────────────────────────────────────────────────────────────────────────────
# Work
# ─────────────────────────────────────────────────────────────────────────────

def _github(action: str, params: Dict[str, Any]) -> Any:
    token = _token("github")
    headers = {"Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28"}

    if action == "me":
        data = _request("GET", "https://api.github.com/user", token, "github",
                        extra_headers=headers)
        return {"login": data.get("login"), "name": data.get("name"),
                "public_repos": data.get("public_repos")}

    if action == "repos":
        data = _request("GET", "https://api.github.com/user/repos", token, "github",
                        params={"sort": "updated", "per_page": int(params.get("limit", 15))},
                        extra_headers=headers)
        repos = [
            {"name": item["name"], "full_name": item["full_name"],
             "private": item["private"], "updated": item["updated_at"],
             "url": item["html_url"]}
            for item in (data or [])
        ]
        return {"count": len(repos), "repos": repos}

    if action == "issues":
        repo = params.get("repo")
        if not repo:
            raise ActionError("Which repository? Use owner/name.")
        data = _request("GET", f"https://api.github.com/repos/{repo}/issues", token, "github",
                        params={"state": params.get("state", "open"),
                                "per_page": int(params.get("limit", 15))},
                        extra_headers=headers)
        return {"count": len(data or []), "issues": data or []}

    if action == "notifications":
        data = _request("GET", "https://api.github.com/notifications", token, "github",
                        params={"per_page": int(params.get("limit", 15))},
                        extra_headers=headers)
        return {"count": len(data or []), "notifications": data or []}

    if action == "commits":
        repo = params.get("repo")
        if not repo:
            raise ActionError("Which repository? Use owner/name.")
        data = _request("GET", f"https://api.github.com/repos/{repo}/commits", token, "github",
                        params={"per_page": int(params.get("limit", 10))},
                        extra_headers=headers)
        return {"count": len(data or []), "commits": data or []}

    raise ActionError(f"GitHub does not have an action called {action}.")


def _notion(action: str, params: Dict[str, Any]) -> Any:
    token = _token("notion")

    if action == "search":
        data = _request("POST", "https://api.notion.com/v1/search", token, "notion",
                        json_body={"query": params.get("query", ""),
                                   "page_size": int(params.get("limit", 10))})
        results = [
            {
                "id": item.get("id"),
                "type": item.get("object"),
                "title": _notion_title(item),
            }
            for item in (data.get("results") or [])
        ]
        return {"count": len(results), "results": results}

    if action == "append":
        page_id = params.get("page_id")
        text = params.get("text")
        if not page_id or not text:
            raise ActionError("I need a page id and the text to append.")
        _request("PATCH", f"https://api.notion.com/v1/blocks/{page_id}/children",
                 token, "notion", json_body={
                     "children": [{
                         "object": "block", "type": "paragraph",
                         "paragraph": {"rich_text": [{"type": "text", "text": {"content": text}}]},
                     }]
                 })
        return {"appended": True, "page_id": page_id}

    raise ActionError(f"Notion does not have an action called {action}.")


def _notion_title(item: Dict[str, Any]) -> str:
    props = item.get("properties") or {}
    for value in props.values():
        if value.get("type") == "title":
            parts = value.get("title") or []
            return "".join(part.get("plain_text", "") for part in parts)
    if item.get("object") == "page":
        return "Untitled page"
    return item.get("object", "item")


def _linear(action: str, params: Dict[str, Any]) -> Any:
    token = _token("linear")

    if action == "me":
        data = _request("POST", "https://api.linear.app/graphql", token, "linear",
                        json_body={"query": "{ viewer { id name email } }"})
        return (data.get("data") or {}).get("viewer") or {}

    if action == "issues":
        data = _request("POST", "https://api.linear.app/graphql", token, "linear",
                        json_body={"query": "{ issues(first: 15) { nodes { id identifier title state { name } } } }"})
        nodes = (((data.get("data") or {}).get("issues") or {}).get("nodes")) or []
        return {"count": len(nodes), "issues": nodes}

    raise ActionError(f"Linear does not have an action called {action}.")


def _todoist(action: str, params: Dict[str, Any]) -> Any:
    token = _token("todoist")

    if action == "tasks":
        data = _request("GET", "https://api.todoist.com/rest/v2/tasks", token, "todoist")
        return {"count": len(data or []), "tasks": data or []}

    if action == "add":
        content = params.get("content") or params.get("title")
        if not content:
            raise ActionError("What should the task say?")
        created = _request("POST", "https://api.todoist.com/rest/v2/tasks", token, "todoist",
                           json_body={"content": content})
        return {"added": True, "id": created.get("id"), "content": content}

    raise ActionError(f"Todoist does not have an action called {action}.")


# ─────────────────────────────────────────────────────────────────────────────
# Media, files, meetings
# ─────────────────────────────────────────────────────────────────────────────

def _spotify(action: str, params: Dict[str, Any]) -> Any:
    token = _token("spotify")
    base = "https://api.spotify.com/v1/me/player"

    if action == "now_playing":
        data = _request("GET", f"{base}/currently-playing", token, "spotify")
        if not data or not data.get("item"):
            return {"playing": False}
        item = data["item"]
        return {
            "playing": data.get("is_playing", False),
            "track": item.get("name"),
            "artist": ", ".join(artist["name"] for artist in item.get("artists") or []),
            "album": (item.get("album") or {}).get("name"),
            "progress_ms": data.get("progress_ms"),
        }

    if action in ("play", "pause", "next"):
        method = "PUT" if action in ("play", "pause") else "POST"
        endpoint = {"play": "play", "pause": "pause", "next": "next"}[action]
        _request(method, f"{base}/{endpoint}", token, "spotify")
        return {action: True}

    raise ActionError(f"Spotify does not have an action called {action}.")


def _dropbox(action: str, params: Dict[str, Any]) -> Any:
    token = _token("dropbox")

    if action == "list":
        data = _request("POST", "https://api.dropboxapi.com/2/files/list_folder", token, "dropbox",
                        json_body={"path": params.get("path", ""), "limit": int(params.get("limit", 20))})
        entries = [
            {"name": item.get("name"), "path": item.get("path_display"),
             "type": (item.get(".tag") or "")}
            for item in (data.get("entries") or [])
        ]
        return {"count": len(entries), "entries": entries}

    if action == "search":
        query = params.get("query")
        if not query:
            raise ActionError("What should I search for?")
        data = _request("POST", "https://api.dropboxapi.com/2/files/search_v2", token, "dropbox",
                        json_body={"query": query, "max_results": int(params.get("limit", 15))})
        return {"count": len(data.get("matches") or []), "matches": data.get("matches") or []}

    raise ActionError(f"Dropbox does not have an action called {action}.")


def _zoom(action: str, params: Dict[str, Any]) -> Any:
    token = _token("zoom")

    if action == "me":
        data = _request("GET", "https://api.zoom.us/v2/users/me", token, "zoom")
        return {"email": data.get("email"), "name": data.get("display_name")}

    if action == "create_meeting":
        topic = params.get("topic") or "Harmony meeting"
        created = _request("POST", "https://api.zoom.us/v2/users/me/meetings", token, "zoom",
                           json_body={"topic": topic, "type": 1,
                                      "settings": {"join_before_host": True}})
        return {"created": True, "topic": topic, "join_url": created.get("join_url"),
                "id": created.get("id")}

    raise ActionError(f"Zoom does not have an action called {action}.")


# ─────────────────────────────────────────────────────────────────────────────
# Dispatch
# ─────────────────────────────────────────────────────────────────────────────

_HANDLERS = {
    "gmail": _gmail,
    "gcal": _gcal,
    "gmeet": _gmeet,
    "gdrive": _gdrive,
    "gtasks": _gtasks,
    "youtube": _youtube,
    "outlook": _outlook,
    "mscal": _mscal,
    "slack": _slack,
    "discord": _discord,
    "telegram": _telegram,
    "instagram": _instagram,
    "x": _x,
    "linkedin": _linkedin,
    "reddit": _reddit,
    "github": _github,
    "notion": _notion,
    "linear": _linear,
    "todoist": _todoist,
    "spotify": _spotify,
    "dropbox": _dropbox,
    "zoom": _zoom,
}


def supported(provider_id: str) -> bool:
    return provider_id in _HANDLERS


def call(provider_id: str, action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Run one action against a connected app."""
    provider = provider_catalog.get(provider_id)
    if not provider:
        raise ActionError("That app is not in the catalog.")

    handler = _HANDLERS.get(provider_id)
    if not handler:
        raise ActionError(
            f"{provider['name']} is catalogued but not wired yet. "
            f"Its endpoints are saved; the actions are not written."
        )

    allowed = provider.get("actions") or []
    if action not in allowed:
        raise ActionError(
            f"{provider['name']} does not have an action called {action}. "
            f"Available: {', '.join(allowed)}."
        )

    result = handler(action, params or {})
    return {"ok": True, "provider": provider_id, "action": action, "result": result}
