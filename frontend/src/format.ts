import type { Channel } from "./types";

export function formatMHz(value: number): string {
  if (!Number.isFinite(value)) return "—";
  const text = value.toFixed(6).replace(/0+$/, "").replace(/\.$/, "");
  const decimals = text.includes(".") ? text.split(".")[1].length : 0;
  if (decimals < 3) return value.toFixed(3);
  return text;
}

export function formatToneHz(value: number): string {
  const rounded = Math.round(value * 10) / 10;
  return Number.isInteger(rounded) ? rounded.toFixed(1) : String(rounded);
}

export function duplexLabel(value: string): string {
  if (value === "+") return "+";
  if (value === "-") return "−";
  if (value === "off") return "RX off";
  if (value === "split") return "Split";
  return "Simplex";
}

export function toneLabel(channel: Pick<Channel, "tmode" | "rtone" | "ctone" | "dtcs">): string {
  if (!channel.tmode) return "None";
  if (channel.tmode === "DTCS" || channel.tmode === "DTCS-R") return `DCS ${channel.dtcs}`;
  if (channel.tmode === "TSQL" || channel.tmode === "TSQL-R") {
    return `${formatToneHz(channel.rtone)} / ${formatToneHz(channel.ctone)}`;
  }
  return formatToneHz(channel.rtone);
}

export function offsetLabel(channel: Pick<Channel, "duplex" | "offset_mhz">): string {
  if (!channel.duplex || channel.duplex === "off") return duplexLabel(channel.duplex);
  const sign = channel.duplex === "-" ? "−" : channel.duplex === "+" ? "+" : channel.duplex;
  return `${sign}${formatMHz(channel.offset_mhz)}`;
}

export function suggestOffset(freq: number): number {
  if (freq >= 144 && freq <= 148) return 0.6;
  if (freq >= 222 && freq <= 225) return 1.6;
  if (freq >= 420 && freq <= 450) return 5;
  if (freq >= 462.55 && freq <= 462.725) return 5;
  return 0.6;
}

const GMRS_FRS: Array<[number, string]> = [
  [462.5625, "gmrs"],
  [462.5875, "gmrs"],
  [462.6125, "gmrs"],
  [462.6375, "gmrs"],
  [462.6625, "gmrs"],
  [462.6875, "gmrs"],
  [462.7125, "gmrs"],
  [467.5625, "frs"],
  [467.5875, "frs"],
  [467.6125, "frs"],
  [467.6375, "frs"],
  [467.6625, "frs"],
  [467.6875, "frs"],
  [467.7125, "frs"],
  [462.55, "gmrs"],
  [462.575, "gmrs"],
  [462.6, "gmrs"],
  [462.625, "gmrs"],
  [462.65, "gmrs"],
  [462.675, "gmrs"],
  [462.7, "gmrs"],
  [462.725, "gmrs"],
];

const MURS = [151.82, 151.88, 151.94, 154.57, 154.6];

export function categoryFor(freq: number, mode = "FM"): string {
  const modeUp = (mode || "").toUpperCase();
  if (modeUp === "P25" || modeUp === "DMR" || modeUp === "NXDN") return "public-safety";
  if (freq >= 162.4 && freq <= 162.55) return "noaa";
  if (freq >= 108 && freq < 137) return "airband";
  if ((freq >= 851 && freq <= 869) || (freq >= 758 && freq <= 775) || (freq >= 769 && freq <= 805)) return "public-safety";
  for (const [known, category] of GMRS_FRS) {
    if (Math.abs(freq - known) <= 0.003) return category;
  }
  for (const known of MURS) {
    if (Math.abs(freq - known) <= 0.003) return "murs";
  }
  if ((freq >= 156 && freq <= 157.425) || (freq >= 160.6 && freq <= 162.025)) return "marine";
  if (
    (freq >= 28 && freq <= 29.7) ||
    (freq >= 50 && freq <= 54) ||
    (freq >= 144 && freq <= 148) ||
    (freq >= 222 && freq <= 225) ||
    (freq >= 420 && freq <= 450)
  ) {
    return "ham";
  }
  return "other";
}

export function categoryLabel(category: string): string {
  switch (category) {
    case "ham":
      return "Ham";
    case "gmrs":
      return "GMRS";
    case "frs":
      return "FRS";
    case "murs":
      return "MURS";
    case "noaa":
      return "NOAA";
    case "airband":
      return "Airband";
    case "marine":
      return "Marine";
    case "public-safety":
      return "Public safety";
    default:
      return "Other";
  }
}

export function directoryLabel(status: string): string {
  if (status === "repeaterbook") return "RepeaterBook";
  if (status === "cache") return "Cached RepeaterBook";
  if (status === "stale-cache") return "Saved cache";
  return "Built-in tables";
}

export function slotSpan(bounds: number[]): string {
  const lo = bounds[0] ?? 1;
  const hi = bounds[1] ?? lo;
  return `${hi - lo + 1} slots · ${lo}–${hi}`;
}

export function blankChannel(slot: number, mode = "FM", power = "High"): Channel {
  return {
    slot,
    name: "NEW",
    freq_mhz: 146.52,
    duplex: "",
    offset_mhz: 0,
    tmode: "",
    rtone: 88.5,
    ctone: 88.5,
    dtcs: 23,
    dtcs_polarity: "NN",
    rx_dtcs: 23,
    cross_mode: "Tone->Tone",
    mode,
    power,
    skip: "",
    comment: "",
    tuning_step: 5,
  };
}
