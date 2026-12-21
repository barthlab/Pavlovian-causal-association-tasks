"""Active-low IR beam detection for Raspberry Pi behavioral monitoring."""

import time
import RPi.GPIO as GPIO

import Config
from utils.PinManager import Pin
from utils.Utils import GetTime
from os import path
from utils.Logger import CSVFile
from copy import deepcopy
from typing import List


class BeamBreakDetector:
    """Record beam breaks and wait for breaks or continuous beam clearance.

    HIGH indicates a clear beam; LOW indicates a broken beam.
    History stores single-item lists of monotonic timestamps in milliseconds.
    """

    def __init__(self, beampin: int, exp_name: str):
        """Configure the input pin with a pull-up and detection on both edges.

        Args:
            beampin: GPIO pin number connected to the beam sensor.
        """
        self.beampin = Pin(
            beampin, GPIO.IN,
            pull_up_down=GPIO.PUD_UP
        )

        self.history = []
        self._break_started_ms = None
        self.writer = CSVFile(path.join(Config.SAVE_DIR, f"BEAM_{exp_name}.csv"), ["time", ])

        self.beampin.add_event_detect(GPIO.BOTH, callback=self.register_history)
        self.register_history(beampin)

    def register_history(self, channel):
        """Record the start of a completed break if it exceeded the debounce interval."""
        now_ms = GetTime()
        current_state = self.beampin.get_input()
        # print(f"Current state: {current_state}, Break started: {self._break_started_ms} , Now: {now_ms}")
        if current_state == GPIO.LOW and self._break_started_ms is None:
            self.history.append([now_ms])
            self._break_started_ms = now_ms
        elif current_state == GPIO.HIGH:
            self._break_started_ms = None
        # if self._break_started_ms is None: 
        #     if current_state == GPIO.LOW:
        #         self._break_started_ms = now_ms

        # elif self._break_started_ms is not None:
        #     if now_ms > self._break_started_ms + Config.BEAM_BREAK_DEBOUNCE_DT * 1000:
        #         self.history.append([self._break_started_ms])
        #     self._break_started_ms = None


    def wait_for_break(self) -> float:
        """Return immediately if LOW, otherwise wait for a completed valid break.

        Returns:
            Approximate seconds waited, accumulated from polling intervals.
        """        
        assert self.beampin is not None, "Beam pin not initialized"
        start_history_len = len(self.history)
        current_state = self.beampin.get_input()
        if current_state == GPIO.LOW:
            return 0
        waiting_duration = 0
        last_warning_time = GetTime() / 1000

        while len(self.history) == start_history_len:
            time.sleep(Config.RESPONSE_WINDOW_CHECKING_DT)
            waiting_duration += Config.RESPONSE_WINDOW_CHECKING_DT
            
            now_time = GetTime() / 1000
            if now_time - last_warning_time >= Config.FOREVER_LOOP_WARNING_DT:
                print("\nWaiting for beam break")
                last_warning_time = now_time

        return waiting_duration

    def timeout(self, duration: float) -> float:
        """Wait until the beam stays HIGH for the requested duration.

        A new history event or sampled LOW resets the timer.
        Warn periodically while LOW.

        Args:
            duration: Required continuous HIGH time in seconds.

        Returns:
            Total seconds waited, including interruptions by LOW readings.
        """
        assert self.beampin is not None, "Beam pin not initialized"
        start_history_len = len(self.history)
        start_time = GetTime() / 1000
        last_warning_time = start_time
        high_since = None

        while True:
            now_history_len = len(self.history)
            current_state = self.beampin.get_input()
            now_time = GetTime() / 1000

            if now_history_len != start_history_len:
                high_since = None
                start_history_len = now_history_len

            if current_state == GPIO.HIGH:
                if high_since is None:
                    high_since = now_time
                if now_time - high_since >= duration and len(self.history) == start_history_len:
                    return now_time - start_time
            else:
                high_since = None
                if now_time - last_warning_time >= Config.FOREVER_LOOP_WARNING_DT:
                    print("\nWarning: Stuck in timeout loop")
                    last_warning_time = now_time

            time.sleep(Config.RESPONSE_WINDOW_CHECKING_DT)
    
    def archive(self):
        """Write accumulated beam break data to CSV file and clear history buffer."""
        tmp_snapshot = deepcopy(self.history)
        self.writer.addrows(tmp_snapshot)
        del self.history[:len(tmp_snapshot)]


def GetBeamDetector(exp_name: str) -> BeamBreakDetector:
    return BeamBreakDetector(beampin=Config.BEAM_BREAK_PIN, exp_name=exp_name)