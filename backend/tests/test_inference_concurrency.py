from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend.app import model_service
from backend.app.schemas import PredictorInput


class InferenceConcurrencyTest(unittest.TestCase):
    def test_concurrent_requests_only_start_one_r_worker_and_release_on_failure(self):
        start = Barrier(2)
        guard = Lock()
        active = 0
        peak = 0

        def fake_worker(*args, **kwargs):
            nonlocal active, peak
            with guard:
                active += 1
                peak = max(peak, active)
            time.sleep(0.05)
            with guard:
                active -= 1
            return SimpleNamespace(returncode=2)

        def request():
            start.wait(timeout=5)
            profile = PredictorInput(age_years=58, sex_male=1, sbp_mmhg=132, dbp_mmhg=82,
                                     bmi_kg_m2=27.4, current_smoker=0, bp_medication=0)
            with self.assertRaises(model_service.ModelUnavailable):
                model_service.predict_cif(profile)

        with patch.object(model_service, 'artifact_status', return_value={'available': True}), \
             patch.object(model_service.subprocess, 'run', side_effect=fake_worker):
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(request) for _ in range(2)]
                for future in futures:
                    future.result(timeout=10)
        self.assertEqual(peak, 1)
        self.assertEqual(active, 0)
