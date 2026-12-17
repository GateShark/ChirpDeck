"""Plain-English radio settings grouped the way a new owner looks for them.

These cards describe the common Baofeng-style menu. A live CHIRP download
keeps the radio's real settings image and can also surface driver fields.
"""

from __future__ import annotations

from chirpdeck.models import SettingField, SettingGroup

_GROUPS = [
    {
        "id": "audio",
        "title": "Audio / Squelch",
        "description": "How the speaker opens, whether the radio beeps, and voice prompts.",
        "settings": [
            {
                "key": "squelch",
                "label": "Squelch",
                "type": "int",
                "min": 0,
                "max": 9,
                "default": "3",
                "description": "How strong a signal must be before the speaker opens. 0 lets noise through. Higher steps ignore weak signals. On most Baofeng-style radios this is the SQL menu.",
            },
            {
                "key": "beep",
                "label": "Key beep",
                "type": "bool",
                "default": "true",
                "description": "Beep when a key is pressed. Turn it off when you want a quiet radio in a vehicle or a meeting.",
            },
            {
                "key": "voice",
                "label": "Voice prompt",
                "type": "choice",
                "choices": ["Off", "English", "Chinese"],
                "default": "English",
                "description": "Spoken channel number when you turn the knob. Off leaves only the display.",
            },
            {
                "key": "vox",
                "label": "VOX",
                "type": "int",
                "min": 0,
                "max": 10,
                "default": "0",
                "description": "Voice-operated transmit. 0 is off. Higher numbers trigger on quieter speech. Leave this off unless you are using a headset.",
            },
            {
                "key": "dual_watch",
                "label": "Dual watch",
                "type": "bool",
                "default": "true",
                "description": "Listen on the A and B VFOs in turn. The radio pauses on whichever side has a signal.",
            },
        ],
    },
    {
        "id": "display",
        "title": "Display / Backlight",
        "description": "Screen behavior you change once and then forget.",
        "settings": [
            {
                "key": "backlight",
                "label": "Backlight seconds",
                "type": "choice",
                "choices": ["Off", "5", "10", "Always"],
                "default": "5",
                "description": "How long the backlight stays on after a keypress. Always is easy to read and uses more battery.",
            },
            {
                "key": "display_mode",
                "label": "Channel display",
                "type": "choice",
                "choices": ["Channel number", "Name", "Frequency"],
                "default": "Name",
                "description": "What the screen shows in memory mode. Name is the alphanumeric tag you programmed.",
            },
            {
                "key": "menu_language",
                "label": "Menu language",
                "type": "choice",
                "choices": ["English", "Chinese"],
                "default": "English",
                "description": "Language for the radio's own menu, separate from ChirpDeck.",
            },
            {
                "key": "screen_color",
                "label": "Screen color",
                "type": "choice",
                "choices": ["White", "Amber", "Blue"],
                "default": "Amber",
                "radios": ["baofeng-k6", "quansheng-uvk5"],
                "description": "Color displays on the K6 and UV-K5. The UV-5R has a fixed backlight color, so this card stays hidden there.",
            },
        ],
    },
    {
        "id": "scan",
        "title": "Scan / Roger Beep",
        "description": "Scan resume and the tone some radios send when you unkey.",
        "settings": [
            {
                "key": "scan_mode",
                "label": "Scan resume",
                "type": "choice",
                "choices": ["Time", "Carrier", "Search"],
                "default": "Time",
                "description": "Time (TO) stays on a busy channel for a few seconds, then moves on. Carrier (CO) stays until the signal drops. Search (SE) stops and holds.",
            },
            {
                "key": "roger_beep",
                "label": "Roger beep",
                "type": "bool",
                "default": "false",
                "description": "A short tone sent when you release the PTT. Many repeaters and nets ask you to leave this off.",
            },
            {
                "key": "tail_tone",
                "label": "Squelch tail elimination",
                "type": "bool",
                "default": "true",
                "description": "Cuts the burst of noise at the end of a repeater transmission. Often called STE or tail tone.",
            },
            {
                "key": "priority_scan",
                "label": "Priority scan",
                "type": "bool",
                "default": "false",
                "description": "Keep checking a chosen channel while scanning the rest of the memories.",
            },
        ],
    },
    {
        "id": "keys",
        "title": "Side Keys",
        "description": "Short and long presses of the buttons under the PTT.",
        "settings": [
            {
                "key": "pf1_short",
                "label": "PF1 short press",
                "type": "choice",
                "choices": ["Monitor", "Scan", "Flashlight", "FM Radio", "Alarm", "Disabled"],
                "default": "Monitor",
                "description": "A quick press of the top side key. Monitor opens the squelch so you can hear a weak signal.",
            },
            {
                "key": "pf1_long",
                "label": "PF1 long press",
                "type": "choice",
                "choices": ["Monitor", "Scan", "Flashlight", "FM Radio", "Alarm", "Disabled"],
                "default": "Flashlight",
                "description": "Hold the top side key. Flashlight is the usual long-press default on these handhelds.",
            },
            {
                "key": "pf2_short",
                "label": "PF2 short press",
                "type": "choice",
                "choices": ["Monitor", "Scan", "TX Power", "FM Radio", "Alarm", "Disabled"],
                "default": "Scan",
                "description": "The lower side key. Scan starts the memory scan.",
            },
            {
                "key": "monitor_key",
                "label": "Momentary monitor",
                "type": "bool",
                "default": "true",
                "description": "Hold to listen, release to close the squelch. Off makes monitor a toggle.",
            },
        ],
    },
    {
        "id": "power",
        "title": "Power / Battery",
        "description": "Transmit timeout and battery saver. These do not change per-channel power.",
        "settings": [
            {
                "key": "tx_timeout",
                "label": "Transmit timeout",
                "type": "choice",
                "choices": ["Off", "30s", "60s", "120s", "180s"],
                "default": "60s",
                "description": "Time-out timer. The radio stops transmitting if the PTT stays down, which keeps a stuck key from holding a repeater.",
            },
            {
                "key": "busy_lock",
                "label": "Busy channel lockout",
                "type": "bool",
                "default": "false",
                "description": "Refuse to transmit when the channel is already busy. Useful on shared GMRS and repeater channels.",
            },
            {
                "key": "battery_save",
                "label": "Battery saver",
                "type": "choice",
                "choices": ["Off", "1:2", "1:4", "1:8"],
                "default": "1:4",
                "description": "The receiver sleeps between checks. Higher ratios last longer and can clip the start of a transmission.",
            },
            {
                "key": "power_on_display",
                "label": "Power-on message",
                "type": "choice",
                "choices": ["Full screen", "Message", "Voltage"],
                "default": "Voltage",
                "description": "What you see for a moment when the radio turns on. Voltage is a quick battery check.",
            },
        ],
    },
]


def default_settings(radio_id: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for group in schema_for(radio_id):
        for field in group.settings:
            values[field.key] = field.default
    return values


def schema_for(radio_id: str, values: dict[str, str] | None = None) -> list[SettingGroup]:
    current = values or {}
    groups: list[SettingGroup] = []
    for group in _GROUPS:
        fields: list[SettingField] = []
        for raw in group["settings"]:
            radios = list(raw.get("radios") or [])
            if radios and radio_id not in radios:
                continue
            fields.append(SettingField(
                key=raw["key"],
                label=raw["label"],
                type=raw["type"],
                description=raw["description"],
                default=raw["default"],
                value=str(current.get(raw["key"], raw["default"])),
                min=raw.get("min"),
                max=raw.get("max"),
                choices=list(raw.get("choices") or []),
                radios=radios,
            ))
        if fields:
            groups.append(SettingGroup(
                id=group["id"],
                title=group["title"],
                description=group["description"],
                settings=fields,
            ))
    return groups
