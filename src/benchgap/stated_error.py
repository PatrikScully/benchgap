"""The ± the site shows next to an estimate, for scripts/model_removal_test.py.

The same as web/src/StatedError.php, which explains why the formula exists, what each part does and
where its numbers come from. tests/test_web.py checks that the two agree.
"""
from __future__ import annotations

import math


class StatedError:
    SCALE = 0.87
    FLOOR_PP = 1.7
    FEW_MODELS = 4.2

    @classmethod
    def of(cls, loo: float, n: int) -> float:
        """From a calibration's leave-one-out error (a fraction) and the models it was fitted on."""
        return cls.SCALE * math.sqrt(loo ** 2 + (cls.FLOOR_PP / 100) ** 2) * (1 + cls.FEW_MODELS / max(1, n))
