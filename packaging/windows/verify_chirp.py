"""Fail the Windows bundle build unless CHIRP and the Baofeng K6 driver import."""

from __future__ import annotations

import sys


K6_IDS = ("Baofeng_K6", "Baofeng_UV-K6", "Baofeng_K6_HT")


def main() -> int:
    try:
        import chirp
    except Exception as exc:
        print(f"CHIRP is not bundled: import chirp failed ({exc.__class__.__name__}: {exc})", file=sys.stderr)
        return 1

    version = getattr(chirp, "CHIRP_VERSION", None) or getattr(chirp, "__version__", "unknown")
    origin = getattr(chirp, "__file__", "unknown")
    print(f"Imported chirp {version} from {origin}")

    try:
        import chirp.directory as directory
    except Exception as exc:
        print(f"CHIRP directory failed to import ({exc.__class__.__name__}: {exc})", file=sys.stderr)
        return 1

    try:
        directory.import_drivers()
    except Exception as exc:
        print(f"CHIRP drivers failed to import ({exc.__class__.__name__}: {exc})", file=sys.stderr)
        return 1

    radio = None
    last_error = None
    for ident in K6_IDS:
        try:
            radio = directory.get_radio(ident)
            print(f"Baofeng K6 driver import ok: {ident} -> {radio}")
            break
        except Exception as exc:
            last_error = exc

    if radio is None:
        try:
            from chirp.drivers import baofeng_uv17Pro

            radio = getattr(baofeng_uv17Pro, "BFK6", None)
            if radio is None:
                raise RuntimeError("chirp.drivers.baofeng_uv17Pro has no BFK6 class")
            print(f"Baofeng K6 driver import ok: chirp.drivers.baofeng_uv17Pro.BFK6 -> {radio}")
        except Exception as exc:
            print(
                "Baofeng K6 driver is missing from the bundled CHIRP package. "
                f"Tried {', '.join(K6_IDS)} ({last_error}) and baofeng_uv17Pro ({exc}).",
                file=sys.stderr,
            )
            return 1

    mapping = getattr(directory, "DRV_TO_RADIO", {}) or {}
    print(f"CHIRP registered {len(mapping)} radios.")
    if len(mapping) < 1:
        print("CHIRP imported but registered no radio drivers.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
