<?php

declare(strict_types=1);

namespace Benchgap;

/**
 * The ± shown next to every estimate: how far off the estimate is likely to be.
 *
 * "60% ± 5 pp" should mean that the real score is within 5 points of 60% about two times out of
 * three (68%, the usual reading of one standard deviation).
 *
 * Why there is a formula
 *
 * Every calibration has a leave-one-out error: hold out one model, refit the curve without it,
 * predict it, repeat for every model, and take the root mean square of the misses. The site first
 * showed that number as the ±. It is too small for an estimate, for these reasons:
 *
 *  1. The calibration with the lowest error is used, out of several curves and many source
 *     benchmarks. The lowest of many noisy numbers is partly luck.
 *  2. Many calibrations rest on a few models. Five of them can lie on a smooth curve by chance,
 *     and the error is then 0.5 pp.
 *  3. The estimate is for a new model, which may differ from those the curve was fitted on.
 *
 * scripts/model_removal_test.py measured it in January 2027. It removed 60 models, fitted everything
 * again without them and compared 1,749 estimates with the real scores. 58% of the real scores were
 * within the leave-one-out error, and 44% where the calibration had fewer than 8 models.
 *
 * The formula, in percentage points
 *
 *     shown = SCALE * sqrt(loo² + FLOOR_PP²) * (1 + FEW_MODELS / n)
 *
 *     loo   the calibration's leave-one-out error
 *     n     the models it was fitted on (measured on both benchmarks)
 *
 *  - sqrt(loo² + FLOOR_PP²) keeps some uncertainty when loo is almost zero. Next to a large loo it
 *    hardly counts.
 *  - 1 + FEW_MODELS / n widens the ± where there is little data: by 84% with 5 models, by 5% with 80.
 *  - SCALE brings the whole to 68%.
 *
 *     loo    n     shown
 *     0.5    5     2.8
 *     4     20     4.6
 *     4     80     4.0
 *     10    50     9.6     (with a large loo and many models it is slightly below loo)
 *
 * Where the three numbers come from
 *
 * They were fitted to that test, to the 68% quantile of the misses; no theory gives them. To see
 * whether they hold for other models, they were fitted on two thirds of the 60 and tried on the
 * remaining third, three times over. 68% of the real scores were within the result, and 66% where
 * the calibration had fewer than 8 models. After a large change of the data or of the fitting, run
 * the test again: within_stated_error should be near 0.68.
 *
 * What it leaves alone
 *
 *  - The estimates, and the choice of calibration.
 *  - The confidence level. It goes by the leave-one-out error itself and has its own warnings for
 *    few models and extrapolation (Snapshot::reliability()).
 *  - The rare big miss, which it cannot foresee. Twice the ± covers 89% of the real scores; with a
 *    normal distribution it would be 95%.
 *
 * src/benchgap/stated_error.py is the same formula for the removal test; tests/test_web.py compares
 * the two.
 */
final class StatedError
{
    public const SCALE = 0.87;
    public const FLOOR_PP = 1.7;
    public const FEW_MODELS = 4.2;

    /**
     * The error to show, from a calibration's leave-one-out error and the number of models it was
     * fitted on. Both errors are fractions (0.04 is 4 pp), as scores are; no error in, none out.
     */
    public static function of(?float $loo, int $n): ?float
    {
        if ($loo === null) {
            return null;
        }
        $withFloor = sqrt($loo ** 2 + (self::FLOOR_PP / 100) ** 2);
        $fewModels = 1 + self::FEW_MODELS / max(1, $n);
        return self::SCALE * $withFloor * $fewModels;
    }
}
