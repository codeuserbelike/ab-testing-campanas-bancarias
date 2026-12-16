"""Punto de entrada único del pipeline de A/B Testing para campañas bancarias.

Ejecuta de extremo a extremo:
1. Generación de datos sintéticos reproducibles (`data/raw/experimento_campana.csv`).
2. Análisis estadístico completo y resumen JSON (`reports/resumen_ab_test.json`).
3. Generación de los 4 gráficos ejecutivos (`docs/img/*.png`).
4. Generación del reporte Excel automatizado (`output/reporte_ab_testing.xlsx`).
"""

from __future__ import annotations

from pathlib import Path

from src.ab_analysis import run_full_analysis
from src.charts import generate_all_charts
from src.generate_data import N_CUSTOMERS, SEED, generate_experiment_data
from src.report import generate_excel_report

ROOT = Path(__file__).resolve().parent


def main() -> None:
    raw_csv = ROOT / "data" / "raw" / "experimento_campana.csv"
    summary_json = ROOT / "reports" / "resumen_ab_test.json"
    charts_dir = ROOT / "docs" / "img"
    excel_path = ROOT / "output" / "reporte_ab_testing.xlsx"

    print("=== 1. Generando dataset sintético del experimento A/B ===")
    df = generate_experiment_data(n_customers=N_CUSTOMERS, seed=SEED, output_path=raw_csv)
    print(f"   -> {len(df):,} registros guardados en {raw_csv.relative_to(ROOT)}")

    print("=== 2. Ejecutando motor de inferencia estadística ===")
    summary = run_full_analysis(df, summary_output_path=summary_json)
    primary = summary["primary_metric"]
    srm = summary["srm"]
    guardrail = summary["guardrail_metric"]
    decision = summary["decision"]
    print(f"   -> SRM: {srm['status']} (p = {srm['p_value']:.4f})")
    print(
        f"   -> Conversión: Control {primary['rate_a'] * 100:.2f}% vs Tratamiento "
        f"{primary['rate_b'] * 100:.2f}% (lift +{primary['abs_lift_pp']:.2f} pp, "
        f"p = {primary['p_value_z']:.6f})"
    )
    print(f"   -> Guardrail Opt-out: {guardrail['status']} (p = {guardrail['p_value_z']:.4f})")
    print(
        f"   -> Decisión: {decision['decision']} | Impacto neto proyectado: "
        f"${decision['projected_net_incremental_profit_cop']:,.0f} COP/año"
    )

    print("=== 3. Generando gráficos ejecutivos ===")
    chart_paths = generate_all_charts(df, summary, output_dir=charts_dir)
    for path in chart_paths:
        print(f"   -> {path.relative_to(ROOT)}")

    print("=== 4. Generando reporte Excel automatizado ===")
    generate_excel_report(summary, output_path=excel_path)
    print(f"   -> {excel_path.relative_to(ROOT)}")
    print("=== Pipeline finalizado exitosamente ===")


if __name__ == "__main__":
    main()
