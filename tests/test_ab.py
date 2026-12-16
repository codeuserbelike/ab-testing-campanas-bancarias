"""Pruebas unitarias para el motor estadístico A/B y la generación del reporte Excel."""

from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

from src.ab_analysis import (
    analyze_subgroups,
    calculate_sample_size,
    check_srm,
    evaluate_guardrail,
    run_full_analysis,
    two_proportion_z_test,
)
from src.generate_data import generate_experiment_data
from src.report import generate_excel_report


def test_sample_size_increases_when_mde_decreases() -> None:
    """Un MDE más pequeño exige estrictamente mayor tamaño de muestra por grupo."""
    n_large_mde = calculate_sample_size(baseline_rate=0.082, mde_abs=0.020, alpha=0.05, power=0.80)
    n_medium_mde = calculate_sample_size(baseline_rate=0.082, mde_abs=0.011, alpha=0.05, power=0.80)
    n_small_mde = calculate_sample_size(baseline_rate=0.082, mde_abs=0.005, alpha=0.05, power=0.80)

    assert n_small_mde > n_medium_mde > n_large_mde > 0
    # A menor alpha o mayor potencia, también debe crecer la muestra requerida
    n_high_power = calculate_sample_size(baseline_rate=0.082, mde_abs=0.011, alpha=0.05, power=0.90)
    assert n_high_power > n_medium_mde


def test_srm_catches_broken_split_and_passes_clean_split() -> None:
    """SRM debe detectar un desbalance 60/40 y aprobar una asignación limpia 50/50."""
    broken = check_srm(n_control=14_400, n_treatment=9_600, expected_ratio=0.5, alpha=0.01)
    assert broken["passed"] is False
    assert broken["status"] == "FALLO_SRM"
    assert broken["p_value"] < 0.01

    clean = check_srm(n_control=11_980, n_treatment=12_020, expected_ratio=0.5, alpha=0.01)
    assert clean["passed"] is True
    assert clean["status"] == "APROBADO"
    assert clean["p_value"] > 0.05


def test_two_proportion_z_test_detects_lift_and_handles_null() -> None:
    """Z-test detecta un lift real conocido (p < 0.05) y no rechaza H0 con grupos idénticos."""
    # Lift real claro: 8.0% vs 10.0% con n = 10,000 por grupo
    detected = two_proportion_z_test(conv_a=800, n_a=10_000, conv_b=1_000, n_b=10_000, alpha=0.05)
    assert detected["significant"] is True
    assert detected["p_value_z"] < 0.05
    assert detected["p_value_chi2"] < 0.05
    assert detected["ci_abs_low"] > 0.0
    assert abs(detected["abs_lift_pp"] - 2.0) < 1e-6

    # Grupos idénticos: 8.0% vs 8.0%
    identical = two_proportion_z_test(conv_a=800, n_a=10_000, conv_b=800, n_b=10_000, alpha=0.05)
    assert identical["significant"] is False
    assert identical["p_value_z"] > 0.05
    assert identical["abs_lift"] == 0.0


def test_guardrail_and_bonferroni_adjustment() -> None:
    """Valida detección de degradación en guardrail y ajuste de alfa por Bonferroni."""
    # Guardrail sano (1.80% vs 1.85%)
    ok_guard = evaluate_guardrail(opt_a=216, n_a=12_000, opt_b=222, n_b=12_000, alpha=0.05)
    assert ok_guard["passed"] is True
    assert ok_guard["status"] == "APROBADO"

    # Guardrail degradado (1.80% vs 2.60%)
    bad_guard = evaluate_guardrail(opt_a=216, n_a=12_000, opt_b=312, n_b=12_000, alpha=0.05)
    assert bad_guard["passed"] is False
    assert bad_guard["status"] == "DEGRADADO"

    # Corrección de Bonferroni sobre 5 subgrupos (2 canales + 3 grupos de edad)
    df = generate_experiment_data(n_customers=6_000, seed=42)
    sub = analyze_subgroups(df, segment_cols=["channel", "age_group"], alpha=0.05)
    assert sub["n_comparisons"] == 5
    assert abs(sub["alpha_bonferroni"] - 0.01) < 1e-9
    for seg in sub["segments"]:
        expected_p_bonf = min(1.0, seg["p_value_raw"] * 5)
        assert abs(seg["p_value_bonferroni"] - expected_p_bonf) < 1e-5


def test_excel_report_generation(tmp_path: Path) -> None:
    """Genera el reporte Excel con las 3 hojas esperadas y decisión poblada."""
    df = generate_experiment_data(n_customers=4_000, seed=42)
    summary = run_full_analysis(df)
    out_xlsx = tmp_path / "reporte_ab_testing.xlsx"

    saved_path = generate_excel_report(summary, output_path=out_xlsx)
    assert saved_path.exists()
    assert saved_path.stat().st_size > 0

    wb = load_workbook(saved_path)
    assert wb.sheetnames == ["Resumen Ejecutivo", "Pruebas Estadísticas", "Análisis por Segmento"]
    decision_cell = wb["Resumen Ejecutivo"]["B4"].value
    assert decision_cell in {"LANZAR", "ITERAR", "NO LANZAR"}
