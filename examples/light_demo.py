"""A lightweight demo app: small footprint, should pass a 512 MB budget.

Usage: python examples/light_demo.py
"""
import time


def main():
    # ~20 MB of data, pages touched so it is really resident.
    data = bytearray(20 * 1024 * 1024)
    for i in range(0, len(data), 4096):
        data[i] = 1
    total = sum(data[::4096])
    print(f"light_demo: working with 20 MB, checksum pages={total}")
    time.sleep(0.6)
    print("light_demo: done")


if __name__ == "__main__":
    main()
