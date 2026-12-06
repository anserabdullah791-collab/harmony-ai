# Voice commands

Every feature has a spoken command. This file is generated from the skill
registry, so it describes what the code actually dispatches rather than what
someone remembered when writing the document.

Regenerate with `python3 docs/build_voice_commands.py`.

## abilities

Teach her a new skill and she installs the code herself.

```
what abilities do you have
create an ability that tells me the time in Tokyo
install it
cancel that ability
delete word_count
show me the code of word_count
```

## apps

Connected services such as Gmail, Calendar and Slack.

```
what apps are connected
any new email
what is on my calendar
post to slack
```

## atlas

The live map: weather, news, aircraft, satellites and people.

```
where is the space station
what's the weather
when does the ISS pass over me
what's happening in the world
```

## automations

Alarms, reminders and routines that actually fire.

```
wake me at six
set an alarm for 6:30 am
remind me to call Ali at 5pm
every weekday at 7 in the morning
what alarms do I have
delete my wake up alarm
```

## camera

Her eyes, on your command only, with a hard off switch.

```
take a photo
look at this
what do you see
record a video for five seconds
show me the last photo
how many photos have you taken
```

## downloader

Download a file to ~/Downloads/Harmony.

```
download this file for me
grab that PDF
```

## files

List, read and search local files.

```
what's in my workspace
read notes.txt
```

## google_search

Search the web and return the top results.

```
search for the latest MacBook specs
```

## harmony

Her own state: integrity, security, voice and shutdown.

```
change your voice to Nova
which voices do you have
speak in Urdu
how do you feel
what do you regret
open Forge
```

## packs

Teacher, management, design and construction playbooks.

```
what packs do you have
plan a school A to Z
make me a construction plan for a house
design plan for a brand identity
management plan for my team
```

## phone

Running harmony on the phone itself, and the fingerprint gate.

```
can you run on my phone without the MacBook
phone mode
how do I install you on my phone
is my fingerprint enrolled
forget my fingerprint
```

## scholar

Checked reference knowledge across twenty fields.

```
what is entropy
who is Ibn Khaldun
what is the speed of light
formula for the ideal gas law
when was the Battle of Badr
```

## sentinel

Early warning: earthquakes, cyber, disasters and area watch.

```
is there an earthquake near me
any earthquake today
any cyber attack
check this link
what is flying near me
any missile threat
```

## system

Volume, mute, sleep, lock, screenshots and opening apps.

```
turn the volume up
take a screenshot
lock my mac
```

## terminal

Run a shell command, subject to the deny list.

```
run ls -la in my projects folder
check disk space
```

## vault

Encrypted secret projects, opened with your voice and passphrase.

```
is the vault unlocked
lock the vault
what is in the vault
open my project called Orion
create a project called Orion
```

## web_reader

Open a page and read its contents back.

```
read apple.com
open that link and tell me what it says
```

## Taught abilities

Abilities you installed yourself. Each fires on its own triggers.

```
word_count: \bcount\s+(the\s+)?words?\b
```

## Urdu and Hindi without switching first

She reads the writing system, so an Urdu or Hindi command works while she is
still set to English.

```
زلزلہ آیا ہے        -> earthquakes near you
میزائل کا خطرہ     -> missile reports
سائبر حملہ         -> cyber threats
انتباہ دکھاؤ       -> your warnings
भूकंप आया है       -> earthquakes near you
میرے آس پاس کیا ہے -> what is happening around you
```
