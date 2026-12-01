"""Diagnose GM320 lighting: lists its HID collections, reads their report
descriptors and tries the static-red packet on each vendor collection.

    python tools\\hid_diag.py

Only sends the lighting packets documented for this chip (report 0x07),
padded to different lengths. Paste the whole output back.
"""
import hid

VID, PID = 0x30FA, 0x1440
RED = [bytes([0x07, 0x13, 0xFF, 0xA0, 0x0B, 0x08, 0x00, 0x00]),       # mode: direct, full brightness
       *[bytes([0x07, 0x14, (slot << 4) | 0xF, 0x0F, 0, 0, 0, 0]) for slot in range(0, 11, 2)]]


def feature_sizes(desc):
    """Walk a HID report descriptor; return {report_id: feature bytes}."""
    sizes, rid, rsize, rcount, i = {}, 0, 0, 0, 0
    while i < len(desc):
        b = desc[i]
        n = {0: 0, 1: 1, 2: 2, 3: 4}[b & 3]
        val = int.from_bytes(bytes(desc[i + 1:i + 1 + n]), "little")
        tag = b & 0xFC
        if tag == 0x84: rid = val
        elif tag == 0x74: rsize = val
        elif tag == 0x94: rcount = val
        elif tag == 0xB0: sizes[rid] = sizes.get(rid, 0) + rsize * rcount // 8
        i += 1 + n
    return sizes


devs = hid.enumerate(VID, PID)
if not devs:
    raise SystemExit("30FA:1440 not found")
print("hidapi module:", getattr(hid, "__file__", "?"))
for d in devs:
    page, usage = d["usage_page"], d["usage"]
    print(f"\n== if={d['interface_number']} page={page:04X} usage={usage:04X}")
    if page < 0xFF00:
        continue
    h = hid.device()
    try:
        h.open_path(d["path"])
    except Exception as e:
        print("   open failed:", e)
        continue
    try:
        desc = h.get_report_descriptor()
        print("   descriptor:", bytes(desc).hex(" "))
        print("   feature report sizes (id: bytes):", feature_sizes(desc))
    except Exception as e:
        print("   descriptor read failed:", e)
    for length in (8, 9, 17, 33, 65):
        results = []
        for pkt in RED:
            buf = pkt + bytes(max(0, length - len(pkt)))
            try:
                results.append(h.send_feature_report(buf))
            except Exception as e:
                results.append(f"err:{e}")
        err = ""
        try:
            err = h.error()
        except Exception:
            pass
        print(f"   send len {length:2d}: {results}  {err or ''}")
    h.close()
print("\nDid the mouse turn red at any point? Tell Claude which length, if any.")
