#!/usr/bin/env python3
"""Command-line demo for the ELMFIRE-inspired Python wildfire model."""

from __future__ import annotations

import argparse

from wildfire_spread_model import build_default_model


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run an ELMFIRE-inspired wildfire spread simulation.")
    parser.add_argument("--width", type=int, default=80, help="Grid width in cells")
    parser.add_argument("--height", type=int, default=60, help="Grid height in cells")
    parser.add_argument("--steps", type=int, default=120, help="Number of time steps to run")
    parser.add_argument(
        "--print-every",
        type=int,
        default=20,
        help="Print an ASCII fire map every N steps (0 disables map output)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    model = build_default_model(args.width, args.height)
    cx = args.width // 2
    cy = args.height // 2
    model.ignite_cells([(cx, cy)])

    print("Starting simulation...")
    print(f"grid={args.width}x{args.height}, dt={model.dt_min:.2f} min, steps={args.steps}")
    print()

    for i in range(1, args.steps + 1):
        stats = model.step()
        if i % max(1, args.print_every) == 0 or i == 1 or i == args.steps:
            print(
                f"step={i:4d} time={stats.time_min:6.1f} min "
                f"unburned={stats.unburned_cells:5d} "
                f"burning={stats.burning_cells:5d} burned={stats.burned_cells:5d}"
            )
            if args.print_every > 0 and i % args.print_every == 0:
                print(model.ascii_map())
                print()

    print("Simulation complete.")


if __name__ == "__main__":
    main()

