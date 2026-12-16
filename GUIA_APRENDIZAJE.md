# Guía de Aprendizaje y Preparación para Entrevista — A/B Testing Bancario

Esta guía está pensada para dominar y defender **cada prueba estadística, fórmula y decisión de negocio** de este proyecto en una entrevista técnica de Analítica de Datos / Ciencia de Datos (por ejemplo, en áreas de campañas, canales digitales o analítica de clientes en banca).

Todos los ejemplos numéricos corresponden a la corrida real reproducible del proyecto (`SEED = 42`, `reports/resumen_ab_test.json`).

---

## 1. Fundamentos Estadísticos del Experimento

### 1.1 ¿Qué es realmente el `p-value` (y qué NO es)?
- **Qué SÍ es:** La probabilidad de observar una diferencia al menos tan extrema como la obtenida en nuestros datos (`+1.26 pp` en conversión), **asumiendo que la hipótesis nula $H_0$ es cierta** (es decir, que la Variante B y la Variante A tienen exactamente la misma tasa real de conversión).
- **En nuestro proyecto:** Obtuvimos `p = 0.000567` (`0.0567%`). Si la nueva campaña no tuviera ningún efecto real, veríamos un salto de `+1.26 pp` o mayor por puro azar en menos de 6 de cada 10,000 experimentos. Por eso rechazamos $H_0$.
- **Qué NO es (trampa clásica de entrevista):** El `p-value` **NO** es la probabilidad de que $H_0$ sea cierta, ni tampoco la probabilidad de que la campaña "funcione". Tampoco mide el tamaño práctico del efecto (por eso siempre reportamos el **lift** y su **intervalo de confianza al 95%**: `[+0.54 pp, +1.97 pp]`).

### 1.2 Error Tipo I ($\alpha$) vs. Error Tipo II ($\beta$) en Banca

| Error | Definición Estadística | Nivel en el Proyecto | Consecuencia Real en *Banco Caribe Digital* |
| :--- | :--- | :---: | :--- |
| **Error Tipo I ($\alpha$)** — *Falso positivo* | Rechazar $H_0$ cuando en realidad no había efecto. | $\alpha = 0.05$ (`5%`) | **Lanzar una campaña que NO sirve** y quemar ~COP 282M/año en cashback innecesario. |
| **Error Tipo II ($\beta$)** — *Falso negativo* | No rechazar $H_0$ cuando la campaña sí era mejor. | $\beta \le 0.20$ (`14.8%` real a MDE `1.1 pp`) | **Descartar una campaña ganadora** y dejar sobre la mesa ~COP 452M/año de utilidad neta. |

### 1.3 Potencia Estadística ($1 - \beta$) y MDE (*Minimum Detectable Effect*)
- **Potencia estadística ($1 - \beta$):** Probabilidad de detectar un efecto verdadero cuando este existe (estándar industrial: `80%`).
- **MDE (*Minimum Detectable Effect*):** El salto mínimo en conversión que justifica el costo operativo/comercial de implementar la campaña y que queremos detectar con `80%` de seguridad.
- **Ley cuadrática clave ($n \propto 1 / \text{MDE}^2$):** Reducir el MDE a la mitad **cuadruplica** el tamaño de muestra requerido. Se ve directo en nuestra tabla real (`baseline = 8.2%`, $\alpha = 0.05$, potencia `80%`):
  - `MDE = 2.0 pp` → `3,278` clientes/grupo (`6,556` total)
  - `MDE = 1.1 pp` *(diseño planificado)* → `10,358` clientes/grupo (`20,716` total)
  - `MDE = 0.5 pp` → `48,574` clientes/grupo (`97,148` total)
- Con `24,000` clientes recolectados (`11,909` en A y `12,091` en B), superamos el mínimo planificado y alcanzamos una **potencia real de `85.18%`** para el MDE de `1.1 pp`.

### 1.4 Sample Ratio Mismatch (SRM)
- **¿Qué es?** Una discrepancia estadísticamente significativa entre la proporción de tráfico configurada (`50/50`) y la realmente observada en los datos.
- **¿Cómo se prueba?** Prueba **Chi-cuadrado de bondad de ajuste** (`scipy.stats.chisquare`) con un umbral estricto ($\alpha = 0.01$):
  - En nuestro experimento: `11,909` (`49.62%`) vs. `12,091` (`50.38%`) → `χ² = 1.3802`, **`p = 0.2401 >= 0.01`** → **APROBADO**.
- **¿Por qué es el paso #1 obligatorio?** Si falla el SRM (por ejemplo, un reparto `60/40` por un bug en Android, latencia distinta del banner o pérdida de eventos de telemetría), los grupos dejan de ser comparables y **todo resultado posterior queda invalidado**, sin importar qué tan pequeño sea el `p-value` de conversión.

### 1.5 Z-test de Dos Proporciones vs. Chi-cuadrado de Contingencia
- Ambos evalúan si la proporción de conversión en B (`9.40%`) difiere de A (`8.14%`).
- **Dato que impresiona en entrevistas:** Para una tabla $2 \times 2$ sin corrección de continuidad de Yates (`correction=False`), ambos tests son **matemáticamente idénticos**:
  $$Z^2 = \chi^2 \quad \Longrightarrow \quad (3.4467)^2 = 11.8797$$
  y producen exactamente el mismo `p-value = 0.000567`.
- **Ventaja práctica del Z-test:** Además de dar el signo del efecto (`+` o `-`), permite construir directamente el **Intervalo de Confianza al 95%** del lift (`+1.26 pp`, IC 95%: `[+0.54 pp, +1.97 pp]`), que le dice al negocio el rango plausible de ganancia mínima y máxima.

### 1.6 Mann-Whitney U vs. t-test de Welch (Métricas Monetarias Asimétricas)
- En banca, los montos transaccionales (`amount_cop`) **nunca son normales**: tienen cola derecha muy pesada (*outliers* o clientes de alto ticket).
- En nuestros datos de usuarios convertidos:
  - **Control A (`n = 969`):** Mediana `COP 288,600` vs. Media `COP 398,437` (asimetría `skewness = 2.91`).
  - **Tratamiento B (`n = 1,136`):** Mediana `COP 320,150` vs. Media `COP 449,228` (asimetría `skewness = 5.75`).
  - La media es casi **40% superior a la mediana** por efecto de la cola derecha.
- **t-test de Welch (`p = 0.0064`):** Compara **medias** sin asumir varianzas iguales (`equal_var=False`). Aunque el Teorema del Límite Central ayuda con muestras grandes, unos pocos *outliers* extremos pueden inflar la varianza y volver inestable la media.
- **Mann-Whitney U (`p = 0.0049`):** Prueba **no paramétrica** basada en rangos (*ranks*) que no depende de normalidad y es robusta frente a *outliers*. Por eso la adoptamos como prueba primaria para `amount_cop`, reportando la **mediana** (`+COP 31,550`, `+10.93%`) junto a la probabilidad de superioridad (`53.55%`).

### 1.7 Métricas Guardrail (*Barandas de Seguridad*)
- Una métrica *guardrail* vigila que optimizar la métrica primaria (conversión) no dañe la salud del producto a mediano plazo (desinstalaciones, reclamos, cancelación de notificaciones, latencia o tasa de mora).
- Aquí monitoreamos **`opt_out`** (desinstalación / baja de comunicaciones):
  - Control: `1.84%` (`219/11,909`) vs. Tratamiento: `1.85%` (`224/12,091`).
  - Diferencia: `+0.01 pp` (`Z = 0.0787`, `p = 0.9373`, IC 95%: `[-0.33, +0.35] pp`), muy lejos de nuestra tolerancia máxima de degradación (`+0.25 pp`). Resultado: **APROBADO**.

### 1.8 Corrección de Bonferroni, *p-hacking* y la Trampa del *Peeking*
1. **Problema de comparaciones múltiples (subgrupos):**
   - Si cortas tus datos en `m = 5` segmentos (`App Móvil`, `Web`, `18-29`, `30-45`, `46+`) y pruebas cada uno con $\alpha = 0.05$, la probabilidad de hallar **al menos un falso positivo por puro azar** (*Family-Wise Error Rate*, FWER) se dispara:
     $$\text{FWER} = 1 - (1 - 0.05)^5 = 22.62\%$$
   - **Corrección de Bonferroni:** Divide $\alpha$ por el número de pruebas: $\alpha_{\text{adj}} = 0.05 / 5 = 0.0100$ (o equivalentemente multiplica cada `p-value` por `5`).
   - **Lo que ocurrió en nuestros datos:**
     - `App Móvil` (`+1.73 pp`, `p_raw = 0.000154`, `p_bonf = 0.000770`) **sobrevive sólidamente a Bonferroni**.
     - `18-29` (`p_raw = 0.0212`) y `30-45` (`p_raw = 0.0151`) habrían parecido significativos sin ajuste, pero al aplicar Bonferroni (`p_bonf = 0.106` y `0.076`) quedan marcados con precaución. Esto evita sobre-prometer efectos por edad sin evidencia confirmatoria.
2. **La trampa del *Peeking* (espiar resultados a diario):**
   - Mirar el `p-value` todos los días y detener el experimento apenas cruce `< 0.05` es otra forma de pruebas múltiples: puede elevar la tasa real de falsos positivos de `5%` a **más de 20–25%**.
   - **Solución adoptada:** Fijar tamaño de muestra (`≥ 20,716`) y duración en semanas completas (`21 días` = 3 ciclos lunes-domingo para eliminar estacionalidad semanal) **antes** de analizar los resultados. Si el negocio requiere parada temprana, se deben usar métodos secuenciales formales (*Group Sequential Testing* o *Always-Valid p-values*).

---

## 2. Nueve Preguntas y Respuestas Clave para Entrevista

### P1. ¿Por qué no simplemente comparar las tasas `8.14%` vs `9.40%` y lanzar de inmediato sin hacer pruebas estadísticas?
**Respuesta modelo:** Porque una diferencia observada en una muestra siempre combina señal real más ruido aleatorio. Sin prueba de hipótesis ni intervalo de confianza no sabemos si ese `+1.26 pp` es atribuible a la campaña o al azar. Aquí verificamos que el `p-value` es `0.000567` y que el IC 95% (`[+0.54 pp, +1.97 pp]`) excluye por completo el cero; incluso en el extremo conservador (`+0.54 pp`), el efecto sigue siendo positivo.

### P2. Si el SRM falla con `p = 0.0001`, pero la Variante B tiene `+3.0 pp` de conversión con `p < 0.0001`, ¿lanzas la campaña?
**Respuesta modelo:** **No.** Detengo la decisión inmediatamente (`NO LANZAR`) e investigo ingeniería y telemetría. Un fallo de SRM significa que la asignación dejó de ser aleatoria (por ejemplo, usuarios de cierta versión de app o con mayor propensión a comprar cayeron desproporcionadamente en B). En ese escenario el `+3.0 pp` está contaminado por sesgo de selección y no refleja un efecto causal real.

### P3. ¿Cómo definiste el tamaño de muestra antes de correr el experimento?
**Respuesta modelo:** Fijé cuatro parámetros pre-experimento: tasa base histórica (`8.2%`), nivel de significancia bilateral ($\alpha = 0.05$), potencia objetivo (`80%`) y un MDE de negocio de `+1.1 pp` (`~13.4%` relativo). Con la fórmula normal de dos proporciones (`scipy.stats.norm.ppf`), eso arroja `10,358` clientes por grupo (`20,716` totales). Corrimos 3 semanas completas (`24,000` usuarios) para cubrir el ciclo semanal y lograr una potencia real de `85.18%`.

### P4. ¿Por qué aplicaste tanto Welch t-test como Mann-Whitney U para `amount_cop`?
**Respuesta modelo:** Porque el volumen transaccional bancario presenta fuerte asimetría positiva (`skewness = 2.91` en Control y `5.75` en Tratamiento), donde unos pocos clientes de ticket alto empujan la media (`COP 449k`) muy por encima de la mediana (`COP 320k`). El t-test de Welch compara medias y es sensible a extremos; **Mann-Whitney U** trabaja sobre rangos y no asume normalidad, confirmando un desplazamiento genuino de la distribución (`p = 0.0049`, mediana `+10.93%`). Además, ambos tests concuerdan, lo que fortalece la conclusión.

### P5. ¿Cuál es el riesgo metodológico de analizar `amount_cop` solo sobre usuarios convertidos?
**Respuesta modelo:** ¡Excelente matiz avanzado! Condicionar en una variable post-tratamiento (`converted == 1`) puede introducir **sesgo de selección** si el cashback atrae clientes marginales con menor monto promedio. Por eso `amount_cop` es métrica **secundaria** (no reemplaza la primaria) y en el modelo financiero evaluamos el **volumen esperado por usuario expuesto** ($\text{tasa de conversión} \times \text{monto promedio}$), que es una métrica no condicionada sobre toda la muestra aleatorizada y confirma ganancia neta real.

### P6. En tu análisis por segmento, `18-29` tiene `p = 0.021` y `30-45` tiene `p = 0.015`. ¿Por qué NO los declaras ganadores definitivos?
**Respuesta modelo:** Porque ejecutamos `m = 5` comparaciones simultáneas, lo que eleva el riesgo global de falso positivo de `5%` a `22.62%`. Al aplicar la corrección de **Bonferroni** ($\alpha_{\text{adj}} = 0.010$), sus `p-values` ajustados pasan a `0.106` y `0.076`. En cambio, **App Móvil** (`+1.73 pp`, `p_bonf = 0.00077`) sí pasa con holgura. Si quisiéramos confirmar el efecto específico por edad, deberíamos diseñar un experimento focalizado con potencia suficiente para ese segmento.

### P7. ¿Por qué incluiste la métrica guardrail `opt_out` si el objetivo era subir conversiones?
**Respuesta modelo:** En banca digital la relación con el cliente es de largo plazo. Un banner agresivo o notificaciones excesivas podrían subir activaciones hoy a costa de provocar desinstalaciones de la app mañana. La métrica guardrail (`opt_out`: `1.84%` vs `1.85%`, `p = 0.9373`) asegura que el crecimiento es sano y no deteriora la retención. En nuestro motor, una degradación significativa del guardrail bloquea automáticamente el lanzamiento (`NO LANZAR`).

### P8. ¿Cómo calculaste el impacto financiero en COP y por qué cobraste el cashback a todos los convertidos de B y no solo a los incrementales?
**Respuesta modelo:** En producción no podemos saber qué cliente convertido habría activado el producto sin incentivo: el banco tiene que pagar el cashback de `COP 10,000` a **todos** los `28,186` clientes que conviertan bajo la Variante B (`COP 281.86M/año`), no solo a los `+3,776` incrementales. Eso modela explícitamente la **canibalización**. Al comparar el margen incremental bruto proyectado (`COP 734.03M/año` asumiendo `300,000` elegibles, `10` meses activos equivalentes y `2.5%` de margen bancario) menos el costo total del cashback (`COP 281.86M`), obtenemos una **utilidad neta incremental de +COP 452.17M/año** (`ROI = 160.4%`).

### P9. ¿Qué mejorarías si llevaras este experimento a producción real en Bancolombia?
**Respuesta modelo:** Tres pasos concretos:
1. **Despliegue focalizado por canal:** Lanzar primero al 100% en **App Móvil** (donde el efecto está confirmado tras Bonferroni con `+1.73 pp`) y realizar una segunda iteración de UX en **Web** (donde el lift fue solo `+0.28 pp`, `p = 0.64`) antes de gastar cashback allí.
2. **Reducción de varianza con CUPED:** Usar el historial transaccional pre-experimento de cada cliente como covariable para reducir la varianza de `amount_cop` y detectar efectos más pequeños con menos tráfico.
3. **Seguimiento de retención a 60–90 días y efecto novedad:** Confirmar que los clientes atraídos por el cashback permanecen activos después del primer mes y no cancelan el producto apenas reciben el incentivo.
