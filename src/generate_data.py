"""Generador de datos 100% sintéticos para el experimento A/B de Banco Caribe Digital.

Simula una prueba controlada aleatoria (50/50) de 21 días sobre 24,000 clientes
elegibles comparando el banner actual (Variante A - Control) contra un nuevo flujo
de onboarding digital con cashback de $10,000 COP (Variante B - Tratamiento).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
N_CUSTOMERS = 24_000

VARIANT_CONTROL = "A_Control"
VARIANT_TREATMENT = "B_Tratamiento"

# Tasas base de conversión por (canal, grupo_edad) en Control (promedio ponderado ~8.2%)
BASE_CONVERSION_RATES: dict[tuple[str, str], float] = {
    ("App Móvil", "18-29"): 0.096,
    ("App Móvil", "30-45"): 0.089,
    ("App Móvil", "46+"): 0.068,
    ("Web", "18-29"): 0.079,
    ("Web", "30-45"): 0.073,
    ("Web", "46+"): 0.058,
}

# Efecto incremental (lift absoluto en puntos porcentuales) de la Variante B por segmento
# Promedio ponderado ~ +1.2 pp, concentrado principalmente en App Móvil y usuarios jóvenes
TREATMENT_LIFT_BY_SEGMENT: dict[tuple[str, str], float] = {
    ("App Móvil", "18-29"): 0.021,
    ("App Móvil", "30-45"): 0.011,
    ("App Móvil", "46+"): 0.004,
    ("Web", "18-29"): 0.007,
    ("Web", "30-45"): 0.004,
    ("Web", "46+"): 0.001,
}

# Tasa de métrica guardrail (desinstalación de app / opt-out de comunicaciones)
# Misma tasa real en ambos grupos (la campaña no deteriora la experiencia del cliente)
OPT_OUT_RATE_CONTROL = 0.0180
OPT_OUT_RATE_TREATMENT = 0.0180


def generate_experiment_data(
    n_customers: int = N_CUSTOMERS,
    seed: int = SEED,
    output_path: Path | None = None,
) -> pd.DataFrame:
    """Genera el dataset sintético del experimento A/B y opcionalmente lo guarda en CSV.

    Columnas generadas:
        - customer_id: identificador único del cliente elegible.
        - exposure_date: fecha de exposición al experimento (ventana de 21 días).
        - variant: grupo asignado aleatoriamente ('A_Control' o 'B_Tratamiento').
        - channel: canal digital de exposición ('App Móvil' o 'Web').
        - age_group: segmento etario ('18-29', '30-45', '46+').
        - converted: métrica primaria (1 si activó el producto digital, 0 si no).
        - amount_cop: métrica secundaria (volumen transaccional del primer mes en COP;
          0 para no convertidos, distribución log-normal asimétrica para convertidos).
        - opt_out: métrica guardrail (1 si desinstaló la app o solicitó baja, 0 si no).
    """
    rng = np.random.default_rng(seed)

    customer_ids = [f"CLI-{idx:05d}" for idx in range(1, n_customers + 1)]

    # Fechas de exposición uniformes a lo largo de 3 semanas completas (evita sesgo día-semana)
    start_date = pd.Timestamp("2026-02-01")
    day_offsets = rng.integers(0, 21, size=n_customers)
    exposure_dates = (start_date + pd.to_timedelta(day_offsets, unit="D")).strftime("%Y-%m-%d")

    # Asignación aleatoria independiente 50/50
    variants = rng.choice([VARIANT_CONTROL, VARIANT_TREATMENT], size=n_customers, p=[0.5, 0.5])

    # Atributos demográficos y de canal (independientes de la variante por aleatorización)
    channels = rng.choice(["App Móvil", "Web"], size=n_customers, p=[0.68, 0.32])
    age_groups = rng.choice(["18-29", "30-45", "46+"], size=n_customers, p=[0.36, 0.42, 0.22])

    # Probabilidad de conversión por cliente según segmento y variante
    conv_probs = np.empty(n_customers, dtype=float)
    for (channel, age), base_rate in BASE_CONVERSION_RATES.items():
        seg_mask = (channels == channel) & (age_groups == age)
        lift = TREATMENT_LIFT_BY_SEGMENT[(channel, age)]
        conv_probs[seg_mask & (variants == VARIANT_CONTROL)] = base_rate
        conv_probs[seg_mask & (variants == VARIANT_TREATMENT)] = base_rate + lift

    converted = (rng.random(n_customers) < conv_probs).astype(int)

    # Métrica secundaria: volumen transaccional del primer mes (COP) entre convertidos
    # Distribución log-normal con fuerte asimetría positiva (cola derecha típica en banca)
    amount_cop = np.zeros(n_customers, dtype=float)
    conv_a_mask = (converted == 1) & (variants == VARIANT_CONTROL)
    conv_b_mask = (converted == 1) & (variants == VARIANT_TREATMENT)

    # Control: mediana ~exp(12.60) ≈ $296,558 COP; Tratamiento: mediana ~exp(12.68) ≈ $321,259 COP
    raw_a = rng.lognormal(mean=12.60, sigma=0.80, size=int(conv_a_mask.sum()))
    raw_b = rng.lognormal(mean=12.68, sigma=0.80, size=int(conv_b_mask.sum()))
    amount_cop[conv_a_mask] = np.round(raw_a, -2)  # Redondeo realista a centenas de COP
    amount_cop[conv_b_mask] = np.round(raw_b, -2)

    # Métrica guardrail: desinstalación / opt-out de notificaciones
    opt_out_probs = np.where(
        variants == VARIANT_CONTROL,
        OPT_OUT_RATE_CONTROL,
        OPT_OUT_RATE_TREATMENT,
    )
    opt_out = (rng.random(n_customers) < opt_out_probs).astype(int)

    df = pd.DataFrame(
        {
            "customer_id": customer_ids,
            "exposure_date": exposure_dates,
            "variant": variants,
            "channel": channels,
            "age_group": age_groups,
            "converted": converted,
            "amount_cop": amount_cop,
            "opt_out": opt_out,
        }
    )

    if output_path is not None:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(output_path, index=False)

    return df


if __name__ == "__main__":
    default_out = Path(__file__).resolve().parent.parent / "data" / "raw" / "experimento_campana.csv"
    generated = generate_experiment_data(output_path=default_out)
    print(f"Dataset generado en {default_out} ({len(generated):,} registros)")
