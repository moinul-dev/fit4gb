"""A heavy demo app: allocates a configurable amount of RAM.

Usage: python examples/heavy_demo.py [megabytes]   (default 600)

Try it with a small budget to see Fit4GB kill it before it can freeze
a 4 GB laptop:
    fit4gb check --budget 256MB -- python examples/heavy_demo.py 600
"""
import sys
import time


def main():
    mb = int(sys.argv[1]) if len(sys.argv) > 1 else 600
    print(f"heavy_demo: allocating {mb} MB ...", flush=True)
    chunks = []
    chunk = 10 * 1024 * 1024
    allocated = 0
    while allocated < mb * 1024 * 1024:
        buf = bytearray(chunk)
        for i in range(0, chunk, 4096):  # touch every page -> resident
            buf[i] = 1
        chunks.append(buf)
        allocated += chunk
        time.sleep(0.02)  # allocate gradually so polling can catch it
    print(f"heavy_demo: holding {mb} MB", flush=True)
    time.sleep(2)
    print("heavy_demo: done")


if __name__ == "__main__":
    main()
