"""Motor de análisis estadístico A/B para campañas de banca digital.

Incluye:
1. Calculadora de tamaño de muestra y potencia estadística (diseño pre-experimento).
2. Verificación de Sample Ratio Mismatch (SRM) mediante Chi-cuadrado de bondad de ajuste.
3. Pruebas para métrica primaria binaria: Z-test de dos proporciones, Chi-cuadrado de
   contingencia e intervalos de confianza al 95% para lift absoluto y relativo.
4. Pruebas para métrica secundaria asimétrica (monto en COP): t-test de Welch y
   prueba no paramétrica Mann-Whitney U.
5. Evaluación de métrica guardrail (opt-out / desinstalación).
6. Análisis de subgrupos (canal y grupo de edad) con corrección de Bonferroni.
7. Recomendación ejecutiva de lanzamiento (LANZAR / ITERAR / NO LANZAR) con impacto
   financiero anual proyectado en COP.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from src.generate_data import VARIANT_CONTROL, VARIANT_TREATMENT

# Parámetros de diseño experimental y negocio (Banco Caribe Digital)
DEFAULT_ALPHA = 0.05
DEFAULT_POWER = 0.80
PLANNED_BASELINE_RATE = 0.082
PLANNED_MDE_ABS = 0.011  # +1.1 puntos porcentuales (~13.4% lift relativo)
SRM_ALPHA = 0.01
GUARDRAIL_MAX_ABS_INCREASE = 0.0025  # +0.25 pp de tolerancia máxima en opt-out

# Supuestos financieros conservadores para impacto anualizado
ANNUAL_ELIGIBLE_USERS = 300_000
ACTIVE_MONTHS_EQUIVALENT = 10.0  # Equivalente anual ajustado por decaimiento de actividad
BANK_MARGIN_RATE = 0.025  # 2.5% de margen neto (interchange + spread + cross-sell)
CASHBACK_COST_COP = 10_000.0  # Incentivo por usuario convertido en Variante B


def calculate_sample_size(
    baseline_rate: float,
    mde_abs: float,
    alpha: float = DEFAULT_ALPHA,
    power: float = DEFAULT_POWER,
) -> int:
    """Calcula el tamaño mínimo de muestra por grupo para una prueba de dos proporciones.

    Utiliza la aproximación normal bilateral (scipy.stats.norm) con varianza combinada
    bajo H0 y varianzas separadas bajo H1.

    Args:
        baseline_rate: Tasa de conversión esperada en el grupo control (0 < p1 < 1).
        mde_abs: Efecto mínimo detectable absoluto (ej. 0.011 para +1.1 pp).
        alpha: Nivel de significancia bilateral (probabilidad de error Tipo I).
        power: Potencia estadística deseada (1 - beta, evita error Tipo II).

    Returns:
        Número mínimo de observaciones requeridas por cada variante (entero redondeado arriba).
    """
    p1 = float(baseline_rate)
    p2 = p1 + float(mde_abs)
    if not (0.0 < p1 < 1.0) or not (0.0 < p2 < 1.0):
        raise ValueError("baseline_rate y baseline_rate + mde_abs deben estar en (0, 1).")
    if abs(mde_abs) < 1e-12:
        raise ValueError("mde_abs debe ser distinto de cero.")
    if not (0.0 < alpha < 1.0) or not (0.0 < power < 1.0):
        raise ValueError("alpha y power deben estar en (0, 1).")

    z_alpha = float(stats.norm.ppf(1.0 - alpha / 2.0))
    z_beta = float(stats.norm.ppf(power))
    p_bar = 0.5 * (p1 + p2)

    numerator = (
        z_alpha * math.sqrt(2.0 * p_bar * (1.0 - p_bar))
        + z_beta * math.sqrt(p1 * (1.0 - p1) + p2 * (1.0 - p2))
    ) ** 2
    n_per_group = math.ceil(numerator / (mde_abs**2))
    return int(n_per_group)


def calculate_achieved_power(
    baseline_rate: float,
    mde_abs: float,
    n_per_group: int,
    alpha: float = DEFAULT_ALPHA,
) -> float:
    """Calcula la potencia estadística alcanzada dado un tamaño de muestra por grupo."""
    p1 = float(baseline_rate)
    p2 = p1 + float(mde_abs)
    p_bar = 0.5 * (p1 + p2)
    z_alpha = float(stats.norm.ppf(1.0 - alpha / 2.0))

    se_null = math.sqrt(2.0 * p_bar * (1.0 - p_bar) / n_per_group)
    se_alt = math.sqrt((p1 * (1.0 - p1) + p2 * (1.0 - p2)) / n_per_group)
    z_power = (abs(mde_abs) - z_alpha * se_null) / se_alt
    return float(stats.norm.cdf(z_power))


def check_srm(
    n_control: int,
    n_treatment: int,
    expected_ratio: float = 0.5,
    alpha: float = SRM_ALPHA,
) -> dict[str, Any]:
    """Verifica integridad de la aleatorización mediante prueba Chi-cuadrado de SRM.

    Un Sample Ratio Mismatch (p-value < alpha) indica un defecto técnico de asignación,
    telemetría o filtrado que invalida cualquier inferencia causal del experimento.
    """
    total = int(n_control + n_treatment)
    if total <= 0:
        raise ValueError("El total de usuarios debe ser positivo.")
    if not (0.0 < expected_ratio < 1.0):
        raise ValueError("expected_ratio debe estar en (0, 1).")

    exp_control = total * expected_ratio
    exp_treatment = total * (1.0 - expected_ratio)
    chi2_stat, p_value = stats.chisquare(
        f_obs=[n_control, n_treatment],
        f_exp=[exp_control, exp_treatment],
    )
    passed = bool(p_value >= alpha)

    return {
        "n_control": int(n_control),
        "n_treatment": int(n_treatment),
        "total": total,
        "observed_ratio_control": round(n_control / total, 6),
        "observed_ratio_treatment": round(n_treatment / total, 6),
        "expected_ratio_control": expected_ratio,
        "expected_ratio_treatment": round(1.0 - expected_ratio, 6),
        "chi2_stat": round(float(chi2_stat), 4),
        "p_value": round(float(p_value), 6),
        "alpha": alpha,
        "passed": passed,
        "status": "APROBADO" if passed else "FALLO_SRM",
    }


def _proportion_ci(successes: int, n: int, alpha: float = DEFAULT_ALPHA) -> tuple[float, float]:
    """Intervalo de confianza de Wilson para una proporción individual."""
    z = float(stats.norm.ppf(1.0 - alpha / 2.0))
    p = successes / n
    denom = 1.0 + (z**2) / n
    center = (p + (z**2) / (2.0 * n)) / denom
    half_width = (z * math.sqrt((p * (1.0 - p) + (z**2) / (4.0 * n)) / n)) / denom
    return (max(0.0, center - half_width), min(1.0, center + half_width))


def two_proportion_z_test(
    conv_a: int,
    n_a: int,
    conv_b: int,
    n_b: int,
    alpha: float = DEFAULT_ALPHA,
) -> dict[str, Any]:
    """Ejecuta Z-test de dos proporciones, Chi-cuadrado de contingencia e IC al 95%.

    Compara la tasa de éxito de la Variante B (Tratamiento) frente a la Variante A (Control).
    """
    if n_a <= 0 or n_b <= 0:
        raise ValueError("Los tamaños de muestra n_a y n_b deben ser positivos.")

    rate_a = conv_a / n_a
    rate_b = conv_b / n_b
    abs_lift = rate_b - rate_a
    rel_lift = (abs_lift / rate_a) if rate_a > 0 else float("nan")

    # Error estándar combinado bajo H0: p_a = p_b
    p_pooled = (conv_a + conv_b) / (n_a + n_b)
    se_pooled = math.sqrt(p_pooled * (1.0 - p_pooled) * (1.0 / n_a + 1.0 / n_b))

    if se_pooled == 0.0:
        z_stat = 0.0
        p_value_z = 1.0
    else:
        z_stat = abs_lift / se_pooled
        p_value_z = float(2.0 * (1.0 - stats.norm.cdf(abs(z_stat))))

    # Prueba Chi-cuadrado de contingencia (sin corrección de Yates: equivale a Z^2)
    contingency = np.array(
        [
            [conv_a, n_a - conv_a],
            [conv_b, n_b - conv_b],
        ],
        dtype=float,
    )
    if (contingency.sum(axis=0) == 0).any() or (contingency.sum(axis=1) == 0).any():
        chi2_stat = 0.0
        p_value_chi2 = 1.0
    else:
        chi2_stat, p_value_chi2, _, _ = stats.chi2_contingency(contingency, correction=False)

    # Intervalo de confianza (Wald no combinado) para el lift absoluto y relativo
    z_crit = float(stats.norm.ppf(1.0 - alpha / 2.0))
    se_unpooled = math.sqrt((rate_a * (1.0 - rate_a) / n_a) + (rate_b * (1.0 - rate_b) / n_b))
    ci_abs_low = abs_lift - z_crit * se_unpooled
    ci_abs_high = abs_lift + z_crit * se_unpooled

    if rate_a > 0:
        ci_rel_low = ci_abs_low / rate_a
        ci_rel_high = ci_abs_high / rate_a
    else:
        ci_rel_low = float("nan")
        ci_rel_high = float("nan")

    ci_a_low, ci_a_high = _proportion_ci(conv_a, n_a, alpha=alpha)
    ci_b_low, ci_b_high = _proportion_ci(conv_b, n_b, alpha=alpha)

    significant = bool(p_value_z < alpha)

    return {
        "n_a": int(n_a),
        "conv_a": int(conv_a),
        "rate_a": round(float(rate_a), 6),
        "rate_a_ci_low": round(float(ci_a_low), 6),
        "rate_a_ci_high": round(float(ci_a_high), 6),
        "n_b": int(n_b),
        "conv_b": int(conv_b),
        "rate_b": round(float(rate_b), 6),
        "rate_b_ci_low": round(float(ci_b_low), 6),
        "rate_b_ci_high": round(float(ci_b_high), 6),
        "abs_lift": round(float(abs_lift), 6),
        "abs_lift_pp": round(float(abs_lift * 100.0), 4),
        "rel_lift": round(float(rel_lift), 6) if not math.isnan(rel_lift) else None,
        "rel_lift_pct": round(float(rel_lift * 100.0), 2) if not math.isnan(rel_lift) else None,
        "ci_abs_low": round(float(ci_abs_low), 6),
        "ci_abs_high": round(float(ci_abs_high), 6),
        "ci_abs_low_pp": round(float(ci_abs_low * 100.0), 4),
        "ci_abs_high_pp": round(float(ci_abs_high * 100.0), 4),
        "ci_rel_low_pct": round(float(ci_rel_low * 100.0), 2) if not math.isnan(ci_rel_low) else None,
        "ci_rel_high_pct": round(float(ci_rel_high * 100.0), 2) if not math.isnan(ci_rel_high) else None,
        "z_stat": round(float(z_stat), 4),
        "p_value_z": round(float(p_value_z), 6),
        "chi2_stat": round(float(chi2_stat), 4),
        "p_value_chi2": round(float(p_value_chi2), 6),
        "alpha": alpha,
        "significant": significant,
    }


def compare_skewed_metric(
    values_a: np.ndarray | pd.Series,
    values_b: np.ndarray | pd.Series,
    alpha: float = DEFAULT_ALPHA,
) -> dict[str, Any]:
    """Compara una métrica monetaria asimétrica con t-test de Welch y Mann-Whitney U.

    En banca, los montos transaccionales siguen distribuciones fuertemente sesgadas a la
    derecha (pocos clientes de alto ticket inflan la media). Por ello se reportan ambas
    pruebas y se prioriza Mann-Whitney U junto con la mediana como referencia robusta.
    """
    arr_a = np.asarray(values_a, dtype=float)
    arr_b = np.asarray(values_b, dtype=float)
    if len(arr_a) < 2 or len(arr_b) < 2:
        raise ValueError("Cada grupo debe tener al menos 2 observaciones.")

    mean_a = float(np.mean(arr_a))
    mean_b = float(np.mean(arr_b))
    median_a = float(np.median(arr_a))
    median_b = float(np.median(arr_b))
    std_a = float(np.std(arr_a, ddof=1))
    std_b = float(np.std(arr_b, ddof=1))
    iqr_a = float(np.percentile(arr_a, 75) - np.percentile(arr_a, 25))
    iqr_b = float(np.percentile(arr_b, 75) - np.percentile(arr_b, 25))
    p90_a = float(np.percentile(arr_a, 90))
    p90_b = float(np.percentile(arr_b, 90))
    skew_a = float(stats.skew(arr_a))
    skew_b = float(stats.skew(arr_b))

    welch_stat, welch_p = stats.ttest_ind(arr_b, arr_a, equal_var=False)
    mwu_stat, mwu_p = stats.mannwhitneyu(arr_b, arr_a, alternative="two-sided")

    # Probabilidad de superioridad (CLES): P(X_B > X_A) + 0.5 * P(X_B = X_A)
    prob_superiority = float(mwu_stat) / (len(arr_a) * len(arr_b))

    mean_diff = mean_b - mean_a
    mean_rel_pct = (mean_diff / mean_a * 100.0) if mean_a > 0 else 0.0
    median_diff = median_b - median_a
    median_rel_pct = (median_diff / median_a * 100.0) if median_a > 0 else 0.0

    return {
        "n_a": int(len(arr_a)),
        "n_b": int(len(arr_b)),
        "mean_a": round(mean_a, 2),
        "mean_b": round(mean_b, 2),
        "mean_diff_cop": round(mean_diff, 2),
        "mean_rel_lift_pct": round(mean_rel_pct, 2),
        "median_a": round(median_a, 2),
        "median_b": round(median_b, 2),
        "median_diff_cop": round(median_diff, 2),
        "median_rel_lift_pct": round(median_rel_pct, 2),
        "std_a": round(std_a, 2),
        "std_b": round(std_b, 2),
        "iqr_a": round(iqr_a, 2),
        "iqr_b": round(iqr_b, 2),
        "p90_a": round(p90_a, 2),
        "p90_b": round(p90_b, 2),
        "skewness_a": round(skew_a, 3),
        "skewness_b": round(skew_b, 3),
        "welch_t_stat": round(float(welch_stat), 4),
        "welch_p_value": round(float(welch_p), 6),
        "welch_significant": bool(welch_p < alpha),
        "mannwhitney_u_stat": round(float(mwu_stat), 1),
        "mannwhitney_p_value": round(float(mwu_p), 6),
        "mannwhitney_significant": bool(mwu_p < alpha),
        "prob_superiority": round(prob_superiority, 4),
        "alpha": alpha,
        "recommended_test": "Mann-Whitney U (distribución fuertemente asimétrica a la derecha)",
    }


def evaluate_guardrail(
    opt_a: int,
    n_a: int,
    opt_b: int,
    n_b: int,
    alpha: float = DEFAULT_ALPHA,
    max_abs_increase: float = GUARDRAIL_MAX_ABS_INCREASE,
) -> dict[str, Any]:
    """Evalúa la métrica guardrail (opt-out / desinstalación) para proteger la experiencia.

    La verificación falla si el tratamiento aumenta significativamente la tasa de opt-out
    (p < alpha y lift > 0) o si el aumento observado excede el límite de negocio permitido.
    """
    test_res = two_proportion_z_test(opt_a, n_a, opt_b, n_b, alpha=alpha)
    stat_degradation = bool(test_res["abs_lift"] > 0 and test_res["significant"])
    threshold_breach = bool(test_res["abs_lift"] > max_abs_increase)
    passed = not (stat_degradation or threshold_breach)

    return {
        **test_res,
        "max_abs_increase": max_abs_increase,
        "max_abs_increase_pp": round(max_abs_increase * 100.0, 4),
        "stat_degradation": stat_degradation,
        "threshold_breach": threshold_breach,
        "passed": passed,
        "status": "APROBADO" if passed else "DEGRADADO",
    }


def analyze_subgroups(
    df: pd.DataFrame,
    segment_cols: list[str] | None = None,
    alpha: float = DEFAULT_ALPHA,
) -> dict[str, Any]:
    """Evalúa efectos heterogéneos por segmento aplicando corrección de Bonferroni.

    Al realizar múltiples pruebas simultáneas (m comparaciones), la probabilidad de al menos
    un falso positivo crece según 1 - (1 - alpha)^m. Bonferroni ajusta el umbral a alpha / m.
    """
    if segment_cols is None:
        segment_cols = ["channel", "age_group"]

    pairs: list[tuple[str, str]] = []
    for col in segment_cols:
        # Orden determinístico para reproducibilidad en reportes y gráficos
        for val in sorted(df[col].dropna().unique().tolist()):
            pairs.append((col, str(val)))

    n_comparisons = len(pairs)
    if n_comparisons == 0:
        raise ValueError("No se encontraron segmentos para analizar.")

    bonferroni_alpha = alpha / n_comparisons
    family_wise_error_uncorrected = 1.0 - (1.0 - alpha) ** n_comparisons

    rows: list[dict[str, Any]] = []
    for col, val in pairs:
        sub = df[df[col] == val]
        sub_a = sub[sub["variant"] == VARIANT_CONTROL]
        sub_b = sub[sub["variant"] == VARIANT_TREATMENT]

        res = two_proportion_z_test(
            conv_a=int(sub_a["converted"].sum()),
            n_a=int(len(sub_a)),
            conv_b=int(sub_b["converted"].sum()),
            n_b=int(len(sub_b)),
            alpha=alpha,
        )
        p_raw = float(res["p_value_z"])
        p_bonf = min(1.0, p_raw * n_comparisons)
        sig_raw = bool(p_raw < alpha)
        sig_bonf = bool(p_raw < bonferroni_alpha)

        rows.append(
            {
                "dimension": col,
                "segment": val,
                "n_total": int(len(sub)),
                "n_a": res["n_a"],
                "n_b": res["n_b"],
                "rate_a": res["rate_a"],
                "rate_b": res["rate_b"],
                "abs_lift_pp": res["abs_lift_pp"],
                "rel_lift_pct": res["rel_lift_pct"],
                "ci_abs_low_pp": res["ci_abs_low_pp"],
                "ci_abs_high_pp": res["ci_abs_high_pp"],
                "z_stat": res["z_stat"],
                "p_value_raw": round(p_raw, 6),
                "p_value_bonferroni": round(p_bonf, 6),
                "significant_raw": sig_raw,
                "significant_bonferroni": sig_bonf,
            }
        )

    false_positive_warnings = [
        f"{r['dimension']}={r['segment']}"
        for r in rows
        if r["significant_raw"] and not r["significant_bonferroni"]
    ]

    return {
        "n_comparisons": n_comparisons,
        "alpha_raw": alpha,
        "alpha_bonferroni": round(bonferroni_alpha, 6),
        "fwer_without_correction_pct": round(family_wise_error_uncorrected * 100.0, 2),
        "false_positive_warnings": false_positive_warnings,
        "segments": rows,
        "note": (
            f"Con {n_comparisons} pruebas simultáneas, el riesgo de falso positivo sin ajuste "
            f"sube de {alpha * 100:.1f}% a {family_wise_error_uncorrected * 100:.1f}%. "
            f"Se aplica umbral Bonferroni alpha_adj = {bonferroni_alpha:.4f} para evitar p-hacking."
        ),
    }


def make_rollout_decision(
    srm_res: dict[str, Any],
    primary_res: dict[str, Any],
    secondary_res: dict[str, Any],
    guardrail_res: dict[str, Any],
    annual_eligible_users: int = ANNUAL_ELIGIBLE_USERS,
    active_months_equivalent: float = ACTIVE_MONTHS_EQUIVALENT,
    bank_margin_rate: float = BANK_MARGIN_RATE,
    cashback_cost_cop: float = CASHBACK_COST_COP,
) -> dict[str, Any]:
    """Emite la recomendación ejecutiva (LANZAR / ITERAR / NO LANZAR) y proyecta impacto en COP.

    El modelo financiero incorpora tanto el lift en conversión como la diferencia en volumen
    transaccional y descuenta el costo del cashback sobre TODOS los usuarios convertidos de
    la Variante B (incluyendo canibalización de quienes habrían convertido sin incentivo).
    """
    rate_a = float(primary_res["rate_a"])
    rate_b = float(primary_res["rate_b"])
    abs_lift = float(primary_res["abs_lift"])
    mean_a = float(secondary_res["mean_a"])
    mean_b = float(secondary_res["mean_b"])

    incremental_conversions_year = int(round(annual_eligible_users * abs_lift))
    total_conversions_b_year = int(round(annual_eligible_users * rate_b))

    # Volumen transaccional del primer mes por usuario expuesto (tasa * monto promedio convertido)
    vol_per_exposed_a = rate_a * mean_a
    vol_per_exposed_b = rate_b * mean_b
    inc_vol_per_exposed = vol_per_exposed_b - vol_per_exposed_a

    incremental_annual_volume_cop = inc_vol_per_exposed * active_months_equivalent * annual_eligible_users
    gross_incremental_margin_cop = incremental_annual_volume_cop * bank_margin_rate
    annual_cashback_cost_cop = total_conversions_b_year * cashback_cost_cop
    net_incremental_profit_cop = gross_incremental_margin_cop - annual_cashback_cost_cop
    roi_pct = (
        (net_incremental_profit_cop / annual_cashback_cost_cop) * 100.0
        if annual_cashback_cost_cop > 0
        else 0.0
    )

    if not srm_res["passed"]:
        decision = "NO LANZAR"
        rationale = (
            "Se detectó Sample Ratio Mismatch (SRM). La asignación aleatoria no es confiable; "
            "debe corregirse la instrumentación antes de tomar decisiones de negocio."
        )
    elif not guardrail_res["passed"]:
        decision = "NO LANZAR"
        rationale = (
            "La métrica guardrail (opt-out/desinstalación) presentó degradación inaceptable. "
            "No se recomienda escalar una campaña que deteriora la experiencia del cliente."
        )
    elif primary_res["significant"] and abs_lift > 0:
        if net_incremental_profit_cop > 0:
            decision = "LANZAR"
            rationale = (
                f"Evidencia estadística sólida en conversión (+{primary_res['abs_lift_pp']:.2f} pp, "
                f"p = {primary_res['p_value_z']:.6f}), integridad SRM aprobada, guardrail sin "
                f"degradación y retorno financiero neto proyectado positivo "
                f"(+${net_incremental_profit_cop:,.0f} COP/año). Se recomienda despliegue gradual "
                f"priorizando App Móvil."
            )
        else:
            decision = "ITERAR"
            rationale = (
                "El lift en conversión es estadísticamente significativo, pero el costo del "
                "cashback supera el margen incremental proyectado. Se sugiere reducir el incentivo "
                "o focalizarlo exclusivamente en segmentos de mayor elasticidad (App Móvil)."
            )
    elif abs_lift > 0:
        decision = "ITERAR"
        rationale = (
            "Se observa tendencia positiva pero sin significancia estadística suficiente. "
            "Conviene iterar el diseño creativo o extender la potencia estadística."
        )
    else:
        decision = "NO LANZAR"
        rationale = (
            "La Variante B no supera al control en la métrica primaria. Se mantiene el banner actual."
        )

    return {
        "decision": decision,
        "rationale": rationale,
        "assumptions": {
            "annual_eligible_users": annual_eligible_users,
            "active_months_equivalent": active_months_equivalent,
            "bank_margin_rate": bank_margin_rate,
            "cashback_cost_cop": cashback_cost_cop,
        },
        "projected_incremental_conversions_year": incremental_conversions_year,
        "projected_total_conversions_b_year": total_conversions_b_year,
        "projected_incremental_annual_volume_cop": round(incremental_annual_volume_cop, 0),
        "projected_gross_incremental_margin_cop": round(gross_incremental_margin_cop, 0),
        "projected_annual_cashback_cost_cop": round(annual_cashback_cost_cop, 0),
        "projected_net_incremental_profit_cop": round(net_incremental_profit_cop, 0),
        "projected_roi_pct": round(roi_pct, 1),
    }


def run_full_analysis(
    df: pd.DataFrame,
    summary_output_path: Path | None = None,
) -> dict[str, Any]:
    """Ejecuta el flujo estadístico completo y guarda el resumen estructurado en JSON."""
    df_a = df[df["variant"] == VARIANT_CONTROL]
    df_b = df[df["variant"] == VARIANT_TREATMENT]

    n_a = int(len(df_a))
    n_b = int(len(df_b))

    # 1. Diseño pre-experimento (potencia y tamaño de muestra)
    required_n_per_group = calculate_sample_size(
        baseline_rate=PLANNED_BASELINE_RATE,
        mde_abs=PLANNED_MDE_ABS,
        alpha=DEFAULT_ALPHA,
        power=DEFAULT_POWER,
    )
    achieved_power_planned_mde = calculate_achieved_power(
        baseline_rate=PLANNED_BASELINE_RATE,
        mde_abs=PLANNED_MDE_ABS,
        n_per_group=min(n_a, n_b),
        alpha=DEFAULT_ALPHA,
    )

    mde_grid = [0.005, 0.008, 0.010, 0.011, 0.012, 0.015, 0.020]
    power_table = [
        {
            "mde_abs": mde,
            "mde_pp": round(mde * 100.0, 2),
            "n_per_group": calculate_sample_size(PLANNED_BASELINE_RATE, mde, DEFAULT_ALPHA, DEFAULT_POWER),
            "n_total": 2 * calculate_sample_size(PLANNED_BASELINE_RATE, mde, DEFAULT_ALPHA, DEFAULT_POWER),
        }
        for mde in mde_grid
    ]

    power_design = {
        "planned_baseline_rate": PLANNED_BASELINE_RATE,
        "planned_mde_abs": PLANNED_MDE_ABS,
        "planned_mde_pp": round(PLANNED_MDE_ABS * 100.0, 2),
        "alpha": DEFAULT_ALPHA,
        "target_power": DEFAULT_POWER,
        "required_n_per_group": required_n_per_group,
        "required_n_total": required_n_per_group * 2,
        "actual_n_per_group_min": min(n_a, n_b),
        "actual_n_total": n_a + n_b,
        "achieved_power_at_planned_mde": round(achieved_power_planned_mde, 4),
        "power_table": power_table,
    }

    # 2. Sample Ratio Mismatch (SRM)
    srm_res = check_srm(n_control=n_a, n_treatment=n_b, expected_ratio=0.5, alpha=SRM_ALPHA)

    # 3. Métrica primaria: tasa de conversión
    primary_res = two_proportion_z_test(
        conv_a=int(df_a["converted"].sum()),
        n_a=n_a,
        conv_b=int(df_b["converted"].sum()),
        n_b=n_b,
        alpha=DEFAULT_ALPHA,
    )

    # 4. Métrica secundaria: volumen transaccional del primer mes (entre convertidos)
    amounts_a = df_a.loc[df_a["converted"] == 1, "amount_cop"].to_numpy()
    amounts_b = df_b.loc[df_b["converted"] == 1, "amount_cop"].to_numpy()
    secondary_res = compare_skewed_metric(amounts_a, amounts_b, alpha=DEFAULT_ALPHA)

    # 5. Métrica guardrail: tasa de opt-out / desinstalación
    guardrail_res = evaluate_guardrail(
        opt_a=int(df_a["opt_out"].sum()),
        n_a=n_a,
        opt_b=int(df_b["opt_out"].sum()),
        n_b=n_b,
        alpha=DEFAULT_ALPHA,
        max_abs_increase=GUARDRAIL_MAX_ABS_INCREASE,
    )

    # 6. Análisis de subgrupos con corrección de Bonferroni
    subgroup_res = analyze_subgroups(df, segment_cols=["channel", "age_group"], alpha=DEFAULT_ALPHA)

    # 7. Decisión de negocio y proyección anual en COP
    decision_res = make_rollout_decision(
        srm_res=srm_res,
        primary_res=primary_res,
        secondary_res=secondary_res,
        guardrail_res=guardrail_res,
    )

    summary = {
        "experiment": {
            "name": "Campaña Digital Onboarding + Cashback $10,000 COP",
            "entity": "Banco Caribe Digital (100% sintético)",
            "total_users": int(len(df)),
            "date_min": str(df["exposure_date"].min()),
            "date_max": str(df["exposure_date"].max()),
            "duration_days": int(df["exposure_date"].nunique()),
        },
        "power_design": power_design,
        "srm": srm_res,
        "primary_metric": primary_res,
        "secondary_metric": secondary_res,
        "guardrail_metric": guardrail_res,
        "subgroups": subgroup_res,
        "decision": decision_res,
    }

    if summary_output_path is not None:
        summary_output_path = Path(summary_output_path)
        summary_output_path.parent.mkdir(parents=True, exist_ok=True)
        summary_output_path.write_text(
            json.dumps(summary, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    return summary
