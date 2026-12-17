"""Guided tutorial and column-header glossary from the approved spec."""

from __future__ import annotations

from chirpdeck.models import TutorialStep

TUTORIAL_STEPS = [
    TutorialStep(
        title="1. Plug in your cable and connect your radio",
        body="Plug your CH340 USB programming cable into the computer and firmly into the radio's 2-pin accessory jack, then power the radio on at mid-high volume. ChirpDeck looks for COM ports on Windows and /dev/ttyUSB ports on Ubuntu.",
        tip="On Ubuntu, ChirpDeck checks your dialout group so a missing permission is a plain sentence instead of a serial traceback.",
    ),
    TutorialStep(
        title="2. Download first (automatic backup)",
        body="Download from the radio before you edit. ChirpDeck saves a timestamped image backup and reads frequency bands, slot count, and channel-name length from the CHIRP driver when that package is installed.",
        tip="If a later upload goes wrong, restore any earlier snapshot from the backup drawer.",
    ),
    TutorialStep(
        title="3. Add local stations with Find Frequencies",
        body="Type a city, ZIP, or coordinates. ChirpDeck lists nearby ham repeaters when RepeaterBook answers, and always lists NOAA Weather, GMRS, FRS, MURS, calling frequencies, marine VHF, and airband. Turn on “Only compatible with this radio” to hide what the radio cannot tune.",
        tip="Try San Antonio, TX and Niceville, FL, then click Add on a repeater or a NOAA station.",
    ),
    TutorialStep(
        title="4. Plain-English radio terms (Duplex, Offset, Tone)",
        body="Simplex means radio-to-radio on one frequency. A repeater uses Duplex (+ or −) and Offset (often 0.6 MHz on 2m and 5.0 MHz on 70cm) so you transmit on one frequency and listen on another. Tone (CTCSS or DCS) is the sub-audible key that opens the repeater. RX Only locks transmit off for weather and airband.",
        tip="Hover any column header for the same explanation while you edit.",
    ),
    TutorialStep(
        title="5. Check warnings and upload safely",
        body="Before writing the radio, ChirpDeck marks out-of-band frequencies and names that are too long, then shows a side-by-side diff against the last download. Confirm the diff to flash. In offline mode the backup and diff still run, and the radio is not written.",
        tip="You can hide this walkthrough from the header and open it again any time.",
    ),
]

COLUMN_TIPS = {
    "slot": "Memory number written to the radio. CHIRP CSV calls this Location. The UV-5R uses 0–127.",
    "name": "Alphanumeric tag stored with the memory. Each radio has a maximum length. The UV-5R allows 7 characters, the UV-K5 allows 10, and the K6 allows 12.",
    "frequency": "Receive frequency in MHz. This is the frequency you listen on.",
    "duplex": "Simplex uses one frequency for transmit and receive. Plus or minus shifts transmit by the offset so a repeater can hear you. Split stores a separate transmit frequency. RX Off disables transmit.",
    "offset": "How far the transmit frequency sits from the receive frequency. Common values are 0.600 MHz on 2 meters, 1.600 MHz on 1.25 meters, and 5.000 MHz on 70 centimeters and GMRS repeaters.",
    "tone": "CTCSS (a tone in Hz, such as 179.9) or DCS (a digital code). Tone transmits the tone. TSQL transmits it and also requires it on receive. None means no tone.",
    "mode": "FM is normal voice. NFM is narrow FM, used by many public-safety and MURS channels. AM is for aircraft receive. Digital modes such as P25 are flagged when the radio cannot do them.",
    "power": "Transmit power for this memory. High, Med, and Low depend on the radio. Listen-only channels are stored at Low when that level exists.",
    "rx_only": "Transmit is disabled. ChirpDeck sets this automatically for NOAA Weather, airband, and other listen-only services so the radio cannot key up there.",
}

LEGEND = [
    {"category": "ham", "label": "Ham / Amateur", "detail": "2m, 1.25m, and 70cm repeaters and calling frequencies."},
    {"category": "gmrs", "label": "GMRS / FRS / MURS", "detail": "Family radio, GMRS repeaters, and MURS. The handheld icon covers all three."},
    {"category": "noaa", "label": "NOAA Weather", "detail": "Official weather radio. Transmit is locked off."},
    {"category": "airband", "label": "Airband", "detail": "Aviation AM, towers, and ATIS. Transmit is locked off."},
    {"category": "marine", "label": "Marine VHF", "detail": "Harbor, calling, and distress channels such as channel 16."},
    {"category": "public-safety", "label": "Public safety", "detail": "Municipal and trunked systems. Often outside what a handheld can tune, or digital-only."},
]
