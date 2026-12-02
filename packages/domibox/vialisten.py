"""Poll the KM16 key matrix over VIA raw HID and print changes.
VIA raw HID is a vendor channel: macOS does not need Input Monitoring for
it, so this works over ssh. Usage: vialisten.py [seconds]"""
import ctypes, sys, time, hid
ctypes.CDLL(hid.__file__).hid_darwin_set_open_exclusive(0)

p = [d['path'] for d in hid.enumerate(0x28e9, 0x3145) if d['usage_page'] == 0xff60][0]
h = hid.device(); h.open_path(p)
end = time.time() + float(sys.argv[1] if len(sys.argv) > 1 else 30)
last = None
print('polling', flush=True)
while time.time() < end:
    h.write(bytes([0, 0x02, 0x03] + [0] * 30))
    r = bytes(h.read(32, 200))[2:]
    if r != last:
        print(f'{time.time():.2f}', r.hex(), flush=True)
        last = r
    time.sleep(0.01)
