"""Print raw HID reports from the KM16 dongle. Usage: listen.py [seconds]
Reopens the dongle if it drops out."""
import ctypes, sys, time, hid
# hidapi seizes devices on macOS by default; a keyboard can't be seized.
ctypes.CDLL(hid.__file__).hid_darwin_set_open_exclusive(0)


def open_all():
    seen, devs = set(), []
    # 2.4G dongle, then the pad on its own USB-C cable.
    for d in hid.enumerate(0x56d, 0xc077) + hid.enumerate(0x28e9, 0x3145):
        if d['path'] in seen: continue
        seen.add(d['path'])
        h = hid.device(); h.open_path(d['path']); h.set_nonblocking(True)
        devs.append((d['interface_number'], h))
    return devs


end = time.time() + float(sys.argv[1] if len(sys.argv) > 1 else 30)
devs = []
while time.time() < end:
    if not devs:
        try:
            devs = open_all()
            print(f'{time.time():.2f} open, interfaces', [i for i, _ in devs], flush=True)
        except OSError as e:
            devs = []
        if not devs:
            time.sleep(0.5); continue
    try:
        for i, h in devs:
            r = h.read(64)
            if r: print(f'{time.time():.2f} if{i}', ' '.join(f'{b:02x}' for b in r), flush=True)
    except OSError:
        print(f'{time.time():.2f} dropped', flush=True)
        for _, h in devs: h.close()
        devs = []
    time.sleep(0.002)
