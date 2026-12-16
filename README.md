# A/B Testing Estadístico para Campañas de Banca Digital

[![CI](https://github.com/codeuserbelike/ab-testing-campanas-bancarias/actions/workflows/ci.yml/badge.svg)](https://github.com/codeuserbelike/ab-testing-campanas-bancarias/actions/workflows/ci.yml)

Proyecto de **Experimentación Controlada y Estadística Inferencial** aplicado a banca digital (*Banco Caribe Digital* — entidad ficticia con datos 100% sintéticos). Evalúa el impacto real de una nueva campaña de **onboarding digital + cashback de COP 10,000** (**Variante B — Tratamiento**) frente al banner tradicional de la app (**Variante A — Control**) sobre **24,000 clientes elegibles** asignados aleatoriamente 50/50 durante 21 días.

> **Nota sobre los datos:** Todo el conjunto de datos (`24,000` clientes, ventana `2026-02-01` a `2026-02-21`) es **100% sintético** y totalmente reproducible (`SEED = 42`). No contiene datos reales ni marcas de ninguna entidad financiera.

---

## Problema de Negocio

En banca digital, lanzar campañas con incentivos económicos (*cashback*, tasas promocionales o notificaciones *push*) sin experimentación controlada conlleva dos riesgos costosos:

1. **Pagar incentivos por clientes que igualmente habrían activado el producto** (canibalización sin *lift* real).
2. **Deteriorar la experiencia del cliente** aumentando desinstalaciones de la app o solicitudes de baja (*opt-out*).

El objetivo de este motor de A/B Testing es responder con rigor estadístico y financiero:
- ¿La **Variante B** incrementa de forma estadísticamente significativa la **activación digital** (métrica primaria)?
- ¿Los usuarios que activan con la Variante B generan mayor **volumen transaccional en su primer mes** (métrica secundaria asimétrica)?
- ¿La campaña respeta la **métrica guardrail** de experiencia (`opt_out` / desinstalación)?
- ¿El efecto es homogéneo entre **canales (`App Móvil`, `Web`)** y **grupos de edad (`18-29`, `30-45`, `46+`)** al controlar comparaciones múltiples?
- ¿Conviene **LANZAR**, **ITERAR** o **NO LANZAR**, y cuál es la **utilidad neta anual proyectada en COP** descontando el costo total del cashback?

---

## Flujo Metodológico de Experimentación

```mermaid
flowchart LR
    A["1. Diseño Pre-Experimento<br/>Potencia 80%, α = 0.05<br/>MDE = +1.1 pp → 10,358/grupo"] --> B["2. Aleatorización 50/50<br/>24,000 clientes (21 días)<br/>Verificación SRM (χ²)"]
    B --> C["3. Métrica Primaria<br/>Z-test + χ² contingencia<br/>IC 95% lift abs. y rel."]
    B --> D["4. Métrica Secundaria<br/>Monto COP asimétrico<br/>Mann-Whitney U + Welch t"]
    B --> E["5. Métrica Guardrail<br/>Opt-out / desinstalación<br/>Z-test + tope +0.25 pp"]
    C --> F["6. Subgrupos (Bonferroni)<br/>Canal y Edad (m = 5)<br/>α_adj = 0.0100"]
    D --> G["7. Decisión Ejecutiva<br/>LANZAR / ITERAR / NO LANZAR<br/>Impacto neto COP + Excel"]
    E --> G
    F --> G
```

---

## Resultados Reales del Experimento (`SEED = 42`)

### 1. Validación de Diseño e Integridad (Pre-Experimento + SRM)

| Verificación | Parámetro / Estadístico | Resultado | Estado |
| :--- | :--- | :--- | :--- |
| **Tamaño mínimo requerido** | Baseline `8.2%`, MDE `+1.1 pp`, α = `0.05`, Potencia `80%` | `10,358` / grupo (`20,716` total) | **CUBIERTO** |
| **Muestra recolectada (21 días)** | Control `11,909` (`49.62%`) vs. Tratamiento `12,091` (`50.38%`) | `24,000` total (`85.18%` potencia real) | **CUBIERTO** |
| **Sample Ratio Mismatch (SRM)** | Chi-cuadrado bondad de ajuste (`χ² = 1.3802`, α = `0.01`) | `p = 0.2401` | **APROBADO** |

### 2. Pruebas de Hipótesis sobre Métricas Principales

| Métrica | Control (A) | Tratamiento (B) | Efecto (B − A) | Prueba Estadística | p-value | Veredicto |
| :--- | :---: | :---: | :---: | :--- | :---: | :--- |
| **Primaria: Conversión** | `8.14%` (`969/11,909`) | `9.40%` (`1,136/12,091`) | **`+1.26 pp`** (`+15.47%` rel.)<br/>IC 95%: `[+0.54, +1.97] pp` | Z-test (`Z = 3.4467`)<br/>χ² (`11.8797`, $Z^2 = \chi^2$) | **`0.000567`** | **SIGNIFICATIVO** |
| **Secundaria: Monto 1er mes (Mediana)** | `COP 288,600` | `COP 320,150` | **`+COP 31,550`** (`+10.93%`) | **Mann-Whitney U** (`U = 589,474.5`) *(preferida por sesgo `2.91` y `5.75`)* | **`0.004926`** | **SIGNIFICATIVO** |
| **Secundaria: Monto 1er mes (Media)** | `COP 398,437` | `COP 449,228` | `+COP 50,790` (`+12.75%`) | Welch t-test (`t = 2.7291`) | `0.006405` | **SIGNIFICATIVO** |
| **Guardrail: Opt-out / Desinstalación** | `1.84%` (`219/11,909`) | `1.85%` (`224/12,091`) | `+0.01 pp` (IC 95%: `[-0.33, +0.35]`) | Z-test (`Z = 0.0787`, tope `+0.25 pp`) | `0.937289` | **APROBADO** |

### 3. Análisis por Segmento con Corrección de Bonferroni

Al evaluar `m = 5` subgrupos simultáneamente, la probabilidad de observar al menos un falso positivo sin ajuste sube de `5.0%` a **`22.62%`** ($1 - 0.95^5$). Por ello se aplica la corrección de Bonferroni ($\alpha_{\text{adj}} = 0.05 / 5 = 0.0100$):

| Dimensión | Segmento | N Total | Control (A) | Tratamiento (B) | Lift Abs (pp) | p-value Bruto | p-value Bonferroni | Veredicto |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| Canal | **App Móvil** | `16,289` | `8.50%` | `10.23%` | **`+1.73 pp`** | `0.000154` | **`0.000770`** | **Significativo (Bonferroni)** |
| Canal | Web | `7,711` | `7.37%` | `7.65%` | `+0.28 pp` | `0.641696` | `1.000000` | No significativo |
| Edad | 18-29 | `8,527` | `9.06%` | `10.55%` | `+1.48 pp` | `0.021208` | `0.106040` | Solo sin ajuste (precaución) |
| Edad | 30-45 | `10,258` | `8.22%` | `9.58%` | `+1.37 pp` | `0.015109` | `0.075545` | Solo sin ajuste (precaución) |
| Edad | 46+ | `5,215` | `6.45%` | `7.16%` | `+0.70 pp` | `0.313156` | `1.000000` | No significativo |

> **Insight clave de negocio:** El impulso real proviene sólidamente de **App Móvil** (`+1.73 pp`, `p_bonf = 0.0008`), mientras que **Web** no muestra evidencia de mejora (`+0.28 pp`, `p = 0.64`). Además, los grupos `18-29` y `30-45` ilustran el valor de Bonferroni: serían declarados significativos bajo el umbral ingenuo `p < 0.05`, pero pierden potencia al fragmentar la muestra y no superan el ajuste conservador (`p < 0.010`).

### 4. Decisión Ejecutiva e Impacto Financiero Anual Proyectado

| Decisión | Concepto Proyectado (Base: 300,000 clientes elegibles / año) | Valor |
| :---: | :--- | ---: |
| **LANZAR** | Conversiones incrementales anuales (`+1.26 pp`) | **+3,776 clientes** |
| *(priorizando* | Volumen transaccional incremental anual (`10` meses equiv.) | **COP 29,361,244,010** |
| *App Móvil)* | Margen bancario incremental bruto (`2.5%` neto) | **COP 734,031,100** |
| | Costo anual de cashback (`COP 10,000` × `28,186` convertidos en B, incluye canibalización) | **−COP 281,860,000** |
| | **Utilidad neta incremental anual proyectada** | **+COP 452,171,100** |
| | **ROI proyectado de la campaña** | **160.4%** |

---

## Visualizaciones Generadas

### 1. Tasa de Conversión e Intervalos de Confianza (Primaria vs. Guardrail)
![Conversión e intervalos de confianza](docs/img/01_conversion_e_intervalos.png)

### 2. Diseño Pre-Experimento: Tamaño de Muestra y Curvas de Potencia
![Curva de potencia y tamaño de muestra](docs/img/02_curva_potencia_muestra.png)

### 3. Análisis de Subgrupos con Corrección de Bonferroni
![Efecto por segmento](docs/img/03_efecto_por_segmento.png)

### 4. Distribución Asimétrica del Volumen Transaccional entre Convertidos (COP)
![Distribución de monto entre convertidos](docs/img/04_distribucion_monto_convertidos.png)

---

## Estructura del Proyecto

```text
ab-testing-campanas-bancarias/
├── .github/workflows/ci.yml              # CI en GitHub Actions (Python 3.14 + pytest)
├── src/
│   ├── generate_data.py                  # Generador reproducible de 24,000 clientes (SEED = 42)
│   ├── ab_analysis.py                    # Motor estadístico: potencia, SRM, Z, χ², Welch, MWU, Bonferroni
│   ├── charts.py                         # 4 gráficos ejecutivos PNG en docs/img/
│   └── report.py                         # Reporte Excel automatizado (3 hojas) con openpyxl
├── tests/
│   └── test_ab.py                        # 5 pruebas unitarias con pytest
├── reports/
│   └── resumen_ab_test.json              # Resumen estructurado auditable del experimento
├── docs/img/                             # Gráficos PNG embebidos en este README
├── main.py                               # Punto de entrada único (generate → analyze → charts → report)
├── GUIA_APRENDIZAJE.md                   # Guía conceptual y 9 Q&As de entrevista técnica
├── requirements.txt                      # Dependencias fijadas multiplataforma
└── LICENSE                               # Licencia MIT (2026 Orlando Mo Chen)
```

---

## Cómo Ejecutarlo

```bash
# 1. Crear y activar entorno virtual
python -m venv .venv
# Windows (PowerShell):
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

# 2. Instalar dependencias
pip install -r requirements.txt

# 3. Ejecutar el pipeline completo (datos, pruebas estadísticas, 4 gráficos y Excel ejecutivo)
python main.py

# 4. Ejecutar la suite de pruebas unitarias
python -m pytest -v
```

Al finalizar `python main.py`, se generan:
- `data/raw/experimento_campana.csv` (datos sintéticos crudos, excluidos de Git).
- `reports/resumen_ab_test.json` (resumen completo de estadísticas y decisión).
- `docs/img/01_*.png` a `04_*.png` (los 4 gráficos de alta resolución).
- `output/reporte_ab_testing.xlsx` (reporte ejecutivo en Excel con hojas *Resumen Ejecutivo*, *Pruebas Estadísticas* y *Análisis por Segmento*).

---

## Stack Tecnológico

- **Lenguaje:** Python 3.14
- **Inferencia Estadística y Datos:** `scipy.stats` (`norm`, `chisquare`, `chi2_contingency`, `ttest_ind`, `mannwhitneyu`, `skew`), `numpy`, `pandas`
- **Visualización:** `matplotlib`
- **Reportería Automatizada:** `openpyxl`
- **Pruebas y CI:** `pytest` + GitHub Actions

---

## Licencia

Distribuido bajo licencia [MIT](LICENSE) — 2026 Orlando Mo Chen.
