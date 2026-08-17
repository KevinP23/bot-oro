"""
Bot de alertas de trading para oro (XAUUSD) vía Telegram.

Estrategia: EMA50 / EMA200 + RSI(14) + MACD(12,26,9)
Los indicadores se calculan directamente con pandas (sin pandas_ta,
que tiene problemas de compatibilidad con versiones recientes de pandas).
Corre una sola vez por ejecución (pensado para GitHub Actions con cron).
"""

import os
import sys
import json
import requests
import yfinance as yf
import pandas as pd

# ---------- Configuración ----------
SYMBOL = "GC=F"  # Futuro de oro (Yahoo Finance). Alternativa: "XAUUSD=X"
INTERVAL = "15m"  # velas de 15 minutos
LOOKBACK = "5d"   # historial suficiente para calcular EMA200

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

STATE_FILE = "last_signal.json"  # evita mandar la misma señal repetida


def enviar_telegram(mensaje: str):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print("Falta TELEGRAM_TOKEN o TELEGRAM_CHAT_ID en variables de entorno.")
        sys.exit(1)

    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": mensaje,
        "parse_mode": "Markdown",
    }
    resp = requests.post(url, data=payload, timeout=15)
    if resp.status_code != 200:
        print(f"Error enviando a Telegram: {resp.text}")


def cargar_ultimo_estado():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    return {"ultima_senal": None}


def guardar_estado(estado):
    with open(STATE_FILE, "w") as f:
        json.dump(estado, f)


def obtener_datos():
    df = yf.download(SYMBOL, interval=INTERVAL, period=LOOKBACK, progress=False)
    if df.empty:
        raise RuntimeError("No se pudo descargar el precio del oro (yfinance devolvió vacío).")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.dropna(inplace=True)
    return df


def calcular_ema(serie: pd.Series, periodo: int) -> pd.Series:
    return serie.ewm(span=periodo, adjust=False).mean()


def calcular_rsi(serie: pd.Series, periodo: int = 14) -> pd.Series:
    delta = serie.diff()
    ganancia = delta.clip(lower=0)
    perdida = -delta.clip(upper=0)

    media_ganancia = ganancia.ewm(alpha=1 / periodo, min_periods=periodo, adjust=False).mean()
    media_perdida = perdida.ewm(alpha=1 / periodo, min_periods=periodo, adjust=False).mean()

    rs = media_ganancia / media_perdida
    rsi = 100 - (100 / (1 + rs))
    return rsi


def calcular_macd(serie: pd.Series, rapida: int = 12, lenta: int = 26, senal: int = 9):
    ema_rapida = calcular_ema(serie, rapida)
    ema_lenta = calcular_ema(serie, lenta)
    macd = ema_rapida - ema_lenta
    macd_senal = calcular_ema(macd, senal)
    return macd, macd_senal


def calcular_indicadores(df: pd.DataFrame) -> pd.DataFrame:
    df["EMA50"] = calcular_ema(df["Close"], 50)
    df["EMA200"] = calcular_ema(df["Close"], 200)
    df["RSI"] = calcular_rsi(df["Close"], 14)

    macd, macd_senal = calcular_macd(df["Close"], 12, 26, 9)
    df["MACD"] = macd
    df["MACD_SIGNAL"] = macd_senal

    df.dropna(inplace=True)
    return df


def evaluar_senal(df: pd.DataFrame) -> str | None:
    """Devuelve 'COMPRA', 'VENTA' o None según la última vela cerrada."""
    if len(df) < 2:
        return None

    actual = df.iloc[-1]
    anterior = df.iloc[-2]

    precio_cruzo_arriba_ema50 = anterior["Close"] < anterior["EMA50"] and actual["Close"] > actual["EMA50"]
    precio_cruzo_abajo_ema50 = anterior["Close"] > anterior["EMA50"] and actual["Close"] < actual["EMA50"]

    rsi_saliendo_sobreventa = anterior["RSI"] < 30 and actual["RSI"] >= 30
    rsi_cayendo_sobrecompra = anterior["RSI"] > 70 and actual["RSI"] <= 70

    macd_cruce_arriba = anterior["MACD"] < anterior["MACD_SIGNAL"] and actual["MACD"] > actual["MACD_SIGNAL"]
    macd_cruce_abajo = anterior["MACD"] > anterior["MACD_SIGNAL"] and actual["MACD"] < actual["MACD_SIGNAL"]

    puntos_compra = sum([precio_cruzo_arriba_ema50, rsi_saliendo_sobreventa, macd_cruce_arriba])
    puntos_venta = sum([precio_cruzo_abajo_ema50, rsi_cayendo_sobrecompra, macd_cruce_abajo])

    # Requiere al menos 2 de 3 condiciones para reducir señales falsas
    if puntos_compra >= 2:
        return "COMPRA"
    if puntos_venta >= 2:
        return "VENTA"
    return None


def formatear_mensaje(senal: str, df: pd.DataFrame) -> str:
    actual = df.iloc[-1]
    precio = actual["Close"]
    rsi = actual["RSI"]
    emoji = "🟢" if senal == "COMPRA" else "🔴"

    return (
        f"{emoji} *{senal} - Oro (XAUUSD)*\n\n"
        f"Precio actual: `{precio:.2f}`\n"
        f"RSI(14): `{rsi:.1f}`\n"
        f"EMA50: `{actual['EMA50']:.2f}`\n"
        f"EMA200: `{actual['EMA200']:.2f}`\n\n"
        f"_Señal técnica automática. No es asesoría financiera, decide tú._"
    )


def main():
    df = obtener_datos()
    df = calcular_indicadores(df)
    senal = evaluar_senal(df)

    estado = cargar_ultimo_estado()

    if senal is None:
        print("Sin señal en esta ejecución.")
        return

    if senal == estado.get("ultima_senal"):
        print(f"Señal repetida ({senal}), no se reenvía.")
        return

    mensaje = formatear_mensaje(senal, df)
    enviar_telegram(mensaje)
    print(f"Señal enviada: {senal}")

    estado["ultima_senal"] = senal
    guardar_estado(estado)


if __name__ == "__main__":
    main()    if senal is None:
        print("Sin señal en esta ejecución.")
        return

    if senal == estado.get("ultima_senal"):
        print(f"Señal repetida ({senal}), no se reenvía.")
        return

    mensaje = formatear_mensaje(senal, df)
    enviar_telegram(mensaje)
    print(f"Señal enviada: {senal}")

    estado["ultima_senal"] = senal
    guardar_estado(estado)


if __name__ == "__main__":
    main()
