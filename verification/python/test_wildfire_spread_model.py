#!/usr/bin/env python3

import os
import sys
import unittest

THIS_DIR = os.path.dirname(__file__)
REPO_ROOT = os.path.abspath(os.path.join(THIS_DIR, "..", ".."))
CLOUDFIRE_DIR = os.path.join(REPO_ROOT, "cloudfire")
if CLOUDFIRE_DIR not in sys.path:
    sys.path.insert(0, CLOUDFIRE_DIR)

from wildfire_spread_model import BURNED, BURNING, FuelModel, WildfireSpreadModel


class WildfireSpreadModelTests(unittest.TestCase):
    def test_burnout_transitions_to_burned(self) -> None:
        model = WildfireSpreadModel(width=9, height=9, cell_size_m=10.0, dt_min=1.0)
        model.set_fuel_models({1: FuelModel(base_ros_m_min=100.0, burnout_min=3.0)})
        model.configure_uniform_environment(
            fuel_code=1,
            moisture=0.01,
            wind_speed_m_s=0.0,
            wind_to_dir_deg=0.0,
            slope_deg=0.0,
            uphill_dir_deg=0.0,
        )
        model.ignite_cells([(4, 4)])
        for _ in range(3):
            model.step()
        self.assertEqual(model.state[4][4], BURNED)

    def test_east_wind_biases_spread_eastward(self) -> None:
        model = WildfireSpreadModel(width=31, height=31, cell_size_m=10.0, dt_min=1.0, wind_coeff=0.25)
        model.set_fuel_models({1: FuelModel(base_ros_m_min=10.0, burnout_min=25.0)})
        model.configure_uniform_environment(
            fuel_code=1,
            moisture=0.03,
            wind_speed_m_s=8.0,
            wind_to_dir_deg=0.0,  # blowing east
            slope_deg=0.0,
            uphill_dir_deg=0.0,
        )

        cx = model.width // 2
        cy = model.height // 2
        model.ignite_cells([(cx, cy)])
        model.run(10)

        east = west = 0
        for y in range(model.height):
            for x in range(model.width):
                if model.state[y][x] in (BURNING, BURNED):
                    if x > cx:
                        east += 1
                    elif x < cx:
                        west += 1
        self.assertGreater(east, west)


if __name__ == "__main__":
    unittest.main()

