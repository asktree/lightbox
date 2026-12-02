"""Find the Lovense Domi 2 over BLE and talk to it.

Run from a Terminal window on hearth itself, not over ssh. macOS blocks
Bluetooth for processes started over ssh (TCC): the scan sees 0 devices.

  .venv/bin/python probe.py          # scan, connect, ask type + battery
  .venv/bin/python probe.py --buzz   # also buzz at 4/20 for 1 s, then stop
"""
import asyncio
import sys

from bleak import BleakClient, BleakScanner

# Lovense UART services: <xx>300001-0023-4bd4-bbd5-a6920e4c5653 (TX ...0002,
# RX ...0003), and the older Nordic UART on early toys.
LOVENSE_SUFFIX = "-0023-4bd4-bbd5-a6920e4c5653"
NORDIC_SERVICE = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"


async def find_toy():
    print("Scanning 10 s for LVS-* devices...")
    found = await BleakScanner.discover(timeout=10, return_adv=True)
    print(f"  saw {len(found)} BLE devices in total")
    for dev, adv in found.values():
        name = dev.name or adv.local_name or ""
        if name.startswith("LVS-"):
            print(f"  found {name} at {dev.address} (RSSI {adv.rssi})")
            return dev
    return None


def uart_chars(client):
    for svc in client.services:
        u = svc.uuid.lower()
        if u.endswith(LOVENSE_SUFFIX) or u == NORDIC_SERVICE:
            tx = rx = None
            for ch in svc.characteristics:
                if "notify" in ch.properties:
                    rx = ch
                elif "write" in ch.properties or "write-without-response" in ch.properties:
                    tx = ch
            if tx and rx:
                return tx, rx
    return None, None


async def main():
    dev = await find_toy()
    if not dev:
        print("No Lovense toy found. Turn the Domi on (hold the power button) "
              "and make sure the Lovense app is not connected to it.")
        return 1
    async with BleakClient(dev) as client:
        tx, rx = uart_chars(client)
        if not tx:
            print("Connected, but found no Lovense UART service. Services:")
            for svc in client.services:
                print(" ", svc.uuid, [(c.uuid, c.properties) for c in svc.characteristics])
            return 1
        print(f"  TX {tx.uuid}\n  RX {rx.uuid}")
        await client.start_notify(rx, lambda _c, data: print("  <-", data.decode(errors="replace")))

        async def send(cmd):
            print("  ->", cmd)
            await client.write_gatt_char(tx, cmd.encode(), response=False)
            await asyncio.sleep(0.4)

        await send("DeviceType;")
        await send("Battery;")
        if "--buzz" in sys.argv:
            try:
                await send("Vibrate:4;")
                await asyncio.sleep(1.0)
            finally:
                await send("Vibrate:0;")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
