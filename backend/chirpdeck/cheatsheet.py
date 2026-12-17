"""Printable pocket reference for the current lineup."""

from __future__ import annotations

import html

from chirpdeck.backups import latest_confirmed_backup, restore_channels
from chirpdeck.channels import category_for, duplex_label, evaluate, tone_label
from chirpdeck.models import BackupSummary, Channel, RadioProfile

NO_BACKUP_CAPTION = "No radio backup yet — showing current working lineup"
BACKUP_UNREADABLE_CAPTION = "Could not read the latest radio backup — showing current working lineup"


def cheatsheet_source(fallback: list[Channel]) -> tuple[list[Channel], str, BackupSummary | None]:
    """Channels for the pocket card: latest radio backup, or the working lineup."""

    summary = latest_confirmed_backup()
    if summary is None:
        return list(fallback), NO_BACKUP_CAPTION, None
    try:
        _summary, channels, _settings = restore_channels(summary.id)
    except Exception:
        return list(fallback), BACKUP_UNREADABLE_CAPTION, None
    return channels, f"From latest radio backup ({summary.created_at})", summary

_ICONS = {
    "ham": '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="#3b6cff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4.9 19.1C1 15.2 1 8.8 4.9 4.9"/><path d="M7.8 16.2c-2.3-2.3-2.3-6.1 0-8.5"/><circle cx="12" cy="12" r="2"/><path d="M16.2 7.8c2.3 2.3 2.3 6.1 0 8.5"/><path d="M19.1 4.9C23 8.8 23 15.1 19.1 19"/></svg>',
    "gmrs": '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="#0d8a55" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="7" y="8" width="10" height="13" rx="2"/><path d="M10 8V3"/><path d="M10 13h4"/><path d="M10 17h4"/></svg>',
    "frs": '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="#0d8a55" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="7" y="8" width="10" height="13" rx="2"/><path d="M10 8V3"/><path d="M10 13h4"/><path d="M10 17h4"/></svg>',
    "murs": '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="#0d8a55" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="7" y="8" width="10" height="13" rx="2"/><path d="M10 8V3"/><path d="M10 13h4"/><path d="M10 17h4"/></svg>',
    "noaa": '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="#0284c7" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/><path d="M13 13l-2 4h3l-2 4"/></svg>',
    "airband": '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="#b45309" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.8 19.2 16 11l3.5-3.5C21 6 21.5 4 21 3c-1-.5-3 0-4.5 1.5L13 8 4.8 6.2c-.5-.1-.9.1-1.1.5l-.3.5c-.2.5-.1 1 .3 1.3L9 12l-2 3H4l-1 1 3 2 2 3 1-1v-3l3-2 3.5 5.3c.3.4.8.5 1.3.3l.5-.2c.4-.3.6-.7.5-1.2Z"/></svg>',
    "marine": '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="#0f766e" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="5" r="2"/><path d="M12 7v13"/><path d="M5 11h14"/><path d="M7 19c1.5 2 3.2 3 5 3s3.5-1 5-3"/></svg>',
    "public-safety": '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="#be123c" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z"/></svg>',
    "other": '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="#475569" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="8"/></svg>',
}


def render_cheatsheet(radio: RadioProfile, channels: list[Channel], caption: str = "") -> str:
    rows = []
    for channel in sorted(channels, key=lambda item: item.slot):
        category = category_for(channel.freq_mhz, channel.mode)
        result = evaluate(radio, channel.freq_mhz, channel.mode)
        rx_only = result.rx_only or channel.duplex == "off"
        badge = '<span class="rx">RX only</span>' if rx_only else '<span class="tx">TX/RX</span>'
        icon = _ICONS.get(category, _ICONS["other"])
        rows.append(
            "<tr>"
            f"<td class='slot'>{int(channel.slot):02d}</td>"
            f"<td class='icon'>{icon}</td>"
            f"<td class='name'>{html.escape(channel.name or '—')}</td>"
            f"<td class='freq'>{channel.freq_mhz:.5f}</td>"
            f"<td>{html.escape(duplex_label(channel))}</td>"
            f"<td>{html.escape(tone_label(channel))}</td>"
            f"<td>{badge}</td>"
            "</tr>"
        )
    body = "\n".join(rows) or "<tr><td colspan='7'>No channels in this lineup.</td></tr>"
    title = html.escape(f"ChirpDeck cheat sheet — {radio.label}")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>{title}</title>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<style>
  body {{ font-family: "Segoe UI", Ubuntu, sans-serif; margin: 24px; color: #142033; background: #f7f8fb; }}
  h1 {{ font-size: 20px; margin: 0 0 4px; }}
  p {{ margin: 0 0 16px; color: #52627a; }}
  table {{ width: 100%; border-collapse: collapse; background: white; }}
  th, td {{ border-bottom: 1px solid #e4e9f2; padding: 8px 10px; text-align: left; font-size: 14px; }}
  th {{ font-size: 11px; letter-spacing: 0.06em; text-transform: uppercase; color: #64748b; }}
  .slot {{ font-variant-numeric: tabular-nums; font-weight: 700; }}
  .freq {{ font-family: "Cascadia Code", "Ubuntu Mono", ui-monospace, monospace; font-weight: 650; }}
  .rx {{ background: #fff4d6; color: #8a5a00; border-radius: 999px; padding: 2px 8px; font-size: 12px; }}
  .tx {{ background: #e5f8ee; color: #0d7a45; border-radius: 999px; padding: 2px 8px; font-size: 12px; }}
  .icon svg {{ display: block; }}
  @media print {{
    body {{ background: white; margin: 0.4in; }}
    table {{ break-inside: auto; }}
    tr {{ break-inside: avoid; }}
  }}
</style>
</head>
<body>
<h1>{title}</h1>
<p class="source">{html.escape(caption)}</p>
<p>{len(channels)} channel(s). RX only means transmit is locked off. Print this page and choose Save as PDF for a phone copy.</p>
<table>
<thead><tr><th>Slot</th><th></th><th>Name</th><th>MHz</th><th>Offset</th><th>Tone</th><th>TX</th></tr></thead>
<tbody>
{body}
</tbody>
</table>
</body>
</html>
"""
