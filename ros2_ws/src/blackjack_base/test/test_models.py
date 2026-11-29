# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""Tests of the models: conversion, limits of the commands, odometry, gyroscope offset."""

import math

import pytest

from blackjack_base.models.accel_level import AccelLevel
from blackjack_base.models.command_limits import command_is_valid
from blackjack_base.models.command_limits import HARD_LIMITS
from blackjack_base.models.command_limits import scale_command
from blackjack_base.models.command_limits import SpeedLimits
from blackjack_base.models.command_limits import validate_limits
from blackjack_base.models.conversion import convert_feedback
from blackjack_base.models.conversion import FeedbackScales
from blackjack_base.models.differential_odometry import DifferentialOdometry
from blackjack_base.models.gyro_offset import GyroOffset

REAL_LINE = {
    'T': 1001, 'L': 0, 'R': 0, 'ax': 170, 'ay': -50, 'az': 8464, 'gx': 11, 'gy': 9, 'gz': 6,
    'mx': -30, 'my': -317, 'mz': 220, 'odl': 2853, 'odr': 2919, 'v': 1228,
}  # fmt: skip


# ---------------------------------------------------------------- conversion


@pytest.mark.req('BJ-SRS-ODO-003', 'BJ-SRS-ODO-008', 'BJ-SRS-ODO-009', 'BJ-SRS-ODO-015')
def test_a_real_feedback_line_is_converted_with_the_factors_of_the_interface_document() -> None:
    """Counts become metres, m/s^2, rad/s, tesla and volts (BJ-ICD-001 chapter 4.2)."""
    feedback = convert_feedback(REAL_LINE, FeedbackScales())
    assert feedback is not None
    assert feedback.left_counts == 2853 and feedback.right_counts == 2919
    assert feedback.left_travel_m == pytest.approx(28.53)
    assert feedback.right_travel_m == pytest.approx(29.19)
    assert feedback.acceleration[2] == pytest.approx(8464 * 9.80665 / 8192)
    assert feedback.angular_rate[0] == pytest.approx(11 * math.pi / (16.4 * 180))
    assert feedback.magnetic_field[1] == pytest.approx(-317 * 0.15e-6)
    assert feedback.voltage == pytest.approx(12.28)


@pytest.mark.req('BJ-SRS-LNK-011')
@pytest.mark.parametrize('field', ['L', 'R', 'ax', 'gz', 'mx', 'odl', 'odr', 'v'])
def test_a_line_without_a_required_field_is_not_converted(field: str) -> None:
    """A feedback line that lacks a field gives nothing."""
    line = dict(REAL_LINE)
    del line[field]
    assert convert_feedback(line, FeedbackScales()) is None


@pytest.mark.req('BJ-SRS-LNK-011')
@pytest.mark.parametrize('value', ['12', None, True, [1], float('nan'), float('inf')])
def test_a_field_of_another_type_is_not_converted(value: object) -> None:
    """A field that is not a finite number gives nothing."""
    assert convert_feedback(dict(REAL_LINE, odl=value), FeedbackScales()) is None


# -------------------------------------------------------------------- limits


@pytest.mark.req('BJ-SRS-DRV-004')
@pytest.mark.parametrize(
    'values',
    [
        (float('nan'), 0, 0, 0, 0, 0),
        (0, 0, 0, 0, 0, float('inf')),
        (0.1, 0.1, 0, 0, 0, 0),
        (0.1, 0, 0.1, 0, 0, 0),
        (0.1, 0, 0, 0.1, 0, 0),
        (0.1, 0, 0, 0, 0.1, 0),
    ],
)
def test_a_command_not_finite_or_out_of_the_plane_is_refused(values: tuple) -> None:
    """Only linear x and angular z may be different from zero, and finite."""
    assert command_is_valid(*values) is False


@pytest.mark.req('BJ-SRS-DRV-004')
def test_a_command_in_the_plane_is_accepted() -> None:
    """Linear x and angular z, finite, are accepted."""
    assert command_is_valid(0.3, 0.0, 0.0, 0.0, 0.0, -1.0) is True


@pytest.mark.req('BJ-SRS-DRV-003')
@pytest.mark.parametrize(
    'linear, angular',
    [(0.2, 0.5), (1.0, 0.0), (0.0, 5.0), (0.5, 2.0), (-0.9, 3.0), (0.5, -2.0), (0.0, 0.0)],
)
def test_a_command_is_scaled_by_one_factor_inside_the_three_limits(
    linear: float, angular: float
) -> None:
    """Body and track limits hold, and the ratio of the two speeds is kept."""
    limits = SpeedLimits()
    scaled_linear, scaled_angular = scale_command(linear, angular, limits)
    assert abs(scaled_linear) <= limits.max_linear + 1e-12
    assert abs(scaled_angular) <= limits.max_angular + 1e-12
    track = abs(scaled_linear) + abs(scaled_angular) * limits.track_width / 2.0
    assert track <= limits.max_track + 1e-12
    assert scaled_linear * angular == pytest.approx(scaled_angular * linear)
    assert scaled_linear * linear >= 0 and scaled_angular * angular >= 0


@pytest.mark.req('BJ-SRS-DRV-003')
def test_a_command_inside_the_limits_is_not_changed() -> None:
    """Nothing is scaled when nothing is exceeded."""
    assert scale_command(0.2, 0.5, SpeedLimits()) == (0.2, 0.5)


@pytest.mark.req('BJ-SRS-DRV-012')
def test_limits_above_the_hard_limits_or_not_positive_are_refused() -> None:
    """Configuration limits are checked against the hard limits."""
    assert validate_limits(SpeedLimits()) is None
    assert validate_limits(HARD_LIMITS) is None
    assert validate_limits(SpeedLimits(max_linear=0.51)) is not None
    assert validate_limits(SpeedLimits(max_angular=5.9)) is not None
    assert validate_limits(SpeedLimits(max_track=0.6)) is not None
    assert validate_limits(SpeedLimits(max_linear=0.0)) is not None
    assert validate_limits(SpeedLimits(track_width=-0.1)) is not None


# ------------------------------------------------------------------ odometry


def drive(
    odometry: DifferentialOdometry, steps: list, period: float = 0.05, start: float = 0.0
) -> None:
    """Feed the odometry with (left counts, right counts) every period, from time start."""
    for index, (left, right) in enumerate(steps):
        odometry.update(left, right, start + index * period)


@pytest.mark.req('BJ-SRS-ODO-002', 'BJ-SRS-ODO-003')
def test_straight_travel_is_one_centimetre_per_count() -> None:
    """Equal counts on the two sides move the rover straight along x."""
    odometry = DifferentialOdometry()
    drive(odometry, [(1000 + n, 2000 + n) for n in range(0, 101)])
    assert odometry.x == pytest.approx(1.00)
    assert odometry.y == pytest.approx(0.0, abs=1e-9)
    assert odometry.heading == pytest.approx(0.0, abs=1e-9)
    assert odometry.distance == pytest.approx(1.00)


@pytest.mark.req('BJ-SRS-ODO-002', 'BJ-SRS-ODO-003')
def test_a_turn_in_place_uses_the_track_width() -> None:
    """Opposite counts turn the rover by the difference over the track width."""
    odometry = DifferentialOdometry(track_width_m=0.172)
    drive(odometry, [(-n, n) for n in range(0, 11)])
    assert odometry.x == pytest.approx(0.0, abs=1e-9)
    assert odometry.heading == pytest.approx(0.20 / 0.172)


@pytest.mark.req('BJ-SRS-ODO-004')
def test_the_twist_comes_from_the_travel_over_the_window() -> None:
    """One count every 50 ms on both sides is 0.20 m/s, whatever the base reports."""
    odometry = DifferentialOdometry(twist_window_s=0.2)
    drive(odometry, [(n, n) for n in range(0, 20)])
    assert odometry.linear_speed == pytest.approx(0.20)
    assert odometry.angular_speed == pytest.approx(0.0, abs=1e-9)
    drive(odometry, [(19, 19)] * 10, period=0.05, start=1.0)
    assert odometry.linear_speed == pytest.approx(0.0, abs=1e-9)


@pytest.mark.req('BJ-SRS-ODO-006')
def test_a_jump_of_an_odometer_is_not_integrated() -> None:
    """A change larger than the limit allows is counted and becomes the reference."""
    odometry = DifferentialOdometry(max_track_speed=0.5)
    odometry.update(100, 100, 0.00)
    odometry.update(101, 101, 0.05)
    odometry.update(0, 0, 0.10)  # the base restarted: counters back to zero
    assert odometry.jumps == 1
    assert odometry.x == pytest.approx(0.01)
    odometry.update(1, 1, 0.15)
    assert odometry.x == pytest.approx(0.02)


@pytest.mark.req('BJ-SRS-ODO-006')
def test_travel_after_lost_lines_is_integrated() -> None:
    """After 0.9 s without lines, the travel at the speed limit is legitimate."""
    odometry = DifferentialOdometry(max_track_speed=0.5)
    odometry.update(0, 0, 0.0)
    odometry.update(45, 45, 0.9)
    assert odometry.jumps == 0
    assert odometry.x == pytest.approx(0.45)


@pytest.mark.req('BJ-SRS-ODO-005')
def test_the_pose_covariance_grows_with_the_distance() -> None:
    """Uncertainty of the integrated pose grows by the parameter per metre."""
    odometry = DifferentialOdometry(pose_covariance_per_metre_xy=0.001)
    assert odometry.pose_covariance_xy == 0.0
    drive(odometry, [(n, n) for n in range(0, 201)])
    assert odometry.pose_covariance_xy == pytest.approx(0.002)
    assert odometry.pose_covariance_yaw > 0.0


@pytest.mark.req('BJ-SRS-ODO-007')
def test_the_tracks_are_reported_as_joint_angles() -> None:
    """Travel over the radius of the drive wheel gives the joint position."""
    odometry = DifferentialOdometry(drive_wheel_diameter_m=0.080)
    drive(odometry, [(0, 0), (4, 2)])
    left, right = odometry.joint_positions()
    assert left == pytest.approx(0.04 / 0.040)
    assert right == pytest.approx(0.02 / 0.040)


@pytest.mark.req('BJ-SRS-ODO-014')
def test_reset_sets_the_pose_to_the_origin_and_keeps_the_reference() -> None:
    """After a reset the next travel starts from zero, with no jump."""
    odometry = DifferentialOdometry()
    drive(odometry, [(0, 0), (2, 2)])
    odometry.reset()
    assert (odometry.x, odometry.y, odometry.heading, odometry.distance) == (0.0, 0.0, 0.0, 0.0)
    odometry.update(3, 3, 0.10)
    assert odometry.x == pytest.approx(0.01) and odometry.jumps == 0


# ------------------------------------------------------ recorded real base


def replay(lines: list) -> tuple:
    """Run the feedback lines of a recording through conversion and odometry."""
    odometry = DifferentialOdometry()
    speeds = []
    for direction, seconds, line in lines:
        if direction == 'RX' and line and line.get('T') == 1001:
            feedback = convert_feedback(line, FeedbackScales())
            assert feedback is not None
            odometry.update(feedback.left_counts, feedback.right_counts, seconds)
            speeds.append(odometry.linear_speed)
    return odometry, speeds


@pytest.mark.req('BJ-SRS-ODO-003', 'BJ-SRS-ODO-004', 'BJ-SRS-ODO-006', 'BJ-SRS-LNK-011')
def test_recorded_forward_and_backward_run_of_the_real_base(vector) -> None:  # noqa: ANN001
    """0.2 m/s forward 5 s then backward 5 s: about 1 m each way, no jump, speed near 0.2."""
    odometry, speeds = replay(vector('forward_backward'))
    assert odometry.jumps == 0
    assert 1.6 < odometry.distance < 2.4
    assert abs(odometry.x) < 0.15
    assert 0.15 < max(speeds) < 0.30 and -0.30 < min(speeds) < -0.15


@pytest.mark.req('BJ-SRS-ODO-003', 'BJ-SRS-ODO-006')
def test_recorded_rest_of_the_real_base_gives_no_motion(vector) -> None:  # noqa: ANN001
    """At rest the pose does not move and every line converts."""
    odometry, speeds = replay(vector('rest_and_queries'))
    assert odometry.distance == 0.0 and odometry.jumps == 0
    assert max(abs(s) for s in speeds) == 0.0


@pytest.mark.req('BJ-SRS-ODO-007')
def test_the_track_speeds_follow_the_twist() -> None:
    """Straight travel at 0.20 m/s turns both tracks at 0.20 over the wheel radius."""
    odometry = DifferentialOdometry(drive_wheel_diameter_m=0.080)
    drive(odometry, [(n, n) for n in range(0, 20)])
    left, right = odometry.joint_velocities()
    assert left == pytest.approx(0.20 / 0.040)
    assert right == pytest.approx(0.20 / 0.040)


@pytest.mark.req('BJ-SRS-ODO-003')
def test_the_pose_is_integrated_without_a_time() -> None:
    """Without the time of the line the pose is integrated and the twist stays at zero."""
    odometry = DifferentialOdometry()
    odometry.update(10, 10)
    pose = odometry.update(15, 15)
    assert pose['x'] == pytest.approx(0.05)
    assert odometry.linear_speed == 0.0


@pytest.mark.req('BJ-SRS-ODO-004')
def test_two_lines_with_the_same_time_keep_the_last_twist() -> None:
    """A line that carries the time of the one before does not divide by zero."""
    odometry = DifferentialOdometry()
    odometry.update(0, 0, 0.0)
    odometry.update(1, 1, 0.05)
    speed = odometry.linear_speed
    odometry._window.clear()
    odometry._window.append((0.05, odometry._left_travel_m, odometry._right_travel_m))
    odometry.update(1, 1, 0.05)
    assert odometry.linear_speed == speed


# ------------------------------------------------------------- gyroscope offset

REST_RATE = (0.0135, 0.0131, 0.0058)  # rad/s, bench record of 2026-11-28


def _feed(model: GyroOffset, start: float, seconds: float, rate: tuple, at_rest: bool) -> tuple:
    """Feed the model at 20 Hz for a time and return the last corrected rate."""
    corrected = rate
    steps = round(seconds * 20)
    for step in range(steps + 1):
        corrected = model.update(start + step * 0.05, rate, at_rest)
    return corrected


@pytest.mark.req('BJ-SRS-ODO-018')
def test_the_rate_is_published_as_read_until_a_window_at_rest_is_complete() -> None:
    """Before the first accepted window nothing is subtracted."""
    model = GyroOffset()
    assert model.update(0.0, REST_RATE, True) == REST_RATE
    assert _feed(model, 0.05, 2.0, REST_RATE, True) == REST_RATE
    assert model.offset == (0.0, 0.0, 0.0) and model.accepted == 0
    assert model.take_change() is None


@pytest.mark.req('BJ-SRS-ODO-018', 'BJ-SRS-ODO-019')
def test_the_offset_measured_at_rest_is_removed_from_the_rate() -> None:
    """After 0.5 s of settling and a window of 2.0 s the mean at rest is subtracted."""
    model = GyroOffset()
    corrected = _feed(model, 0.0, 3.0, REST_RATE, True)
    assert model.accepted == 1
    assert model.offset == pytest.approx(REST_RATE)
    assert corrected == pytest.approx((0.0, 0.0, 0.0), abs=1e-12)
    # 60 s at rest: the yaw rate left would turn the heading by far less than 1 degree
    assert abs(corrected[2]) * 60.0 < math.radians(1.0)


@pytest.mark.req('BJ-SRS-ODO-018')
def test_the_last_estimate_is_kept_while_the_rover_moves() -> None:
    """In motion no window is collected and the last accepted offset still applies."""
    model = GyroOffset()
    _feed(model, 0.0, 3.0, REST_RATE, True)
    turning = (REST_RATE[0], REST_RATE[1], REST_RATE[2] + 0.5)
    corrected = _feed(model, 3.05, 5.0, turning, False)
    assert model.accepted == 1
    assert corrected[2] == pytest.approx(0.5)


@pytest.mark.req('BJ-SRS-ODO-018')
def test_the_settling_time_starts_again_after_every_motion() -> None:
    """Readings of the first 0.5 s at rest are not part of a window."""
    model = GyroOffset()
    _feed(model, 0.0, 1.0, REST_RATE, True)
    model.update(1.05, REST_RATE, False)
    _feed(model, 1.10, 2.3, REST_RATE, True)
    assert model.accepted == 0
    _feed(model, 3.45, 0.3, REST_RATE, True)
    assert model.accepted == 1


@pytest.mark.req('BJ-SRS-ODO-018')
def test_a_window_in_which_the_rover_is_turned_by_hand_is_not_accepted() -> None:
    """Readings that spread more than 0.20 rad/s on an axis are not an offset."""
    model = GyroOffset()
    for step in range(80):
        rate = (0.0, 0.0, 0.3 if step % 2 else 0.0)
        model.update(step * 0.05, rate, True)
    assert model.accepted == 0 and model.rejected >= 1
    assert model.offset == (0.0, 0.0, 0.0)


@pytest.mark.req('BJ-SRS-ODO-018')
def test_a_steady_rate_too_large_to_be_an_offset_is_not_accepted() -> None:
    """A mean beyond 0.05 rad/s is a rotation, for example on a turntable, not an offset."""
    model = GyroOffset()
    corrected = _feed(model, 0.0, 6.0, (0.0, 0.0, 0.08), True)
    assert model.accepted == 0 and model.rejected >= 2
    assert corrected == (0.0, 0.0, 0.08)


@pytest.mark.req('BJ-SRS-ODO-018')
def test_the_estimate_follows_a_slow_change_of_the_offset() -> None:
    """Each accepted window moves the estimate by a fifth; a change worth a log line is told."""
    model = GyroOffset()
    _feed(model, 0.0, 3.0, REST_RATE, True)
    assert model.take_change() == pytest.approx(REST_RATE)
    assert model.take_change() is None
    warmer = (REST_RATE[0], REST_RATE[1], REST_RATE[2] + 0.004)
    _feed(model, 3.05, 2.2, warmer, True)
    assert model.accepted == 2
    # one fifth of the way to the mean of the window, never the whole step
    assert REST_RATE[2] < model.offset[2] <= REST_RATE[2] + 0.004 / 5.0 + 1e-12
    assert model.take_change() is None  # below 0.005 rad/s: not worth a line
    much_warmer = (REST_RATE[0], REST_RATE[1], REST_RATE[2] + 0.04)
    _feed(model, 5.30, 6.5, much_warmer, True)
    assert model.accepted >= 4
    assert model.offset[2] > REST_RATE[2] + 0.005
    assert model.take_change() == pytest.approx(model.offset)


@pytest.mark.req('BJ-SRS-ODO-018')
def test_the_estimation_can_be_switched_off_and_its_values_are_checked() -> None:
    """With the parameter off the rate passes untouched; wrong values are refused at once."""
    model = GyroOffset(enabled=False)
    assert _feed(model, 0.0, 5.0, REST_RATE, True) == REST_RATE
    assert model.accepted == 0
    for wrong in ({'window_s': 0.0}, {'settle_s': -0.1}, {'spread': 0.0}, {'limit': 0.0}):
        with pytest.raises(ValueError):
            GyroOffset(**wrong)


def _noisy(step: int) -> tuple:
    """Return a reading at rest with the noise seen on the bench, largest on x."""
    wave = (step % 5 - 2) / 2.0  # -1 to 1
    return (REST_RATE[0] + 0.08 * wave, REST_RATE[1] + 0.006 * wave, REST_RATE[2] + 0.005 * wave)


@pytest.mark.req('BJ-SRS-ODO-020')
def test_at_rest_the_noise_of_the_gyroscope_is_published_as_zero() -> None:
    """After an accepted window, readings inside the band of that window become zero."""
    model = GyroOffset()
    step = 0
    while True:
        corrected = model.update(step * 0.05, _noisy(step), True)
        step += 1
        if model.accepted:
            break
        assert corrected == _noisy(step - 1)  # no estimate yet: published as read
    for later in range(step, step + 30):
        assert model.update(later * 0.05, _noisy(later), True) == (0.0, 0.0, 0.0)


@pytest.mark.req('BJ-SRS-ODO-020')
def test_a_rover_moved_by_hand_at_rest_is_published_as_read() -> None:
    """A rate beyond the band on an axis is a real motion: that axis is not forced to zero."""
    model = GyroOffset()
    step = 0
    while model.accepted == 0:
        model.update(step * 0.05, _noisy(step), True)
        step += 1
    turned = (REST_RATE[0], REST_RATE[1], REST_RATE[2] + 0.1)
    corrected = model.update(step * 0.05, turned, True)
    assert corrected[2] == pytest.approx(0.1, abs=0.002)
    assert corrected[0] == 0.0 and corrected[1] == 0.0


@pytest.mark.req('BJ-SRS-ODO-020')
def test_in_motion_nothing_is_forced_to_zero() -> None:
    """The band applies at rest only: while the rover is commanded every reading passes."""
    model = GyroOffset()
    step = 0
    while model.accepted == 0:
        model.update(step * 0.05, _noisy(step), True)
        step += 1
    corrected = model.update(step * 0.05, _noisy(step), False)
    assert corrected != (0.0, 0.0, 0.0)
    assert corrected[2] == pytest.approx(_noisy(step)[2] - model.offset[2])


# ---------------------------------------------------------- accelerometer level

REST_ACCEL = (-0.108, -0.112, 10.170)  # m/s^2, bench record of 2026-11-28


def _level(
    model: AccelLevel, start: float, seconds: float, reading: tuple, at_rest: bool
) -> tuple:
    """Feed the model at 20 Hz for a time and return the last reading referred to level."""
    referred = reading
    for step in range(round(seconds * 20) + 1):
        referred = model.update(start + step * 0.05, reading, at_rest)
    return referred


@pytest.mark.req('BJ-SRS-ODO-021')
def test_the_level_reference_is_taken_from_the_first_window_at_rest() -> None:
    """After it, x and y read zero at rest and z reads standard gravity."""
    model = AccelLevel()
    assert model.update(0.0, REST_ACCEL, True) == REST_ACCEL
    referred = _level(model, 0.05, 3.0, REST_ACCEL, True)
    assert model.taken == 1 and not model.wanted
    assert referred == pytest.approx((0.0, 0.0, 9.80665), abs=1e-9)
    assert 'level reference taken' in (model.take_news() or '')
    assert model.take_news() is None


@pytest.mark.req('BJ-SRS-ODO-021')
def test_the_reference_is_not_renewed_by_itself_at_a_later_stop() -> None:
    """A rover that stops on a slope keeps showing the slope."""
    model = AccelLevel()
    _level(model, 0.0, 3.0, REST_ACCEL, True)
    model.update(3.05, REST_ACCEL, False)
    slope = (REST_ACCEL[0] + 1.0, REST_ACCEL[1], REST_ACCEL[2])
    referred = _level(model, 3.10, 5.0, slope, True)
    assert model.taken == 1
    assert referred[0] == pytest.approx(1.0)


@pytest.mark.req('BJ-SRS-ODO-021')
def test_a_new_reference_is_taken_when_it_is_asked() -> None:
    """The request of the operator arms one more window at rest."""
    model = AccelLevel(at_start=False)
    assert _level(model, 0.0, 3.0, REST_ACCEL, True) == REST_ACCEL
    assert model.taken == 0
    model.request()
    referred = _level(model, 3.05, 3.0, REST_ACCEL, True)
    assert model.taken == 1
    assert referred == pytest.approx((0.0, 0.0, 9.80665), abs=1e-9)


@pytest.mark.req('BJ-SRS-ODO-021')
def test_a_window_on_its_side_or_shaken_is_refused_and_the_next_is_awaited() -> None:
    """A mean of z far from gravity, or readings that spread, give no reference."""
    model = AccelLevel()
    _level(model, 0.0, 3.0, (9.0, 0.0, 3.0), True)
    assert model.taken == 0 and model.refused == 1 and model.wanted
    assert 'z too far from gravity' in (model.take_news() or '')
    for step in range(60):
        model.update(3.05 + step * 0.05, (0.9 if step % 2 else 0.0, 0.0, 9.8), True)
    assert model.taken == 0 and model.refused >= 2
    assert 'readings not steady' in (model.take_news() or '')
    model.update(6.10, REST_ACCEL, False)  # a motion: the settling time starts again
    _level(model, 6.15, 3.0, REST_ACCEL, True)
    assert model.taken == 1


@pytest.mark.req('BJ-SRS-ODO-021')
def test_the_values_of_the_level_reference_are_checked() -> None:
    """Wrong values are refused at once."""
    for wrong in ({'window_s': 0.0}, {'settle_s': -0.1}, {'spread': 0.0}):
        with pytest.raises(ValueError):
            AccelLevel(**wrong)
