"""Generador del reporte ejecutivo automatizado en Excel (.xlsx) con openpyxl.

Crea 3 hojas profesionales listas para comités de negocio y analítica:
1. `Resumen Ejecutivo`: Decisión (LANZAR / ITERAR / NO LANZAR), KPIs e impacto anual en COP.
2. `Pruebas Estadísticas`: Auditoría completa de SRM, Z-test, Chi-cuadrado, Welch, Mann-Whitney y potencia.
3. `Análisis por Segmento`: Efectos por canal y edad con corrección de Bonferroni.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

NAVY_FILL = PatternFill(start_color="0F2D4A", end_color="0F2D4A", fill_type="solid")
SUBHEADER_FILL = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
LIGHT_ROW_FILL = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
GREEN_FILL = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
AMBER_FILL = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")
RED_FILL = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")

TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
SECTION_FONT = Font(name="Calibri", size=11, bold=True, color="0F2D4A")
HEADER_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
BOLD_FONT = Font(name="Calibri", size=10, bold=True, color="0F172A")
REGULAR_FONT = Font(name="Calibri", size=10, color="1E293B")
GREEN_FONT = Font(name="Calibri", size=11, bold=True, color="166534")
AMBER_FONT = Font(name="Calibri", size=11, bold=True, color="92400E")
RED_FONT = Font(name="Calibri", size=11, bold=True, color="991B1B")

THIN_BORDER = Border(
    left=Side(style="thin", color="CBD5E1"),
    right=Side(style="thin", color="CBD5E1"),
    top=Side(style="thin", color="CBD5E1"),
    bottom=Side(style="thin", color="CBD5E1"),
)


def _style_banner(ws, cell_range: str, title: str) -> None:
    ws.merge_cells(cell_range)
    top_left = ws[cell_range.split(":")[0]]
    top_left.value = title
    top_left.font = TITLE_FONT
    top_left.fill = NAVY_FILL
    top_left.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[top_left.row].height = 28


def _style_table_headers(ws, row_idx: int, headers: list[str]) -> None:
    ws.row_dimensions[row_idx].height = 22
    for col_idx, text in enumerate(headers, start=1):
        cell = ws.cell(row=row_idx, column=col_idx, value=text)
        cell.font = HEADER_FONT
        cell.fill = SUBHEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER


def _autofit_columns(ws, min_width: int = 13, max_width: int = 44) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        longest = 0
        for cell in col:
            if cell.row == 1:
                continue
            val = "" if cell.value is None else str(cell.value)
            longest = max(longest, len(val))
        ws.column_dimensions[col_letter].width = max(min_width, min(max_width, longest + 4))


def _build_executive_sheet(wb: Workbook, summary: dict[str, Any]) -> None:
    ws = wb.active
    ws.title = "Resumen Ejecutivo"
    ws.views.sheetView[0].showGridLines = True

    _style_banner(ws, "A1:E1", "BANCO CARIBE DIGITAL — RESUMEN EJECUTIVO A/B TESTING")

    exp = summary["experiment"]
    srm = summary["srm"]
    primary = summary["primary_metric"]
    secondary = summary["secondary_metric"]
    guardrail = summary["guardrail_metric"]
    decision = summary["decision"]

    # Bloque de recomendación ejecutiva
    ws["A3"] = "RECOMENDACIÓN DE LANZAMIENTO"
    ws["A3"].font = SECTION_FONT

    ws["A4"] = "Decisión"
    ws["A4"].font = BOLD_FONT
    ws["B4"] = decision["decision"]
    if decision["decision"] == "LANZAR":
        ws["B4"].fill = GREEN_FILL
        ws["B4"].font = GREEN_FONT
    elif decision["decision"] == "ITERAR":
        ws["B4"].fill = AMBER_FILL
        ws["B4"].font = AMBER_FONT
    else:
        ws["B4"].fill = RED_FILL
        ws["B4"].font = RED_FONT
    ws["B4"].alignment = Alignment(horizontal="center", vertical="center")
    ws["A4"].border = THIN_BORDER
    ws["B4"].border = THIN_BORDER

    ws.merge_cells("C4:E4")
    ws["C4"] = decision["rationale"]
    ws["C4"].font = REGULAR_FONT
    ws["C4"].alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    ws.row_dimensions[4].height = 46
    for col_letter in ("C", "D", "E"):
        ws[f"{col_letter}4"].border = THIN_BORDER

    # Tabla 1: Resumen de KPIs del experimento
    ws["A6"] = "1. INDICADORES CLAVE DEL EXPERIMENTO"
    ws["A6"].font = SECTION_FONT
    _style_table_headers(ws, 7, ["Indicador", "Variante A (Control)", "Variante B (Tratamiento)", "Diferencia / Lift", "Estado / Evidencia"])

    kpi_rows = [
        (
            "Clientes expuestos (21 días)",
            srm["n_control"],
            srm["n_treatment"],
            f"Total: {exp['total_users']:,}",
            f"SRM {srm['status']} (p = {srm['p_value']:.4f})",
            "#,##0",
        ),
        (
            "Métrica Primaria: Tasa de conversión",
            primary["rate_a"],
            primary["rate_b"],
            f"+{primary['abs_lift_pp']:.2f} pp (+{primary['rel_lift_pct']:.1f}% rel.)",
            f"Significativo (p = {primary['p_value_z']:.6f})",
            "0.00%",
        ),
        (
            "Métrica Secundaria: Mediana monto 1er mes (COP)",
            secondary["median_a"],
            secondary["median_b"],
            f"+${secondary['median_diff_cop']:,.0f} (+{secondary['median_rel_lift_pct']:.1f}%)",
            f"Mann-Whitney U (p = {secondary['mannwhitney_p_value']:.4f})",
            '"$"#,##0',
        ),
        (
            "Métrica Secundaria: Media monto 1er mes (COP)",
            secondary["mean_a"],
            secondary["mean_b"],
            f"+${secondary['mean_diff_cop']:,.0f} (+{secondary['mean_rel_lift_pct']:.1f}%)",
            f"Welch t-test (p = {secondary['welch_p_value']:.4f})",
            '"$"#,##0',
        ),
        (
            "Métrica Guardrail: Opt-out / desinstalación",
            guardrail["rate_a"],
            guardrail["rate_b"],
            f"{guardrail['abs_lift_pp']:+.2f} pp",
            f"{guardrail['status']} (p = {guardrail['p_value_z']:.4f})",
            "0.00%",
        ),
    ]

    for idx, (label, val_a, val_b, diff_str, status_str, num_fmt) in enumerate(kpi_rows, start=8):
        ws.row_dimensions[idx].height = 20
        vals = [label, val_a, val_b, diff_str, status_str]
        for c_idx, val in enumerate(vals, start=1):
            cell = ws.cell(row=idx, column=c_idx, value=val)
            cell.font = BOLD_FONT if c_idx == 1 else REGULAR_FONT
            cell.border = THIN_BORDER
            if idx % 2 == 1:
                cell.fill = LIGHT_ROW_FILL
            if c_idx in (2, 3):
                cell.number_format = num_fmt
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif c_idx == 4:
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    # Tabla 2: Proyección de impacto financiero anual
    ws["A14"] = "2. PROYECCIÓN DE IMPACTO FINANCIERO ANUAL (COP)"
    ws["A14"].font = SECTION_FONT
    _style_table_headers(ws, 15, ["Concepto Financiero", "Valor Proyectado", "Unidad / Base", "Supuesto del Modelo", "Notas"])

    assump = decision["assumptions"]
    fin_rows = [
        (
            "Clientes elegibles anuales",
            assump["annual_eligible_users"],
            "clientes / año",
            "Base elegible digital",
            "Banco Caribe Digital (sintético)",
            "#,##0",
        ),
        (
            "Conversiones incrementales anuales",
            decision["projected_incremental_conversions_year"],
            "clientes / año",
            f"Lift +{primary['abs_lift_pp']:.2f} pp",
            "Activaciones adicionales atribuibles a B",
            "#,##0",
        ),
        (
            "Volumen transaccional incremental anual",
            decision["projected_incremental_annual_volume_cop"],
            "COP / año",
            f"{assump['active_months_equivalent']:.0f} meses equivalentes",
            "Incluye lift de conversión y monto medio",
            '"$"#,##0',
        ),
        (
            "Margen bancario incremental bruto",
            decision["projected_gross_incremental_margin_cop"],
            "COP / año",
            f"Margen {assump['bank_margin_rate'] * 100:.1f}%",
            "Interchange + spread + cross-sell",
            '"$"#,##0',
        ),
        (
            "Costo anual de cashback (Variante B)",
            decision["projected_annual_cashback_cost_cop"],
            "COP / año",
            f"${assump['cashback_cost_cop']:,.0f} COP / convertido",
            f"Pagado a {decision['projected_total_conversions_b_year']:,} convertidos (incluye canibalización)",
            '"$"#,##0',
        ),
        (
            "Utilidad neta incremental proyectada",
            decision["projected_net_incremental_profit_cop"],
            "COP / año",
            "Margen bruto − Cashback",
            f"ROI proyectado de campaña: {decision['projected_roi_pct']:.1f}%",
            '"$"#,##0',
        ),
    ]

    for idx, (concept, val, unit, sup, note, fmt) in enumerate(fin_rows, start=16):
        ws.row_dimensions[idx].height = 20
        is_total = idx == 21
        for c_idx, cell_val in enumerate([concept, val, unit, sup, note], start=1):
            cell = ws.cell(row=idx, column=c_idx, value=cell_val)
            cell.font = GREEN_FONT if is_total else (BOLD_FONT if c_idx == 1 else REGULAR_FONT)
            cell.border = THIN_BORDER
            if is_total:
                cell.fill = GREEN_FILL
            elif idx % 2 == 1:
                cell.fill = LIGHT_ROW_FILL
            if c_idx == 2:
                cell.number_format = fmt
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    _autofit_columns(ws)
    ws.column_dimensions["C"].width = 24
    ws.column_dimensions["D"].width = 28
    ws.column_dimensions["E"].width = 42


def _build_tests_sheet(wb: Workbook, summary: dict[str, Any]) -> None:
    ws = wb.create_sheet("Pruebas Estadísticas")
    _style_banner(ws, "A1:G1", "AUDITORÍA DE PRUEBAS ESTADÍSTICAS Y DISEÑO DE POTENCIA")

    design = summary["power_design"]
    srm = summary["srm"]
    primary = summary["primary_metric"]
    secondary = summary["secondary_metric"]
    guardrail = summary["guardrail_metric"]

    ws["A3"] = "1. RESULTADOS DE PRUEBAS DE HIPÓTESIS"
    ws["A3"].font = SECTION_FONT
    _style_table_headers(
        ws,
        4,
        ["Prueba / Verificación", "Métrica", "Estadístico", "Valor Estadístico", "p-value", "Umbral α", "Resultado"],
    )

    test_rows = [
        (
            "SRM (Chi-cuadrado bondad de ajuste)",
            "Asignación 50/50",
            "χ²",
            srm["chi2_stat"],
            srm["p_value"],
            srm["alpha"],
            srm["status"],
        ),
        (
            "Z-test de dos proporciones",
            "Conversión (primaria)",
            "Z",
            primary["z_stat"],
            primary["p_value_z"],
            primary["alpha"],
            "SIGNIFICATIVO" if primary["significant"] else "NO SIGNIFICATIVO",
        ),
        (
            "Chi-cuadrado de contingencia",
            "Conversión (primaria)",
            "χ²",
            primary["chi2_stat"],
            primary["p_value_chi2"],
            primary["alpha"],
            "SIGNIFICATIVO" if primary["p_value_chi2"] < primary["alpha"] else "NO SIGNIFICATIVO",
        ),
        (
            "Mann-Whitney U (no paramétrica)",
            "Monto COP (convertidos)",
            "U",
            secondary["mannwhitney_u_stat"],
            secondary["mannwhitney_p_value"],
            secondary["alpha"],
            "SIGNIFICATIVO (preferida)" if secondary["mannwhitney_significant"] else "NO SIGNIFICATIVO",
        ),
        (
            "t-test de Welch (paramétrica)",
            "Monto COP (convertidos)",
            "t",
            secondary["welch_t_stat"],
            secondary["welch_p_value"],
            secondary["alpha"],
            "SIGNIFICATIVO" if secondary["welch_significant"] else "NO SIGNIFICATIVO",
        ),
        (
            "Z-test de dos proporciones (Guardrail)",
            "Opt-out / desinstalación",
            "Z",
            guardrail["z_stat"],
            guardrail["p_value_z"],
            guardrail["alpha"],
            guardrail["status"],
        ),
    ]

    for idx, row_vals in enumerate(test_rows, start=5):
        ws.row_dimensions[idx].height = 20
        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=idx, column=c_idx, value=val)
            cell.font = BOLD_FONT if c_idx in (1, 7) else REGULAR_FONT
            cell.border = THIN_BORDER
            if idx % 2 == 0:
                cell.fill = LIGHT_ROW_FILL
            if c_idx == 4:
                cell.number_format = "#,##0.0000"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif c_idx in (5, 6):
                cell.number_format = "0.000000"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif c_idx in (3, 7):
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    # Tabla 2: Sensibilidad de tamaño de muestra por MDE
    ws["A13"] = (
        f"2. TABLA DE POTENCIA PRE-EXPERIMENTO (Baseline = {design['planned_baseline_rate'] * 100:.1f}%, "
        f"α = {design['alpha']}, Potencia = {design['target_power'] * 100:.0f}%, "
        f"Potencia real alcanzada a MDE {design['planned_mde_pp']:.1f} pp = {design['achieved_power_at_planned_mde'] * 100:.2f}%)"
    )
    ws["A13"].font = SECTION_FONT
    _style_table_headers(ws, 14, ["MDE Absoluto (pp)", "Tasa Objetivo B", "Muestra / Grupo", "Muestra Total", "Cobertura con N = 24,000"])

    for idx, item in enumerate(design["power_table"], start=15):
        ws.row_dimensions[idx].height = 20
        covered = "CUBIERTO" if design["actual_n_total"] >= item["n_total"] else "INSUFICIENTE"
        vals = [
            item["mde_pp"],
            design["planned_baseline_rate"] + item["mde_abs"],
            item["n_per_group"],
            item["n_total"],
            covered,
        ]
        for c_idx, val in enumerate(vals, start=1):
            cell = ws.cell(row=idx, column=c_idx, value=val)
            cell.font = REGULAR_FONT
            cell.border = THIN_BORDER
            if c_idx == 1:
                cell.number_format = "0.0"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif c_idx == 2:
                cell.number_format = "0.00%"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif c_idx in (3, 4):
                cell.number_format = "#,##0"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="center", vertical="center")
                cell.fill = GREEN_FILL if covered == "CUBIERTO" else AMBER_FILL
                cell.font = GREEN_FONT if covered == "CUBIERTO" else AMBER_FONT

    _autofit_columns(ws)
    ws.freeze_panes = "A5"


def _build_subgroups_sheet(wb: Workbook, summary: dict[str, Any]) -> None:
    ws = wb.create_sheet("Análisis por Segmento")
    _style_banner(ws, "A1:L1", "ANÁLISIS DE SUBGRUPOS CON CORRECCIÓN DE BONFERRONI")

    sub = summary["subgroups"]
    ws.merge_cells("A3:L3")
    ws["A3"] = sub["note"]
    ws["A3"].font = BOLD_FONT
    ws["A3"].fill = AMBER_FILL
    ws["A3"].alignment = Alignment(horizontal="left", vertical="center", indent=1, wrap_text=True)
    ws.row_dimensions[3].height = 26

    headers = [
        "Dimensión",
        "Segmento",
        "N Total",
        "Conv. Control A",
        "Conv. Tratamiento B",
        "Lift Abs (pp)",
        "Lift Rel (%)",
        "IC 95% Inf (pp)",
        "IC 95% Sup (pp)",
        "p-value Bruto",
        "p-value Bonferroni",
        "Veredicto (Bonferroni)",
    ]
    _style_table_headers(ws, 5, headers)

    dim_names = {"channel": "Canal", "age_group": "Grupo de Edad"}
    for idx, seg in enumerate(sub["segments"], start=6):
        ws.row_dimensions[idx].height = 20
        if seg["significant_bonferroni"]:
            verdict = "SIGNIFICATIVO (Bonferroni)"
            v_fill, v_font = GREEN_FILL, GREEN_FONT
        elif seg["significant_raw"]:
            verdict = "SOLO SIN AJUSTE (Precaución)"
            v_fill, v_font = AMBER_FILL, AMBER_FONT
        else:
            verdict = "NO SIGNIFICATIVO"
            v_fill, v_font = LIGHT_ROW_FILL, REGULAR_FONT

        row_vals = [
            dim_names.get(seg["dimension"], seg["dimension"]),
            seg["segment"],
            seg["n_total"],
            seg["rate_a"],
            seg["rate_b"],
            seg["abs_lift_pp"],
            seg["rel_lift_pct"] / 100.0,
            seg["ci_abs_low_pp"],
            seg["ci_abs_high_pp"],
            seg["p_value_raw"],
            seg["p_value_bonferroni"],
            verdict,
        ]
        formats = {
            3: "#,##0",
            4: "0.00%",
            5: "0.00%",
            6: "+0.00;-0.00;0.00",
            7: "+0.0%;-0.0%;0.0%",
            8: "+0.00;-0.00;0.00",
            9: "+0.00;-0.00;0.00",
            10: "0.000000",
            11: "0.000000",
        }
        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=idx, column=c_idx, value=val)
            cell.font = BOLD_FONT if c_idx in (1, 2) else REGULAR_FONT
            cell.border = THIN_BORDER
            if c_idx in formats:
                cell.number_format = formats[c_idx]
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif c_idx == 12:
                cell.fill = v_fill
                cell.font = v_font
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    ws.auto_filter.ref = f"A5:L{5 + len(sub['segments'])}"
    ws.freeze_panes = "A6"
    _autofit_columns(ws)


def generate_excel_report(summary: dict[str, Any], output_path: Path) -> Path:
    """Construye y guarda el libro Excel ejecutivo de 3 hojas."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    _build_executive_sheet(wb, summary)
    _build_tests_sheet(wb, summary)
    _build_subgroups_sheet(wb, summary)

    wb.save(output_path)
    return output_path
