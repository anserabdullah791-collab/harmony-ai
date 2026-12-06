"""
Sentinel skill — the voice side of early warning.

Every action here is something he can say out loud. The wording of the replies
is the whole design: each one states what she actually knows and what she is
merely reporting, because the difference between "a quake happened" and "a quake
is coming" is the difference between a useful assistant and a dangerous one.
"""

from __future__ import annotations

from typing import Any, Dict

from ..sentinel import alerts as alert_store
from ..sentinel import cyber, pulse, quake, watch
from .base import Risk, Skill, SkillResult, SkillSpec


class SentinelSkill(Skill):
    spec = SkillSpec(
        name="sentinel",
        description="Early warning: earthquakes, cyber threats, disasters and events near you",
        risk=Risk.LOW,
        examples=[
            "is there an earthquake near me",
            "any earthquake today",
            "any cyber attack",
            "check this link",
            "what is flying near me",
            "any missile threat",
            "what is happening around me",
            "what are my warnings",
            "stop watching",
        ],
    )

    def run(self, action: str = "status", **kwargs: Any) -> SkillResult:
        action = (action or "status").strip().lower()

        handlers = {
            "status": self._status,
            "quake": self._quake,
            "earthquake": self._quake,
            "cyber": self._cyber,
            "link": self._link,
            "area": self._area,
            "aircraft": self._aircraft,
            "ships": self._ships,
            "missile": self._missile,
            "events": self._events,
            "warnings": self._warnings,
            "check": self._check,
            "start": self._start,
            "stop": self._stop,
            "capability": self._capability,
        }

        handler = handlers.get(action)
        if not handler:
            return SkillResult(False, f"I don't have a '{action}' watch.",
                               spoken="I don't have that watch.")
        return handler(**kwargs)

    # -- the honest overview ----------------------------------------------

    def _capability(self, **kwargs: Any) -> SkillResult:
        spoken = (
            "What I can do: tell you within seconds to minutes that an earthquake "
            "has happened, how far, which direction, and whether the shaking has "
            "passed you. Tell you when software you run is being exploited in the "
            "wild. Check whether a link is safe. Show you aircraft and disasters "
            "near you. What I can't do: predict an earthquake, or see a missile "
            "coming. Nobody can, publicly."
        )
        return SkillResult(True, spoken, data={
            "quake": quake.CAPABILITY,
            "cyber": cyber.CAPABILITY,
            "missile": watch.missile_stance(),
        }, spoken=spoken)

    def _status(self, **kwargs: Any) -> SkillResult:
        state = pulse.status()
        if state.get("running"):
            spoken = (f"Watching. Last check {state.get('last_check') or 'just now'}, "
                      f"{state.get('checks', 0)} checks so far, "
                      f"{state.get('raised', 0)} warnings raised.")
        else:
            spoken = "I'm not watching right now. Say 'start watching' and I will."

        return SkillResult(True, spoken, data={
            "pulse": state,
            "quake": quake.CAPABILITY,
            "cyber": cyber.CAPABILITY,
            "missile": watch.missile_stance(),
        }, spoken=spoken)

    # -- earthquakes -------------------------------------------------------

    def _quake(self, **kwargs: Any) -> SkillResult:
        rows = quake.recent()

        if not rows:
            spoken = ("Nothing above magnitude four within eight hundred kilometres "
                      "in the last day.")
            return SkillResult(True, spoken, data={"quakes": []}, spoken=spoken)

        nearest = rows[0]
        felt = [q for q in rows if q.felt]

        if felt:
            spoken = (
                f"{len(felt)} within range that you may have felt. The nearest: "
                + nearest.sentence()
            )
        else:
            spoken = (
                f"{len(rows)} in range, none likely felt where you are. The nearest: "
                + nearest.sentence()
            )

        return SkillResult(True, spoken,
                           data={"quakes": [q.as_dict() for q in rows[:20]]},
                           spoken=spoken)

    # -- cyber -------------------------------------------------------------

    def _cyber(self, **kwargs: Any) -> SkillResult:
        stack_hits = cyber.matches_his_stack()
        local = cyber.local_summary()

        if stack_hits:
            worst = stack_hits[0]
            spoken = (
                f"{len(stack_hits)} vulnerabilities being exploited right now in "
                f"software you run. The newest is {worst['cve']} in "
                f"{worst['product']}."
            )
        else:
            spoken = ("Nothing in CISA's exploited-in-the-wild list matches the "
                      "software in your settings.")

        if local["blocked"]:
            spoken += f" {local['blocked']} attempts blocked on this Mac."

        return SkillResult(True, spoken, data={
            "stack_matches": stack_hits[:10],
            "local": local,
            "note": cyber.capability_note(),
        }, spoken=spoken)

    def _link(self, url: str = "", **kwargs: Any) -> SkillResult:
        if not url:
            return SkillResult(False, "Which link?", spoken="Which link should I check?")

        result = cyber.inspect_link(url)
        spoken = f"{result['verdict']} "
        if result["flags"]:
            spoken += result["flags"][0] + "."

        return SkillResult(True, spoken, data=result, spoken=spoken)

    # -- the area ----------------------------------------------------------

    def _area(self, **kwargs: Any) -> SkillResult:
        disasters = watch.disasters()
        aircraft = watch.aircraft()
        events = watch.reported_events()

        parts = []
        if disasters["count"]:
            first = disasters["alerts"][0]
            parts.append(
                f"{disasters['count']} disaster alerts in range, nearest "
                f"{first['distance_km']:.0f} kilometres {first['direction']}"
            )
        else:
            parts.append("no disaster alerts in range")

        parts.append(f"{aircraft['count']} aircraft on transponder near you")

        reported = len(events["missile_reported"]) + len(events["conflict_reported"])
        if reported:
            parts.append(f"{reported} security reports in the news")

        spoken = "Around you: " + ", ".join(parts) + "."

        return SkillResult(True, spoken, data={
            "disasters": disasters,
            "aircraft": {"count": aircraft["count"], "radius_km": aircraft["radius_km"]},
            "reported": events,
        }, spoken=spoken)

    def _aircraft(self, **kwargs: Any) -> SkillResult:
        result = watch.aircraft()
        if not result["count"]:
            spoken = f"Nothing on transponder within {result['radius_km']:.0f} kilometres."
            return SkillResult(True, spoken, data=result, spoken=spoken)

        nearest = result["aircraft"][0]
        callsign = nearest.get("callsign") or nearest.get("hex") or "an aircraft"
        spoken = (
            f"{result['count']} aircraft within {result['radius_km']:.0f} kilometres. "
            f"Nearest is {callsign} at {nearest['distance_km']:.0f} kilometres "
            f"{nearest['direction']}."
        )
        return SkillResult(True, spoken, data=result, spoken=spoken)

    def _ships(self, **kwargs: Any) -> SkillResult:
        result = watch.ships()
        spoken = result.get("reason") or "No vessels found."
        return SkillResult(True, spoken, data=result, spoken=spoken)

    def _missile(self, **kwargs: Any) -> SkillResult:
        stance = watch.missile_stance()
        events = watch.reported_events()

        spoken = (
            "I can't see a missile coming. That's military radar, and no public "
            "system has it, so I won't pretend. What I can tell you is what is "
            "being reported."
        )

        reported = events["missile_reported"]
        if reported:
            spoken += (f" Right now, {len(reported)} reports mention missiles or "
                       f"strikes near you. The newest: {reported[0]['title'][:120]}.")
        else:
            spoken += " Nothing in the last day's reporting mentions a missile near you."

        spoken += (" For where to go if something does happen, NDMA and your "
                   "provincial PDMA publish the real guidance, and I'll point you there.")

        return SkillResult(True, spoken, data={
            "stance": stance,
            "reported": reported[:10],
        }, spoken=spoken)

    def _events(self, **kwargs: Any) -> SkillResult:
        result = watch.reported_events()
        total = len(result["missile_reported"]) + len(result["conflict_reported"])

        if not total:
            spoken = "Nothing security related in the news near you in the last day."
            return SkillResult(True, spoken, data=result, spoken=spoken)

        newest = (result["missile_reported"] or result["conflict_reported"])[0]
        spoken = (f"{total} reports near you in the last day. Newest: "
                  f"{newest['title'][:140]}, from {newest.get('source') or 'a feed'}.")
        return SkillResult(True, spoken, data=result, spoken=spoken)

    # -- the alert log -----------------------------------------------------

    def _warnings(self, **kwargs: Any) -> SkillResult:
        rows = alert_store.history(20)
        if not rows:
            return SkillResult(True, "No warnings raised yet.",
                               spoken="Nothing has been worth warning you about yet.")

        top = rows[0]
        spoken = f"{len(rows)} warnings on record. The latest: {top.get('spoken', top.get('title', ''))}"
        return SkillResult(True, spoken, data={"alerts": rows}, spoken=spoken)

    # -- control -----------------------------------------------------------

    def _check(self, **kwargs: Any) -> SkillResult:
        result = pulse.check(deliver=True)
        if result["raised"]:
            spoken = result["raised"][0]["spoken"]
        else:
            spoken = "Nothing new. I checked and everything is quiet."
        return SkillResult(True, spoken, data=result, spoken=spoken)

    def _start(self, **kwargs: Any) -> SkillResult:
        pulse.start()
        spoken = "Watching. I'll tell you when something actually matters."
        return SkillResult(True, spoken, data=pulse.status(), spoken=spoken)

    def _stop(self, **kwargs: Any) -> SkillResult:
        pulse.stop()
        spoken = "I've stopped watching. Say 'start watching' when you want me back."
        return SkillResult(True, spoken, data=pulse.status(), spoken=spoken)
