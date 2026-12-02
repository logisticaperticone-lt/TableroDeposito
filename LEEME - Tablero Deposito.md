# Tablero Depósito · Logística Total

Página web para el **DPO, pilar Almacén** (punto 1.1 Optimización de Layout): tiene la curva ABC por HL, bultos, pallets y frecuencia, el ABC por cancha, las devoluciones y los cierres mensuales del ABC.
Usa la misma estética, la misma entrada con Google y el **mismo Firebase** que el Tablero Comercial (`planificador-logistica-total`). No hace falta ninguna bajada nueva: lee las ventas que ya sube la bajada del comercial (`tablero_docs`).

- Página: `https://logisticaperticone-lt.github.io/TableroDeposito/` (repo **TableroDeposito**, archivo `index.html`).
- Prueba sin Firebase: `index.html?archivo=URL_de_un_json` (datos de prueba).

## Pestañas
| Pestaña | Qué muestra |
|---|---|
| **Curva ABC** | Elegís la medida: HL, bultos, pallets o frecuencia. Muestra la curva (% acumulado contra SKUs ordenados) y el ranking con la clase de cada artículo, más su clase en las otras medidas para comparar. Excel. |
| **ABC por cancha** | Cada grupo tiene su propio ABC. Se agrupa por UN › calibre, UN, calibre, UN › marca o segmento. Sirve para armar cada cancha de picking (por ejemplo, la de calibres familiares de gaseosa). |
| **Devoluciones** | HL y bultos facturados y devueltos, % devuelto y entregas con devolución, por UN, marca, calibre o artículo, con la evolución por mes. *Necesita la bajada del depósito (ver abajo).* |
| **Cierres ABC** | Botón **"Cerrar ABC del mes"** (solo admin). Arma el ABC de todo el depósito en las 4 medidas, lo guarda con fecha y usuario y descarga el Excel. Ese Excel se sube al Drive y el link va en el seguimiento DPO. Los cierres anteriores se pueden volver a bajar. |
| **⚙ Ajustes** (admin) | Cortes A/B (hoy 85% y 95%), conversiones HL→bulto→pallet (por defecto las de Chess; se puede corregir artículo por artículo) y usuarios (admin o lector). |

**Filtros** (los mismos del comercial, por artículo): unidad de negocio, segmento CZA, marca, marca (detalle), calibre, sabor y artículo. Funcionan en cascada.
**"Clase calculada sobre"**: *Lo filtrado* calcula el ABC solo con lo que dejan los filtros, como si fuera una cancha. *Todo el depósito* mantiene la clase general y los filtros solo eligen qué se ve.

## Cómo se calcula
- **Período recomendado:** los últimos **3 meses cerrados** para HL, bultos y frecuencia (picking, se recalcula cada mes) y los últimos **6 meses cerrados** para pallets (estibas, se recalcula cada trimestre). También se puede elegir 3, 6 o 12 meses, o un rango a mano.
- **Clase:** los artículos se ordenan de mayor a menor. Un artículo es **A** mientras el acumulado de los anteriores está por debajo del corte A (85%) y **B** mientras está por debajo del corte B (95%). El resto es **C**.
- **Bultos** = HL ÷ HL por bulto · **Pallets** = bultos ÷ bultos por pallet. Los valores salen del maestro de artículos de Chess (`valorUnidadMedida` y `bultosPallet`), salvo los que se corrijan en Ajustes. Si a un artículo le falta la conversión, queda fuera de ese ABC y aparece un aviso.
- **Volumen:** venta neta (facturas menos notas de crédito) de las ventas del comercial, por mes.
- **Frecuencia (aprox.):** por ahora es la suma, mes a mes, de los clientes que compraron el artículo. Pasa a ser exacta (entregas reales) cuando está la bajada del depósito.

## Firebase
| Colección | Qué guarda | Quién |
|---|---|---|
| `tablero_docs` | ventas y maestro de artículos (los sube la bajada del comercial) | lectura |
| `deposito_config/usuarios` | `admins`, `lectores` | Ajustes |
| `deposito_config/ajustes` | `cortes {A,B}`, `hlb {código: HL x bulto}`, `bxp {código: bultos x pallet}` | Ajustes |
| `deposito_cierres/AAAA-MM` | cierre del ABC (resumen + Excel comprimido) | Cierres ABC |
| `deposito_docs/m_AAAA-MM` | bajada del depósito (facturado, devuelto, entregas por artículo) | `chess_deposito.py` |

Las reglas están en `reglas_deposito.txt`. Son 3 cambios sobre las reglas del comercial. `ivojorgevich1932001@gmail.com` es siempre admin.

## Bajada del depósito (paso 2: devoluciones y frecuencia exacta)
`chess_deposito.py` va en `sistema/` del repo **Bajadas-Chess-Automaticas**, al lado de `chess_acumulado.py`. Por mes y artículo, y por **fecha de entrega**, calcula:
- HL y bultos facturados,
- HL y bultos devueltos (notas de crédito con mercadería; las de rechazo vienen sin fecha de entrega y se usa la del comprobante),
- entregas (cliente-día con factura del artículo) y entregas con devolución.

Lo sube a `deposito_docs`. Cuando existe, el tablero lo usa solo para esos meses: deja de ser aproximada la frecuencia y se habilita la pestaña Devoluciones.
- **Todas las noches:** `python chess_deposito.py`. Rearma el mes en curso, y hasta el día 10 también el anterior.
- **Carga inicial (una vez), en tandas:** `python chess_deposito.py --desde 2025-12 --hasta 2026-05` y después `--desde 2026-06`.
- **En el workflow:** un paso nuevo después de "Correr", con los mismos `env` (CHESS_USER, CHESS_PASS, FIREBASE_KEY), en la corrida de la noche y con `continue-on-error: true` para que nunca frene las otras bajadas.
