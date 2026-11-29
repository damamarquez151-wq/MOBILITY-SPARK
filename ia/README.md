# IA: pronóstico de retraso (nivel 3, Jesús)

Pronostica cuántos minutos tarde (+) o adelantada (−) va a pasar cada unidad en los puntos de control que todavía no se capturan.

## Cómo funciona
Es una regresión lineal (Ridge, de scikit-learn). Usa:
- **El retraso que trae la unidad** en el último punto capturado. Quien viene tarde suele seguir tarde.
- **Cuántos puntos faltan** desde ese punto.
- **El tráfico de ahorita**: el promedio del retraso de las últimas 3 unidades que pasaron por ese punto en los últimos 45 minutos.
- **La franja** (mañana o tarde) y **el punto**, porque cada punto tiene su costumbre.

Al entrenar salen unos números (coeficientes) que se guardan en `pronostico_coeficientes.json`. El servidor solo los lee y hace la suma: no necesita scikit-learn. El código que arma los datos es el mismo al entrenar y al pronosticar (`backend/app/motor/pronostico.py`).

## Qué tan bien le atina
Para medirlo de forma justa, se deja fuera un día completo, se entrena con los demás y se mide el error en ese día. Se repite con cada día.

| Situación | Lo simple | Modelo |
|---|---|---|
| La unidad ya lleva al menos una checada | 3.6 min ("sigue con el mismo retraso") | **2.8 min** |
| La unidad aún no tiene checadas | 5.9 min (promedio del punto) | **4.1 min** |

Con al menos una checada, el 69 % de los pronósticos quedan a 3 minutos o menos de lo real. Los números exactos están en `pronostico_coeficientes.json`.

**Límite:** solo hay 5 días (3 al 7 de noviembre), porque el horario cambió el 3 de noviembre. Con más días de uso del sistema, se vuelve a entrenar y mejora.

## Datos
`datos/checadas_historial.csv` sale de los Excels de Damaris del 3 al 7 de noviembre. **No trae nombres de personas**: solo fecha, sentido, eco, origen, salida, punto, hora real, hora programada y la diferencia. Los Excels originales nunca se suben al repo.

## Volver a entrenar
Desde la raíz del repo:
```
pip install -r ia/requirements.txt
python ia/entrenar_pronostico.py                    # con datos/checadas_historial.csv
python ia/entrenar_pronostico.py mi_historial.csv   # o con otro CSV de las mismas columnas
```
Esto reescribe `pronostico_coeficientes.json`. Después se suben el JSON y el CSV con un PR.
