# Fixtures del venue

`exchange_info_spot.json` y `exchange_info_usdm.json` son respuestas
**sinteticas** de `GET /api/v3/exchangeInfo` y `GET /fapi/v1/exchangeInfo`,
escritas a mano con la forma de la documentacion publica de Binance. No son
una foto real: los numeros no se usan para correr nada. Las usa
`tests/test_venue_instruments.py` para ejercitar `parse_exchange_info` (F2.7):
el caso bueno y, rompiendolas en memoria, campo faltante, tipo raro, filtro
ausente y respuesta vacia.

La foto real llega en el paso 31, en `config/venue/snapshots/` (DM2).
