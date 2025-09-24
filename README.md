# Weather Report Flask App

This Flask application fetches weather data for a given location and provides options to export it as **Excel** or **PDF**. It also generates charts for visualization.

---

## Features

- Fetch weather data for a given latitude and longitude (last 48 hours).  
- Export data to **Excel** (`.xlsx`) and **PDF** (`.pdf`) files.  
- Generate temperature and humidity charts.  
- Simple REST API with query parameters.  

---

## Installation

1. **Clone the repository**:

```bash
git clone <your-repo-url>
cd flask_assignment
Create a virtual environment:

bash
Copy code
python3 -m venv virtualenv
source virtualenv/bin/activate
Install dependencies:

bash
Copy code
pip install -r requirements.txt
Run the app:

bash
Copy code
python main.py
The app will run on:

cpp
Copy code
http://127.0.0.1:5000
Requirements
text
Copy code
Flask==3.1.2
pandas==2.3.2
numpy==2.3.3
matplotlib==3.10.6
fpdf2==2.7.4
openpyxl==3.1.5
requests==2.32.5
API Endpoints
1. Fetch weather report
Endpoint: /weather-report
Method: GET
Query Parameters:

lat – Latitude (required)

lon – Longitude (required)

Example:

bash
Copy code
curl "http://127.0.0.1:5000/weather-report?lat=46.948&lon=7.447"
Response:

json
Copy code
{
  "inserted": 48,
  "rows_fetched": 48,
  "time_range": {
    "start": "2025-09-22T19:00:00+00:00",
    "end": "2025-09-24T18:00:00+00:00"
  }
}
2. Export Excel
Endpoint: /export/excel
Method: GET
Query Parameters:

lat – Latitude (required)

lon – Longitude (required)

Example:

bash
Copy code
curl -o weather.xlsx "http://127.0.0.1:5000/export/excel?lat=46.948&lon=7.447"
Downloads weather.xlsx containing temperature, humidity, and timestamps.

3. Export PDF
Endpoint: /export/pdf
Method: GET
Query Parameters:

lat – Latitude (required)

lon – Longitude (required)

Example:

bash
Copy code
curl -o weather.pdf "http://127.0.0.1:5000/export/pdf?lat=46.948&lon=7.447"
Downloads a PDF containing a chart, date range, location, and generated timestamp.

PDF supports Unicode characters using built-in fonts; no external TTF font is needed.