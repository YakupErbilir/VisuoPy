import unittest

class TestGcPolicy(unittest.TestCase):
    def test_batch_interval_is_positive(self):
        from workers.gc_policy import GC_BATCH_INTERVAL

        self.assertGreater(GC_BATCH_INTERVAL, 0)

if __name__ == "__main__":
    unittest.main()
