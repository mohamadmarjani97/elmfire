#!/usr/bin/env python3
"""ELMFIRE-inspired wildfire spread model implemented in pure Python.

This module is intentionally lightweight and dependency-free. It is not a full
replacement for ELMFIRE's level-set solver, but it captures key behaviors:
  * fuel-dependent base spread rates
  * wind- and slope-aligned directional spread
  * finite burn duration per fuel type
  * optional stochastic spotting downwind
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


UNBURNED = 0
BURNING = 1
BURNED = 2


@dataclass(frozen=True)
class FuelModel:
    """Simplified fuel description for spread calculations.

    Attributes:
        base_ros_m_min:
            No-wind/no-slope rate of spread (meters per minute).
        burnout_min:
            Residence time for active flaming combustion in this fuel.
        moisture_extinction:
            Dead fuel moisture of extinction (fraction, e.g. 0.3).
    """

    base_ros_m_min: float
    burnout_min: float
    moisture_extinction: float = 0.3


@dataclass
class SimulationStats:
    """Summary of model state at a time instant."""

    time_min: float
    unburned_cells: int
    burning_cells: int
    burned_cells: int


class WildfireSpreadModel:
    """ELMFIRE-inspired cellular spread model.

    The spread process is represented on a 2D raster. Burning cells transfer
    "ignition potential" to neighboring cells according to directional ROS.
    A neighbor ignites once cumulative ignition potential reaches 1.0.
    """

    def __init__(
        self,
        width: int,
        height: int,
        *,
        cell_size_m: float = 30.0,
        dt_min: float = 1.0,
        wind_coeff: float = 0.10,
        slope_coeff: float = 3.0,
        ignition_threshold: float = 1.0,
        spotting_enabled: bool = False,
        spotting_prob: float = 0.02,
        spotting_distance_cells: int = 4,
        rng_seed: Optional[int] = None,
    ) -> None:
        if width <= 0 or height <= 0:
            raise ValueError("width and height must be positive")
        if cell_size_m <= 0 or dt_min <= 0:
            raise ValueError("cell_size_m and dt_min must be positive")
        if ignition_threshold <= 0:
            raise ValueError("ignition_threshold must be positive")

        self.width = width
        self.height = height
        self.cell_size_m = cell_size_m
        self.dt_min = dt_min
        self.wind_coeff = wind_coeff
        self.slope_coeff = slope_coeff
        self.ignition_threshold = ignition_threshold

        self.spotting_enabled = spotting_enabled
        self.spotting_prob = spotting_prob
        self.spotting_distance_cells = max(1, spotting_distance_cells)
        self.rng = random.Random(rng_seed)

        # Default "timber litter"-like fuel if a code is missing.
        self.default_fuel = FuelModel(base_ros_m_min=4.0, burnout_min=25.0)
        self.fuel_models: Dict[int, FuelModel] = {1: self.default_fuel}

        # State rasters.
        self.time_min = 0.0
        self.state = self._new_grid_int(UNBURNED)
        self.burn_time = self._new_grid_float(0.0)
        self.exposure = self._new_grid_float(0.0)

        # Environment rasters (can be heterogeneous per cell).
        self.fuel_code = self._new_grid_int(1)
        self.moisture = self._new_grid_float(0.08)  # fraction [0, 1]
        self.wind_speed_m_s = self._new_grid_float(4.0)
        self.wind_to_dir_deg = self._new_grid_float(90.0)  # blowing toward east
        self.slope_deg = self._new_grid_float(0.0)
        self.uphill_dir_deg = self._new_grid_float(0.0)

    def _new_grid_int(self, value: int) -> List[List[int]]:
        return [[value for _ in range(self.width)] for _ in range(self.height)]

    def _new_grid_float(self, value: float) -> List[List[float]]:
        return [[value for _ in range(self.width)] for _ in range(self.height)]

    def set_fuel_models(self, fuel_models: Dict[int, FuelModel]) -> None:
        """Replace fuel model lookup table."""
        if not fuel_models:
            raise ValueError("fuel_models cannot be empty")
        self.fuel_models = dict(fuel_models)
        if 1 in fuel_models:
            self.default_fuel = fuel_models[1]

    def configure_uniform_environment(
        self,
        *,
        fuel_code: int = 1,
        moisture: float = 0.08,
        wind_speed_m_s: float = 4.0,
        wind_to_dir_deg: float = 90.0,
        slope_deg: float = 0.0,
        uphill_dir_deg: float = 0.0,
    ) -> None:
        """Set all environment rasters to uniform values."""
        for y in range(self.height):
            for x in range(self.width):
                self.fuel_code[y][x] = fuel_code
                self.moisture[y][x] = moisture
                self.wind_speed_m_s[y][x] = wind_speed_m_s
                self.wind_to_dir_deg[y][x] = wind_to_dir_deg
                self.slope_deg[y][x] = slope_deg
                self.uphill_dir_deg[y][x] = uphill_dir_deg

    def ignite_cells(self, cells: Iterable[Tuple[int, int]]) -> None:
        """Set selected cells to actively burning."""
        for x, y in cells:
            if not self._in_bounds(x, y):
                continue
            if self.state[y][x] == UNBURNED:
                self.state[y][x] = BURNING
                self.burn_time[y][x] = 0.0
                self.exposure[y][x] = 0.0

    def _in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    @staticmethod
    def _deg_to_unit(direction_deg: float) -> Tuple[float, float]:
        rad = math.radians(direction_deg)
        return math.cos(rad), math.sin(rad)

    def _directional_ros(self, x: int, y: int, nx: int, ny: int) -> float:
        """Directional ROS from source cell (x,y) toward neighbor (nx,ny)."""
        fuel = self.fuel_models.get(self.fuel_code[y][x], self.default_fuel)
        moisture = max(0.0, min(1.0, self.moisture[y][x]))
        moisture_damping = max(0.0, 1.0 - moisture / max(1e-6, fuel.moisture_extinction))
        r0 = fuel.base_ros_m_min * moisture_damping
        if r0 <= 0.0:
            return 0.0

        dx = nx - x
        dy = ny - y
        norm = math.hypot(dx, dy)
        if norm == 0.0:
            return 0.0
        ux = dx / norm
        uy = dy / norm

        wind_dir_x, wind_dir_y = self._deg_to_unit(self.wind_to_dir_deg[y][x])
        wind_alignment = max(0.0, wind_dir_x * ux + wind_dir_y * uy)
        wind_mult = 1.0 + self.wind_coeff * self.wind_speed_m_s[y][x] * wind_alignment

        uphill_x, uphill_y = self._deg_to_unit(self.uphill_dir_deg[y][x])
        slope_alignment = max(0.0, uphill_x * ux + uphill_y * uy)
        slope_tan = math.tan(math.radians(max(0.0, self.slope_deg[y][x])))
        slope_mult = 1.0 + self.slope_coeff * slope_tan * slope_alignment

        return max(0.0, r0 * wind_mult * slope_mult)

    def _neighbor_cells(self, x: int, y: int) -> Sequence[Tuple[int, int]]:
        cells: List[Tuple[int, int]] = []
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                nx = x + dx
                ny = y + dy
                if self._in_bounds(nx, ny):
                    cells.append((nx, ny))
        return cells

    def _attempt_spotting(self, x: int, y: int, pending_ignitions: List[Tuple[int, int]]) -> None:
        if not self.spotting_enabled:
            return
        if self.rng.random() > self.spotting_prob:
            return

        wx, wy = self._deg_to_unit(self.wind_to_dir_deg[y][x])
        sx = int(round(x + wx * self.spotting_distance_cells))
        sy = int(round(y + wy * self.spotting_distance_cells))
        if self._in_bounds(sx, sy) and self.state[sy][sx] == UNBURNED:
            pending_ignitions.append((sx, sy))

    def step(self) -> SimulationStats:
        """Advance model by one time step and return summary stats."""
        incoming = self._new_grid_float(0.0)
        pending_ignitions: List[Tuple[int, int]] = []

        for y in range(self.height):
            for x in range(self.width):
                if self.state[y][x] != BURNING:
                    continue
                for nx, ny in self._neighbor_cells(x, y):
                    if self.state[ny][nx] != UNBURNED:
                        continue
                    ros = self._directional_ros(x, y, nx, ny)
                    if ros <= 0.0:
                        continue
                    distance = self.cell_size_m * math.hypot(nx - x, ny - y)
                    incoming[ny][nx] += (self.dt_min * ros) / max(1e-9, distance)
                self._attempt_spotting(x, y, pending_ignitions)

        for y in range(self.height):
            for x in range(self.width):
                if self.state[y][x] != UNBURNED:
                    continue
                self.exposure[y][x] += incoming[y][x]
                if self.exposure[y][x] >= self.ignition_threshold:
                    pending_ignitions.append((x, y))

        for x, y in pending_ignitions:
            if self.state[y][x] == UNBURNED:
                self.state[y][x] = BURNING
                self.burn_time[y][x] = 0.0
                self.exposure[y][x] = 0.0

        for y in range(self.height):
            for x in range(self.width):
                if self.state[y][x] != BURNING:
                    continue
                fuel = self.fuel_models.get(self.fuel_code[y][x], self.default_fuel)
                self.burn_time[y][x] += self.dt_min
                if self.burn_time[y][x] >= fuel.burnout_min:
                    self.state[y][x] = BURNED

        self.time_min += self.dt_min
        return self.stats()

    def run(self, steps: int) -> List[SimulationStats]:
        """Run fixed number of steps and return time series stats."""
        out: List[SimulationStats] = []
        for _ in range(steps):
            out.append(self.step())
        return out

    def stats(self) -> SimulationStats:
        unburned = burning = burned = 0
        for row in self.state:
            for cell in row:
                if cell == UNBURNED:
                    unburned += 1
                elif cell == BURNING:
                    burning += 1
                else:
                    burned += 1
        return SimulationStats(
            time_min=self.time_min,
            unburned_cells=unburned,
            burning_cells=burning,
            burned_cells=burned,
        )

    def ascii_map(self) -> str:
        """Return a text map where . = unburned, F = burning, x = burned."""
        chars = {UNBURNED: ".", BURNING: "F", BURNED: "x"}
        lines = []
        for row in self.state:
            lines.append("".join(chars[v] for v in row))
        return "\n".join(lines)


def build_default_model(width: int = 80, height: int = 60) -> WildfireSpreadModel:
    """Create a ready-to-run model configuration with representative fuels."""
    model = WildfireSpreadModel(
        width,
        height,
        cell_size_m=20.0,
        dt_min=0.5,
        wind_coeff=0.14,
        slope_coeff=4.0,
        spotting_enabled=True,
        spotting_prob=0.01,
        spotting_distance_cells=6,
        rng_seed=7,
    )
    model.set_fuel_models(
        {
            1: FuelModel(base_ros_m_min=3.5, burnout_min=18.0),  # grass-like
            2: FuelModel(base_ros_m_min=2.0, burnout_min=28.0),  # brush-like
            3: FuelModel(base_ros_m_min=1.0, burnout_min=40.0),  # timber-like
            9: FuelModel(base_ros_m_min=0.0, burnout_min=9999.0),  # non-burnable
        }
    )
    model.configure_uniform_environment(
        fuel_code=2,
        moisture=0.07,
        wind_speed_m_s=6.5,
        wind_to_dir_deg=25.0,
        slope_deg=8.0,
        uphill_dir_deg=20.0,
    )
    return model

