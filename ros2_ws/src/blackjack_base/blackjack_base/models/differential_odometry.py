# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Pose and twist of a differential-drive base from its two odometers.

Not a machine: a calculation with memory. Input: the cumulative counts of the
left and right side as the base reports them (fields odl and odr of the
feedback) and the time of reception. Output: x, y in metres and heading in
radians in the frame where the base started, linear and angular speed, the
angles of the two tracks, and the growth of the pose uncertainty.

Requirements of BJ-SRS-001 met here: ODO-003 (0.01 m per count, track width
as a parameter), ODO-004 (twist from the travel over a sliding window, not
from the speed reported by the base, which has steps of 0.19 m/s), ODO-005
(pose covariance that grows with the distance), ODO-006 (a jump of a counter
is not integrated), ODO-007 (tracks as joints), ODO-014 (reset of the pose).

With a resolution of 1 cm and a track of 0.172 m, one count of difference
between the two sides is 0.058 rad (3.3 degrees): the heading moves in steps
of that size, which is why the fused odometry takes the yaw rate from the
inertial unit as well.
"""

import collections
import math
from typing import Optional

DEFAULT_PERIOD_S = 0.05  # used for the jump check when no time is given


class DifferentialOdometry:
    """Pose and twist of a differential-drive base from the counts of its two sides."""

    def __init__(
        self,
        track_width_m: float = 0.172,
        metres_per_count: float = 0.01,
        twist_window_s: float = 0.2,
        max_track_speed: float = 0.50,
        pose_covariance_per_metre_xy: float = 0.001,
        pose_covariance_per_metre_yaw: float = 0.01,
        drive_wheel_diameter_m: float = 0.080,
    ) -> None:
        self.track_width_m = track_width_m
        self.metres_per_count = metres_per_count
        self.twist_window_s = twist_window_s
        self.max_track_speed = max_track_speed
        self.pose_covariance_per_metre_xy = pose_covariance_per_metre_xy
        self.pose_covariance_per_metre_yaw = pose_covariance_per_metre_yaw
        self.drive_wheel_diameter_m = drive_wheel_diameter_m
        self.jumps = 0
        self._last: Optional[tuple] = None  # (left counts, right counts, time)
        self._left_travel_m = 0.0  # since the first line, jumps excluded
        self._right_travel_m = 0.0
        self._window: collections.deque = collections.deque()  # (time, left m, right m)
        self.reset()

    def reset(self) -> None:
        """Set the pose back to the origin; the reference of the counters is kept."""
        self.x = 0.0
        self.y = 0.0
        self.heading = 0.0
        self.distance = 0.0
        self.pose_covariance_xy = 0.0
        self.pose_covariance_yaw = 0.0
        self.linear_speed = 0.0
        self.angular_speed = 0.0

    def update(self, left_counts: float, right_counts: float, now: Optional[float] = None) -> dict:
        """Add the travel since the last call; now is the time of the line, in seconds."""
        if self._last is None:
            self._last = (left_counts, right_counts, now)
            self._remember(now)
            return self.pose()
        last_left, last_right, last_time = self._last
        elapsed = DEFAULT_PERIOD_S if now is None or last_time is None else now - last_time
        d_left = left_counts - last_left
        d_right = right_counts - last_right
        self._last = (left_counts, right_counts, now)
        allowed = 2.0 * self.max_track_speed * max(elapsed, 0.0) / self.metres_per_count + 2.0
        if abs(d_left) > allowed or abs(d_right) > allowed:
            # Not travel: a restart of the base or a corrupted line. New reference.
            self.jumps += 1
            self._window.clear()
            self._remember(now)
            self.linear_speed = 0.0
            self.angular_speed = 0.0
            return self.pose()
        left_m = d_left * self.metres_per_count
        right_m = d_right * self.metres_per_count
        self._left_travel_m += left_m
        self._right_travel_m += right_m
        centre = 0.5 * (left_m + right_m)
        turn = (right_m - left_m) / self.track_width_m
        middle = self.heading + 0.5 * turn
        self.x += centre * math.cos(middle)
        self.y += centre * math.sin(middle)
        self.heading = math.atan2(math.sin(self.heading + turn), math.cos(self.heading + turn))
        travelled = 0.5 * (abs(left_m) + abs(right_m))
        self.distance += abs(centre)
        self.pose_covariance_xy += travelled * self.pose_covariance_per_metre_xy
        self.pose_covariance_yaw += travelled * self.pose_covariance_per_metre_yaw
        self._remember(now)
        self._update_twist(now)
        return self.pose()

    def _remember(self, now: Optional[float]) -> None:
        """Store the travel at this time for the twist window."""
        if now is not None:
            self._window.append((now, self._left_travel_m, self._right_travel_m))

    def _update_twist(self, now: Optional[float]) -> None:
        """Compute the twist from the oldest sample inside the window."""
        if now is None or not self._window:
            return
        while len(self._window) > 2 and now - self._window[1][0] >= self.twist_window_s:
            self._window.popleft()
        then, left_then, right_then = self._window[0]
        elapsed = now - then
        if elapsed <= 0.0:
            return
        d_left = self._left_travel_m - left_then
        d_right = self._right_travel_m - right_then
        self.linear_speed = 0.5 * (d_left + d_right) / elapsed
        self.angular_speed = (d_right - d_left) / self.track_width_m / elapsed

    def joint_positions(self) -> tuple:
        """Return the angles of the left and right track, in radians."""
        radius = self.drive_wheel_diameter_m / 2.0
        return (self._left_travel_m / radius, self._right_travel_m / radius)

    def joint_velocities(self) -> tuple:
        """Return the angular speeds of the left and right track, in rad/s."""
        radius = self.drive_wheel_diameter_m / 2.0
        half = 0.5 * self.angular_speed * self.track_width_m
        return ((self.linear_speed - half) / radius, (self.linear_speed + half) / radius)

    def pose(self) -> dict:
        """Return x, y, heading and travelled distance."""
        return {'x': self.x, 'y': self.y, 'heading': self.heading, 'distance': self.distance}
