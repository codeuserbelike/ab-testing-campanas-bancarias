"""Generación de gráficos estadísticos de alta resolución para el experimento A/B.

Produce 4 gráficos PNG en `docs/img/`:
1. `01_conversion_e_intervalos.png`: Tasas de conversión con IC 95% y lift vs. guardrail.
2. `02_curva_potencia_muestra.png`: Curva de tamaño de muestra por MDE y potencia estadística.
3. `03_efecto_por_segmento.png`: Forest plot de subgrupos con corrección de Bonferroni.
4. `04_distribucion_monto_convertidos.png`: Distribución asimétrica del monto (COP) y boxplot log.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any

# Evitar fallos de permisos de caché de Matplotlib en entornos restringidos
os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "mpl_cache_ab_test"))

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd

from src.ab_analysis import (
    DEFAULT_ALPHA,
    DEFAULT_POWER,
    PLANNED_BASELINE_RATE,
    PLANNED_MDE_ABS,
    calculate_achieved_power,
    calculate_sample_size,
)
from src.generate_data import VARIANT_CONTROL, VARIANT_TREATMENT

# Paleta ejecutiva consistente para Banco Caribe Digital
NAVY = "#0F2D4A"
TEAL = "#0E9F6E"
SLATE = "#64748B"
AMBER = "#D97706"
RED = "#DC2626"
LIGHT_BG = "#F8FAFC"
GRID_COLOR = "#E2E8F0"


def _configure_style() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.edgecolor": "#CBD5E1",
            "axes.grid": True,
            "grid.color": GRID_COLOR,
            "grid.linestyle": "--",
            "grid.linewidth": 0.7,
            "font.family": "DejaVu Sans",
            "axes.titleweight": "bold",
            "axes.labelcolor": "#1E293B",
            "xtick.color": "#334155",
            "ytick.color": "#334155",
        }
    )


def plot_conversion_and_intervals(summary: dict[str, Any], out_path: Path) -> Path:
    """Gráfico 1: Tasas de conversión (Control vs. Tratamiento) y forest plot de lifts con IC 95%."""
    _configure_style()
    primary = summary["primary_metric"]
    guardrail = summary["guardrail_metric"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 5.2), gridspec_kw={"width_ratios": [1.05, 1.15]})
    fig.suptitle(
        "Resultados de Métrica Primaria (Conversión) y Métrica Guardrail (Opt-out)",
        fontsize=13.5,
        fontweight="bold",
        color=NAVY,
        y=0.98,
    )

    # Panel izquierdo: barras de conversión con IC 95% de Wilson
    labels = [
        f"Variante A — Control\n(n = {primary['n_a']:,})",
        f"Variante B — Tratamiento\n(n = {primary['n_b']:,})",
    ]
    rates = [primary["rate_a"] * 100.0, primary["rate_b"] * 100.0]
    err_low = [
        (primary["rate_a"] - primary["rate_a_ci_low"]) * 100.0,
        (primary["rate_b"] - primary["rate_b_ci_low"]) * 100.0,
    ]
    err_high = [
        (primary["rate_a_ci_high"] - primary["rate_a"]) * 100.0,
        (primary["rate_b_ci_high"] - primary["rate_b"]) * 100.0,
    ]

    bars = ax1.bar(labels, rates, color=[NAVY, TEAL], width=0.52, zorder=3, alpha=0.92)
    ax1.errorbar(
        [0, 1],
        rates,
        yerr=[err_low, err_high],
        fmt="none",
        ecolor="#0F172A",
        elinewidth=1.8,
        capsize=6,
        zorder=4,
    )

    for bar, rate, eh in zip(bars, rates, err_high):
        ax1.text(
            bar.get_x() + bar.get_width() / 2.0,
            rate + eh + 0.35,
            f"{rate:.2f}%",
            ha="center",
            va="bottom",
            fontsize=11.5,
            fontweight="bold",
            color="#0F172A",
        )

    ax1.set_ylim(0, max(rates) + 4.1)
    ax1.set_ylabel("Tasa de Activación Digital (%)")
    ax1.set_title("Tasa de Conversión con IC 95% (Wilson)", fontsize=11, color=NAVY, pad=10)
    ax1.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax1.grid(axis="x", visible=False)

    # Anotación del lift centrada arriba de ambas barras sin solaparse con los valores
    ax1.annotate(
        f"Lift: +{primary['abs_lift_pp']:.2f} pp (+{primary['rel_lift_pct']:.1f}% rel.)\n"
        f"Z = {primary['z_stat']:.2f} | p = {primary['p_value_z']:.4f}",
        xy=(0.5, max(rates) + 2.55),
        ha="center",
        va="center",
        fontsize=9.4,
        fontweight="bold",
        color=TEAL,
        bbox={"boxstyle": "round,pad=0.45", "facecolor": "#ECFDF5", "edgecolor": TEAL, "linewidth": 1.1},
    )

    # Panel derecho: Intervalos de confianza al 95% del lift absoluto (Primaria vs Guardrail)
    metrics = ["Guardrail:\nTasa Opt-out", "Primaria:\nConversión"]
    y_pos = np.array([0, 1])
    lifts = [guardrail["abs_lift_pp"], primary["abs_lift_pp"]]
    ci_lows = [guardrail["abs_lift_pp"] - guardrail["ci_abs_low_pp"], primary["abs_lift_pp"] - primary["ci_abs_low_pp"]]
    ci_highs = [guardrail["ci_abs_high_pp"] - guardrail["abs_lift_pp"], primary["ci_abs_high_pp"] - primary["abs_lift_pp"]]
    colors = [SLATE, TEAL]

    ax2.axvline(0.0, color="#334155", linestyle="--", linewidth=1.3, zorder=2, label="Sin efecto (0 pp)")
    ax2.axvline(
        guardrail["max_abs_increase_pp"],
        color=RED,
        linestyle=":",
        linewidth=1.2,
        zorder=2,
        label=f"Tope guardrail (+{guardrail['max_abs_increase_pp']:.2f} pp)",
    )

    for idx in range(2):
        ax2.errorbar(
            lifts[idx],
            y_pos[idx],
            xerr=[[ci_lows[idx]], [ci_highs[idx]]],
            fmt="o",
            color=colors[idx],
            ecolor=colors[idx],
            elinewidth=2.5,
            markersize=9,
            capsize=6,
            zorder=4,
        )

    ax2.text(
        lifts[1],
        1.22,
        f"+{primary['abs_lift_pp']:.2f} pp  [+{primary['ci_abs_low_pp']:.2f}, +{primary['ci_abs_high_pp']:.2f}]  (Significativo)",
        ha="center",
        fontsize=9.2,
        fontweight="bold",
        color=TEAL,
    )
    ax2.text(
        lifts[0] + 0.15,
        0.22,
        f"{guardrail['abs_lift_pp']:+.2f} pp  [{guardrail['ci_abs_low_pp']:+.2f}, {guardrail['ci_abs_high_pp']:+.2f}]  (p = {guardrail['p_value_z']:.3f} — Aprobado)",
        ha="left",
        fontsize=9.0,
        fontweight="bold",
        color=SLATE,
    )

    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(metrics, fontsize=10, fontweight="bold")
    ax2.set_ylim(-0.55, 1.65)
    ax2.set_xlim(-0.75, 2.55)
    ax2.set_xlabel("Diferencia Absoluta Variante B − Variante A (puntos porcentuales)")
    ax2.set_title("Intervalo de Confianza al 95% del Efecto (pp)", fontsize=11, color=NAVY, pad=10)
    ax2.grid(axis="y", visible=False)
    ax2.legend(loc="lower right", frameon=True, fontsize=8.8)

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=160)
    plt.close(fig)
    return out_path


def plot_power_and_sample_curve(summary: dict[str, Any], out_path: Path) -> Path:
    """Gráfico 2: Tamaño mínimo de muestra según MDE y curvas de potencia estadística."""
    _configure_style()
    design = summary["power_design"]
    actual_n = design["actual_n_per_group_min"]
    req_n = design["required_n_per_group"]
    achieved_power = design["achieved_power_at_planned_mde"] * 100.0

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 5.2))
    fig.suptitle(
        "Diseño Pre-Experimento: Tamaño de Muestra y Potencia Estadística (α = 0.05)",
        fontsize=13.5,
        fontweight="bold",
        color=NAVY,
        y=0.98,
    )

    # Panel izquierdo: Muestra requerida por grupo vs. MDE absoluto (pp)
    mde_vals = np.linspace(0.006, 0.022, 60)
    n_vals = [
        calculate_sample_size(PLANNED_BASELINE_RATE, float(m), DEFAULT_ALPHA, DEFAULT_POWER)
        for m in mde_vals
    ]

    ax1.plot(mde_vals * 100.0, n_vals, color=NAVY, linewidth=2.4, label="Muestra requerida (Potencia = 80%)")
    ax1.axhline(
        actual_n,
        color=TEAL,
        linestyle="--",
        linewidth=1.5,
        label=f"Muestra recolectada ({actual_n:,} / grupo)",
    )
    ax1.scatter(
        [PLANNED_MDE_ABS * 100.0],
        [req_n],
        color=AMBER,
        s=75,
        zorder=5,
        label=f"Diseño base: MDE = {PLANNED_MDE_ABS * 100:.1f} pp ({req_n:,} / grupo)",
    )
    ax1.annotate(
        f"MDE = {PLANNED_MDE_ABS * 100:.1f} pp\nn = {req_n:,}/grupo",
        xy=(PLANNED_MDE_ABS * 100.0, req_n),
        xytext=(PLANNED_MDE_ABS * 100.0 + 0.25, req_n + 8500),
        arrowprops={"arrowstyle": "->", "color": AMBER, "lw": 1.3},
        fontsize=9.2,
        fontweight="bold",
        color="#92400E",
        bbox={"boxstyle": "round,pad=0.35", "facecolor": "#FFFBEB", "edgecolor": AMBER},
    )

    ax1.set_xlabel("Efecto Mínimo Detectable — MDE (puntos porcentuales)")
    ax1.set_ylabel("Usuarios Requeridos por Grupo")
    ax1.set_title("Sensibilidad del Tamaño de Muestra al MDE", fontsize=11, color=NAVY, pad=10)
    ax1.yaxis.set_major_formatter(mtick.StrMethodFormatter("{x:,.0f}"))
    ax1.set_ylim(0, 38_000)
    ax1.legend(loc="upper right", fontsize=8.5, frameon=True)

    # Panel derecho: Curvas de potencia estadística vs. n por grupo
    n_grid = np.linspace(1_500, 22_000, 80, dtype=int)
    scenarios = [
        (0.008, "MDE = 0.8 pp (efecto pequeño)", SLATE, "--"),
        (PLANNED_MDE_ABS, f"MDE = {PLANNED_MDE_ABS * 100:.1f} pp (planificado)", TEAL, "-"),
        (0.015, "MDE = 1.5 pp (efecto alto)", NAVY, "-."),
    ]
    for mde, label, color, style in scenarios:
        powers = [
            calculate_achieved_power(PLANNED_BASELINE_RATE, mde, int(n), DEFAULT_ALPHA) * 100.0
            for n in n_grid
        ]
        ax2.plot(n_grid, powers, label=label, color=color, linestyle=style, linewidth=2.2)

    ax2.axhline(80.0, color=RED, linestyle=":", linewidth=1.4, label="Potencia objetivo (80%)")
    ax2.axvline(actual_n, color=AMBER, linestyle="--", linewidth=1.4, label=f"Muestra real ({actual_n:,}/grupo)")
    ax2.scatter([actual_n], [achieved_power], color=TEAL, s=75, zorder=5)
    ax2.annotate(
        f"Potencia real:\n{achieved_power:.1f}%",
        xy=(actual_n, achieved_power),
        xytext=(2_200, 87),
        arrowprops={"arrowstyle": "->", "color": TEAL, "lw": 1.4, "connectionstyle": "arc3,rad=-0.12"},
        fontsize=9.2,
        fontweight="bold",
        color=TEAL,
        bbox={"boxstyle": "round,pad=0.38", "facecolor": "#ECFDF5", "edgecolor": TEAL},
    )

    ax2.set_xlabel("Tamaño de Muestra por Grupo (usuarios)")
    ax2.set_ylabel("Potencia Estadística (1 − β, %)")
    ax2.set_title("Potencia Alcanzada según Tamaño de Muestra", fontsize=11, color=NAVY, pad=10)
    ax2.xaxis.set_major_formatter(mtick.StrMethodFormatter("{x:,.0f}"))
    ax2.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax2.set_ylim(10, 103)
    ax2.legend(loc="lower right", fontsize=8.3, frameon=True)

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=160)
    plt.close(fig)
    return out_path


def plot_subgroup_effects(summary: dict[str, Any], out_path: Path) -> Path:
    """Gráfico 3: Forest plot de efectos heterogéneos por segmento con umbral de Bonferroni."""
    _configure_style()
    subgroups = summary["subgroups"]
    primary = summary["primary_metric"]
    segments = subgroups["segments"]

    dim_labels = {"channel": "Canal", "age_group": "Edad"}
    labels = [f"{dim_labels.get(s['dimension'], s['dimension'])}: {s['segment']}\n(n = {s['n_total']:,})" for s in segments]
    y_pos = np.arange(len(segments))[::-1]

    fig, ax = plt.subplots(figsize=(11.5, 5.8))
    fig.suptitle(
        "Efecto del Tratamiento por Segmento (Forest Plot con Corrección de Bonferroni)",
        fontsize=13.2,
        fontweight="bold",
        color=NAVY,
        y=0.97,
    )
    ax.set_title(
        f"m = {subgroups['n_comparisons']} pruebas | α bruto = 0.05 → α Bonferroni = {subgroups['alpha_bonferroni']:.4f} "
        f"(riesgo FWER sin ajuste: {subgroups['fwer_without_correction_pct']:.1f}%)",
        fontsize=9.8,
        color="#475569",
        pad=12,
    )

    ax.axvline(0.0, color="#334155", linestyle="-", linewidth=1.2, zorder=2)
    ax.axvline(
        primary["abs_lift_pp"],
        color=TEAL,
        linestyle="--",
        linewidth=1.3,
        alpha=0.7,
        zorder=2,
        label=f"Lift global (+{primary['abs_lift_pp']:.2f} pp)",
    )

    seen_legend: set[str] = set()
    for y, seg in zip(y_pos, segments):
        if seg["significant_bonferroni"]:
            color = TEAL
            cat_label = "Significativo tras Bonferroni (p < 0.010)"
        elif seg["significant_raw"]:
            color = AMBER
            cat_label = "Solo significativo sin ajuste (0.010 ≤ p < 0.05)"
        else:
            color = SLATE
            cat_label = "No significativo (p ≥ 0.05)"

        legend_arg = cat_label if cat_label not in seen_legend else None
        seen_legend.add(cat_label)

        lift = seg["abs_lift_pp"]
        err_l = lift - seg["ci_abs_low_pp"]
        err_h = seg["ci_abs_high_pp"] - lift

        ax.errorbar(
            lift,
            y,
            xerr=[[err_l], [err_h]],
            fmt="o",
            color=color,
            ecolor=color,
            elinewidth=2.4,
            markersize=8.5,
            capsize=5,
            zorder=4,
            label=legend_arg,
        )
        ax.text(
            seg["ci_abs_high_pp"] + 0.14,
            y,
            f"{lift:+.2f} pp  (p = {seg['p_value_raw']:.4f} | p_bonf = {seg['p_value_bonferroni']:.4f})",
            va="center",
            ha="left",
            fontsize=8.9,
            fontweight="bold" if seg["significant_bonferroni"] else "normal",
            color=color,
        )

    # Separador visual entre Canal y Edad
    ax.axhline(2.5, color="#CBD5E1", linestyle=":", linewidth=1.2)

    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=9.8, fontweight="bold")
    ax.set_xlabel("Lift Absoluto en Tasa de Conversión — Variante B − Variante A (pp, IC 95%)")
    ax.set_xlim(-1.3, 5.5)
    ax.set_ylim(-0.6, len(segments) - 0.35)
    ax.grid(axis="y", visible=False)
    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.15),
        ncol=2,
        fontsize=8.8,
        frameon=True,
    )

    plt.tight_layout(rect=[0, 0.06, 1, 0.93])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=160)
    plt.close(fig)
    return out_path


def plot_converted_amount_distribution(
    df: pd.DataFrame,
    summary: dict[str, Any],
    out_path: Path,
) -> Path:
    """Gráfico 4: Distribución asimétrica del monto (COP) en convertidos + boxplot logarítmico."""
    _configure_style()
    sec = summary["secondary_metric"]

    conv_a = df.loc[(df["variant"] == VARIANT_CONTROL) & (df["converted"] == 1), "amount_cop"].to_numpy()
    conv_b = df.loc[(df["variant"] == VARIANT_TREATMENT) & (df["converted"] == 1), "amount_cop"].to_numpy()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 5.3), gridspec_kw={"width_ratios": [1.3, 0.9]})
    fig.suptitle(
        "Métrica Secundaria: Volumen Transaccional del Primer Mes entre Convertidos (COP)",
        fontsize=13.2,
        fontweight="bold",
        color=NAVY,
        y=0.98,
    )

    # Panel izquierdo: Histograma (hasta P97 para legibilidad) evidenciando sesgo derecho
    cap = float(np.percentile(np.concatenate([conv_a, conv_b]), 97))
    bins = np.linspace(0, cap, 32)

    ax1.hist(
        conv_a[conv_a <= cap] / 1_000.0,
        bins=bins / 1_000.0,
        density=True,
        alpha=0.45,
        color=NAVY,
        edgecolor="white",
        label=f"Control A (n = {sec['n_a']:,}, sesgo = {sec['skewness_a']:.2f})",
    )
    ax1.hist(
        conv_b[conv_b <= cap] / 1_000.0,
        bins=bins / 1_000.0,
        density=True,
        alpha=0.45,
        color=TEAL,
        edgecolor="white",
        label=f"Tratamiento B (n = {sec['n_b']:,}, sesgo = {sec['skewness_b']:.2f})",
    )

    ax1.axvline(sec["median_a"] / 1_000.0, color=NAVY, linestyle="-", linewidth=2.0, label=f"Mediana A: ${sec['median_a']:,.0f}")
    ax1.axvline(sec["median_b"] / 1_000.0, color=TEAL, linestyle="-", linewidth=2.0, label=f"Mediana B: ${sec['median_b']:,.0f}")
    ax1.axvline(sec["mean_a"] / 1_000.0, color=NAVY, linestyle=":", linewidth=1.8, label=f"Media A: ${sec['mean_a']:,.0f}")
    ax1.axvline(sec["mean_b"] / 1_000.0, color=TEAL, linestyle=":", linewidth=1.8, label=f"Media B: ${sec['mean_b']:,.0f}")

    ax1.set_xlabel("Volumen Transaccional del Primer Mes (miles de COP, truncado al P97)")
    ax1.set_ylabel("Densidad")
    ax1.set_title("Asimetría Positiva: Media Inflada vs. Mediana Robusta", fontsize=11, color=NAVY, pad=10)
    ax1.xaxis.set_major_formatter(mtick.StrMethodFormatter("${x:,.0f}k"))
    ax1.legend(loc="upper right", fontsize=8.1, frameon=True)

    # Panel derecho: Boxplot en escala logarítmica con resultados de Mann-Whitney U y Welch
    bp = ax2.boxplot(
        [conv_a, conv_b],
        tick_labels=["Control A", "Tratamiento B"],
        patch_artist=True,
        widths=0.45,
        showfliers=True,
        flierprops={"marker": "o", "markersize": 2.8, "alpha": 0.25, "markerfacecolor": SLATE, "markeredgecolor": "none"},
        medianprops={"color": "white", "linewidth": 2.2},
        whiskerprops={"color": "#334155", "linewidth": 1.3},
        capprops={"color": "#334155", "linewidth": 1.3},
    )
    for patch, color in zip(bp["boxes"], [NAVY, TEAL]):
        patch.set_facecolor(color)
        patch.set_alpha(0.85)

    ax2.set_yscale("log")
    ax2.set_ylim(8_000, 14_000_000)
    ax2.yaxis.set_major_formatter(mtick.FuncFormatter(lambda val, _: f"${val / 1_000:,.0f}k" if val < 1_000_000 else f"${val / 1_000_000:.1f}M"))
    ax2.set_ylabel("Monto del Primer Mes (COP, escala log)")
    ax2.set_title("Comparación en Escala Logarítmica", fontsize=11, color=NAVY, pad=10)
    ax2.grid(axis="x", visible=False)

    ax2.text(
        0.5,
        0.04,
        f"Lift mediana: +${sec['median_diff_cop']:,.0f} COP (+{sec['median_rel_lift_pct']:.1f}%)\n"
        f"Mann-Whitney U: p = {sec['mannwhitney_p_value']:.4f} (preferida)\n"
        f"Welch t-test: p = {sec['welch_p_value']:.4f}",
        transform=ax2.transAxes,
        ha="center",
        va="bottom",
        fontsize=8.6,
        fontweight="bold",
        color=NAVY,
        bbox={"boxstyle": "round,pad=0.45", "facecolor": LIGHT_BG, "edgecolor": NAVY, "linewidth": 1.0},
    )

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=160)
    plt.close(fig)
    return out_path


def generate_all_charts(
    df: pd.DataFrame,
    summary: dict[str, Any],
    output_dir: Path,
) -> list[Path]:
    """Genera los 4 gráficos PNG del proyecto en el directorio especificado."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    paths = [
        plot_conversion_and_intervals(summary, output_dir / "01_conversion_e_intervalos.png"),
        plot_power_and_sample_curve(summary, output_dir / "02_curva_potencia_muestra.png"),
        plot_subgroup_effects(summary, output_dir / "03_efecto_por_segmento.png"),
        plot_converted_amount_distribution(df, summary, output_dir / "04_distribucion_monto_convertidos.png"),
    ]
    return paths
