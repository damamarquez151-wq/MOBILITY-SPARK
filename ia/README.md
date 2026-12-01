# IA: pronóstico de retraso (nivel 3, Jesús)

Pronostica cuántos minutos tarde (+) o adelantada (−) va a pasar cada unidad en los puntos de control que todavía no se capturan. Lo usan `GET /api/pronostico` y la vista "Próxima hora (IA)" de `GET /api/tramos`.

## Cómo funciona (versión 2, por tramos)
En los Excels de Damaris se ve que **una unidad no recupera el retraso que trae**: al siguiente punto llega en promedio con ~1 minuto más, venga a tiempo o 10 minutos tarde. Por eso el pronóstico es:

> retraso en un punto = retraso en el último punto capturado + lo que se tarde de más en cada tramo hasta ahí

- **Lo de más en cada tramo** sale de una regresión lineal (Ridge, de scikit-learn). Usa el tramo (cada uno tiene su costumbre), la franja (mañana o tarde) y **el tráfico de ahorita**: cuánto de más se tardaron en ese tramo las últimas 3 unidades en los últimos 45 minutos.
- **Si el viaje aún no tiene horas**, el retraso en su primer punto sale de otra regresión, con el punto, la franja y el retraso de las últimas 3 unidades que pasaron por ahí.

Al entrenar salen unos números (coeficientes) que se guardan en `pronostico_coeficientes.json`. El servidor solo los lee y hace la suma: no necesita scikit-learn. El código que arma los datos es el mismo al entrenar y al pronosticar (`backend/app/motor/pronostico.py`).

La versión 1 pronosticaba el retraso de cada punto de golpe y aprendía que "quien va tarde pasa con tráfico". Sin datos de tráfico, bajaba el pronóstico, y salían tramos imposibles (Lili lo detectó: ELEKTRA +10 → EDAYO +5, o sea 2 minutos para un tramo de 7). La versión 2 no puede hacer eso y además le atina más.

## Qué tan bien le atina
Para medirlo de forma justa, se deja fuera un día completo, se entrena con los demás y se pronostica ese día simulando que la monitorista lleva capturados 0, 1, 2… puntos de cada viaje. Se repite con cada día.

| Situación | Lo simple | Versión 1 | **Versión 2** |
|---|---|---|---|
| La unidad ya lleva al menos una checada | 3.6 min ("sigue con el mismo retraso") | 2.8 min | **2.0 min** |
| La unidad aún no tiene checadas | 5.8 min (promedio del punto) | 4.1 min | **3.5 min** |

Con al menos una checada, el **85 %** de los pronósticos quedan a 3 minutos o menos de lo real (versión 1: 69 %). Los números exactos están en `pronostico_coeficientes.json`.

**Límite:** solo hay 5 días (3 al 7 de noviembre). Con más días de uso del sistema, se vuelve a entrenar y mejora.

## Datos
`datos/checadas_historial.csv` sale de los Excels de Damaris del 3 al 7 de noviembre. **No trae nombres de personas**: solo fecha, sentido, eco, origen, salida, punto, hora real, hora programada y la diferencia. La hora programada y la diferencia las calculó el motor (`motor/calculo.py`): este CSV es para entrenar, no para validar el motor (eso lo hace `backend/tests/test_motor_vs_excel.py` contra las fórmulas del Excel). Los Excels originales nunca se suben al repo.

## Volver a entrenar
Desde la raíz del repo:
```
pip install -r ia/requirements.txt
python ia/entrenar_pronostico.py                    # con datos/checadas_historial.csv
python ia/entrenar_pronostico.py mi_historial.csv   # o con otro CSV de las mismas columnas
```
Esto reescribe `pronostico_coeficientes.json`. Después se suben el JSON y el CSV con un PR.
