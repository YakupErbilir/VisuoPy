import unittest

import numpy as np

from domain.use_cases.editor_pipeline_dispatch import apply_editor_pipeline_step

class TestEditorPipelineDispatch(unittest.TestCase):
    def test_unknown_ftype_is_noop(self):
        bgr = np.zeros((8, 8, 3), dtype=np.uint8)
        bgr[2, 3] = [11, 22, 33]
        out = apply_editor_pipeline_step(bgr, "unknown_filter_xyz", {})
        self.assertIs(out, bgr)
        np.testing.assert_array_equal(out, bgr)

    def test_sf_zero_is_identity_array(self):
        bgr = np.full((4, 4, 3), 200, dtype=np.uint8)
        out = apply_editor_pipeline_step(bgr, "sf", {"val": 0.0})
        np.testing.assert_array_equal(out, bgr)

if __name__ == "__main__":
    unittest.main()
