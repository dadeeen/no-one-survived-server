from __future__ import annotations

import unittest
from dataclasses import replace
from pathlib import Path

from game_supervisor.game import PlayerSample
from game_supervisor.idle import IdleTracker
from game_supervisor.settings import SupervisorSettings


class IdleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = SupervisorSettings(
            state_file=Path("/run/test/state.json"),
            control_socket=Path("/run/test/control.sock"),
            maintenance_lock=Path("/run/test/lock"),
            idle_timeout_seconds=10,
            idle_check_interval_seconds=5,
            idle_min_successful_queries=3,
            min_uptime_seconds=0,
        )

    def test_only_consecutive_empty_observations_allow_sleep(self) -> None:
        for interruption in (None, 1, -1, False, 0.0, "0"):
            with self.subTest(interruption=interruption):
                idle = IdleTracker(self.settings, started=0)
                for now, count in enumerate([0, 0, interruption, 0, 0]):
                    self.assertFalse(idle.observe(PlayerSample(count), 5 * now))
                self.assertTrue(idle.observe(PlayerSample(0), 25))

    def test_gap_or_clock_rollback_starts_a_fresh_idle_period(self) -> None:
        for jump in (1, 16):
            idle = IdleTracker(self.settings, started=0)
            for now in (0, 5, jump, jump + 5):
                self.assertFalse(idle.observe(PlayerSample(0), now))
            self.assertTrue(idle.observe(PlayerSample(0), jump + 10))

    def test_minimum_uptime_and_disable_apply_to_confirmed_and_estimated_counts(
        self,
    ) -> None:
        for estimated in (False, True):
            for enabled in (False, True):
                settings = replace(
                    self.settings, min_uptime_seconds=15, auto_sleep_enabled=enabled
                )
                idle = IdleTracker(settings, started=30)
                sample = PlayerSample(0, estimated=estimated)
                for now in (30, 35, 40):
                    self.assertFalse(idle.observe(sample, now))
                self.assertEqual(idle.observe(sample, 45), enabled)

    def test_an_estimate_does_not_count_as_a_confirmed_sample(self) -> None:
        idle = IdleTracker(self.settings, started=0)
        self.assertFalse(idle.observe(PlayerSample(0, estimated=True), 0))
        self.assertFalse(idle.observe(PlayerSample(0), 5))
        self.assertFalse(idle.observe(PlayerSample(0), 10))
        self.assertTrue(idle.observe(PlayerSample(0), 15))
