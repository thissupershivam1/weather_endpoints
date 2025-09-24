"""
Flask backend for weather report take-home.

Endpoints:
- GET /weather-report?lat={lat}&lon={lon}
- GET /export/excel[?lat=&lon=]
- GET /export/pdf[?lat=&lon=]
"""

from flask import Flask, request, jsonify, send_file, make_response
import sqlite3
import requests
from datetime import datetime, timedelta, timezone
import io
import pandas as pd
import matplotlib
matplotlib.use('Agg')  
import matplotlib.pyplot as plt
from reportlab.pdfgen import canvas
from io import BytesIO
from reportlab.lib.pagesizes import A4

app = Flask(__name__)
DB_PATH = 'weather_data.db'

# --- Database helpers -------------------------------------------------
def init_db():
    try:
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute('''
            CREATE TABLE IF NOT EXISTS weather (
                timestamp TEXT PRIMARY KEY,
                temperature REAL,
                humidity REAL,
                lat REAL,
                lon REAL
            )
        ''')
        conn.commit()
    except Exception as e:
        print("DB initialization error:", e)
    finally:
        conn.close()

def upsert_rows(rows):
    inserted = 0
    try:
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        for ts, temp, hum, lat, lon in rows:
            try:
                cur.execute('''INSERT OR REPLACE INTO weather(timestamp, temperature, humidity, lat, lon)
                               VALUES (?, ?, ?, ?, ?)''', (ts, temp, hum, lat, lon))
                inserted += 1
            except Exception as e:
                print('DB insert error for', ts, e)
        conn.commit()
    except Exception as e:
        print("DB connection error:", e)
    finally:
        conn.close()
    return inserted

def query_last_48h(lat=None, lon=None):
    try:
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(hours=48)
        cutoff_iso = cutoff.isoformat()
        if lat and lon:
            cur.execute('''SELECT timestamp, temperature, humidity FROM weather
                           WHERE timestamp >= ? AND lat = ? AND lon = ?
                           ORDER BY timestamp ASC''', (cutoff_iso, float(lat), float(lon)))
        else:
            cur.execute('''SELECT timestamp, temperature, humidity FROM weather
                           WHERE timestamp >= ?
                           ORDER BY timestamp ASC''', (cutoff_iso,))
        rows = cur.fetchall()
        df = pd.DataFrame(rows, columns=['timestamp', 'temperature_2m', 'relative_humidity_2m'])
        if not df.empty:
            df['timestamp'] = pd.to_datetime(df['timestamp'])
        return df
    except Exception as e:
        print("DB query error:", e)
        return pd.DataFrame(columns=['timestamp', 'temperature_2m', 'relative_humidity_2m'])
    finally:
        conn.close()

# --- Open-Meteo fetch -----------------------------------------------
def fetch_open_meteo(lat, lon):
    try:
        now = datetime.now(timezone.utc)
        start_dt = now - timedelta(days=2)
        start_date = start_dt.date().isoformat()
        end_date = now.date().isoformat()
        url = (
            f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
            f"&hourly=temperature_2m,relative_humidity_2m&start_date={start_date}&end_date={end_date}&timezone=UTC"
        )
        resp = requests.get(url, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        hourly = data.get('hourly', {})
        times = hourly.get('time', [])
        temps = hourly.get('temperature_2m', [])
        hums = hourly.get('relative_humidity_2m', [])
        rows = []
        cutoff = now - timedelta(hours=48)
        for t, temp, hum in zip(times, temps, hums):
            try:
                ts = datetime.fromisoformat(t)
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
            except Exception:
                ts = datetime.strptime(t, '%Y-%m-%dT%H:%M').replace(tzinfo=timezone.utc)
            if cutoff <= ts <= now:
                rows.append((ts.isoformat(), float(temp), float(hum), float(lat), float(lon)))
        return rows
    except requests.RequestException as e:
        raise requests.HTTPError(f"Failed to fetch from Open-Meteo: {e}")
    except Exception as e:
        raise RuntimeError(f"Failed to process Open-Meteo data: {e}")

# --- Routes ------------------------------------------------------------
@app.route('/weather-report', methods=['GET'])
def weather_report():
    lat = request.args.get('lat')
    lon = request.args.get('lon')
    if not lat or not lon:
        return jsonify({'error': 'lat and lon query parameters required'}), 400
    try:
        rows = fetch_open_meteo(lat, lon)
        inserted = upsert_rows(rows)
        times = [r[0] for r in rows]
        start = min(times) if times else None
        end = max(times) if times else None
        return jsonify({'inserted': inserted, 'rows_fetched': len(rows),
                        'time_range': {'start': start, 'end': end}})
    except requests.HTTPError as e:
        return jsonify({'error': 'Open-Meteo API error', 'detail': str(e)}), 502
    except Exception as e:
        return jsonify({'error': 'Failed to fetch/process data', 'detail': str(e)}), 500

@app.route('/export/excel', methods=['GET'])
def export_excel():
    lat = request.args.get('lat')
    lon = request.args.get('lon')
    try:
        df = query_last_48h(lat, lon)
        if df.empty:
            return jsonify({'error': 'No data available for last 48 hours'}), 404

        # Convert timezone-aware datetime to naive for Excel
        df['timestamp'] = df['timestamp'].dt.tz_convert(None) if df['timestamp'].dt.tz is not None else df['timestamp']

        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='weather')
        output.seek(0)
        filename = f'weather_last48h_{datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ")}.xlsx'
        return send_file(
            output,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=filename
        )
    except Exception as e:
        return jsonify({'error': 'Failed to generate Excel', 'detail': str(e)}), 500

@app.route('/export/pdf', methods=['GET'])
def export_pdf():
    lat = request.args.get('lat')
    lon = request.args.get('lon')
    try:
        df = query_last_48h(lat, lon)
        if df.empty:
            return jsonify({'error': 'No data available for last 48 hours'}), 404

        buf = BytesIO()
        plt.figure(figsize=(10,4.5))
        plt.plot(df['timestamp'], df['temperature_2m'], label='Temperature (°C)')
        plt.plot(df['timestamp'], df['relative_humidity_2m'], label='Humidity (%)', linestyle='--')
        plt.xlabel('Time (UTC)')
        plt.legend()
        plt.tight_layout()
        plt.savefig(buf, format='PNG')
        plt.close()
        buf.seek(0)

        pdf_buf = BytesIO()
        c = canvas.Canvas(pdf_buf, pagesize=A4)
        width, height = A4

        c.setFont("Helvetica-Bold", 16)
        c.drawCentredString(width/2, height-50, "Weather Report")
        c.setFont("Helvetica", 12)
        now = datetime.now(timezone.utc)
        start = df['timestamp'].min().strftime('%Y-%m-%d %H:%M UTC')
        end = df['timestamp'].max().strftime('%Y-%m-%d %H:%M UTC')
        location = f"lat={lat}, lon={lon}" if lat and lon else "N/A"
        info_text = f"Location: {location}\nDate range: {start} — {end}\nGenerated: {now.strftime('%Y-%m-%d %H:%M UTC')}"
        c.drawString(50, height-80, info_text)

        from reportlab.lib.utils import ImageReader
        chart = ImageReader(buf)
        c.drawImage(chart, 50, height-400, width=500, height=300)

        c.showPage()
        c.save()
        pdf_buf.seek(0)

        response = make_response(pdf_buf.read())
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'attachment; filename=weather_report_{now.strftime("%Y%m%dT%H%MZ")}.pdf'
        return response
    except Exception as e:
        return jsonify({'error': 'Failed to generate PDF', 'detail': str(e)}), 500

@app.route('/')
def home():
    return """
    <h2>Weather Report API</h2>
    <p>Use the following endpoints:</p>
    <ul>
        <li>/weather-report?lat=&lon=</li>
        <li>/export/excel?lat=&lon=</li>
        <li>/export/pdf?lat=&lon=</li>
    </ul>
    """, 200

if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', port=5000, debug=True)
