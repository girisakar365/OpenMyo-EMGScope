import unittest
import numpy as np
from ui.scope.ring_buffer import RingBuffer
from core.constants import ADC_VREF, ADC_MAX_VAL


class RingBufferSnapshotTest(unittest.TestCase):
    def test_time_domain_snapshot_lengths_match(self):
        buf = RingBuffer(["a"], capacity=32, fs=1000.0)
        for i in range(8):
            buf.push(timestamp_us=i * 1000, channels=[i])

        t, y = buf.time_domain_window(8, "a")

        self.assertEqual(len(t), 8)
        self.assertEqual(len(y), 8)
        self.assertEqual(t.shape, y.shape)

    def test_wraparound(self):
        # capacity is 32, push 40 samples
        buf = RingBuffer(["a"], capacity=32, fs=1000.0)
        for i in range(40):
            buf.push(timestamp_us=i * 1000, channels=[i])

        # the latest 32 samples should be from 8 to 39
        t, y = buf.time_domain_window(32, "a")
        self.assertEqual(len(y), 32)
        expected_y = [float(i) * (ADC_VREF * 1e6 / ADC_MAX_VAL) for i in range(8, 40)]
        np.testing.assert_array_almost_equal(y, expected_y)

    def test_underfilled_reads(self):
        buf = RingBuffer(["a"], capacity=32, fs=1000.0)
        for i in range(10):
            buf.push(timestamp_us=i * 1000, channels=[i])

        # Request 20 samples when only 10 are filled
        t, y = buf.time_domain_window(20, "a")
        self.assertEqual(len(y), 10)
        self.assertEqual(len(t), 10)
        expected_y = [float(i) * (ADC_VREF * 1e6 / ADC_MAX_VAL) for i in range(10)]
        np.testing.assert_array_almost_equal(y, expected_y)

    def test_coherence(self):
        buf = RingBuffer(["a"], capacity=32, fs=1000.0)
        for i in range(15):
            buf.push(timestamp_us=i * 1000, channels=[i])

        # verify latest(n, ch) and time_domain_window(n, ch)[1] return same y-values
        y_latest = buf.latest(10, "a")
        t_window, y_window = buf.time_domain_window(10, "a")
        np.testing.assert_array_almost_equal(y_latest, y_window)

    def test_missing_channel_push(self):
        # Multi-channel buffer with "a" and "b"
        buf = RingBuffer(["a", "b"], capacity=32, fs=1000.0)
        
        # Initial push: missing channel "b" should default to 0.0
        buf.push(timestamp_us=0, channels=[100])
        self.assertEqual(buf.latest_value("a"), 100 * (ADC_VREF * 1e6 / ADC_MAX_VAL))
        self.assertEqual(buf.latest_value("b"), 0.0)

        # Second push: both "a" and "b" provided
        buf.push(timestamp_us=1000, channels=[200, 300])
        self.assertEqual(buf.latest_value("a"), 200 * (ADC_VREF * 1e6 / ADC_MAX_VAL))
        self.assertEqual(buf.latest_value("b"), 300 * (ADC_VREF * 1e6 / ADC_MAX_VAL))

        # Third push: "b" missing again, should hold the last value (300 * factor)
        buf.push(timestamp_us=2000, channels=[400])
        self.assertEqual(buf.latest_value("a"), 400 * (ADC_VREF * 1e6 / ADC_MAX_VAL))
        self.assertEqual(buf.latest_value("b"), 300 * (ADC_VREF * 1e6 / ADC_MAX_VAL))

    def test_adc_conversion(self):
        buf = RingBuffer(["a"], capacity=32, fs=1000.0)
        # Push raw counts = 1000.
        # Under the signed/offset convention, values are already offset-signed in the range [-2048, 2047].
        # Pushing 1000 should convert directly without an additional offset subtraction.
        buf.push(timestamp_us=0, channels=[1000])
        
        expected_uv = 1000.0 * (ADC_VREF * 1e6 / ADC_MAX_VAL)
        self.assertAlmostEqual(buf.latest_value("a"), expected_uv)


if __name__ == "__main__":
    unittest.main()
