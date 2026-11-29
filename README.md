# Berlin OpenStreetMap Geovisualization Dashboard
## Live Demo

**[Launch the OSM Berlin Interactive Dashboard](https://osm-berlin-geovisualization-qghrtopyhqjbzomyyam9uo.streamlit.app/)**

Explore Berlin's OpenStreetMap data through interactive choropleth maps, heatmaps, and point clusters. Compare geographic areas, examine data quality, and ask questions using the AI-powered chatbot.

**Technologies:** Python · Streamlit · GeoPandas · Folium · Groq API

An interactive geospatial data analysis and visualization application built with **Python, GeoPandas, Folium, and Streamlit**.

The project analyzes OpenStreetMap (OSM) points of interest (POIs) across Berlin, Germany. It enables users to explore the distribution of public services and facilities, compare geographic areas, assess data quality, and ask questions through an AI-powered chatbot.

## Features

### 1. OpenStreetMap Data Collection

Downloads geospatial data using OSMnx for seven categories:

- Restaurants
- Cafés
- Fast-food establishments
- Pharmacies
- Supermarkets
- Playgrounds
- Electric vehicle charging stations

Downloaded data is stored locally as CSV files, avoiding repeated requests to the OpenStreetMap Overpass API.

### 2. Interactive Geospatial Visualizations

Three interactive map types are available:

**Choropleth Map:** Displays color-coded Berlin postal-code areas or districts based on selected indicators.

**Heatmap:** Visualizes the geographic concentration of points of interest.

**Point Cluster Map:** Displays individual locations and groups nearby markers to improve readability.

Maps are generated using Folium and integrated into Streamlit.

### 3. Spatial Analysis

The application uses GeoPandas spatial joins to assign OSM locations to Berlin postal-code areas (PLZ) and administrative districts (Bezirk).

Three indicators are supported:

- **Number:** Total number of locations in each area.
- **Number per km²:** Number of locations divided by geographic area.
- **Number per 10,000 residents:** Population-normalized number of locations.

Areas containing zero locations are retained in the analysis.

### 4. Data Quality Assessment

An automated quality report evaluates:

- Total number of OSM objects
- Missing names and category information
- Potential duplicate locations
- Locations outside Berlin's postal-code boundaries
- Implausible geographic coordinates
- Availability and consistency of postal-code information
- Geographic areas without recorded locations

### 5. AI-Powered Chatbot

An integrated chatbot allows users to ask natural-language questions about the selected dataset.

The application supports an OpenAI-compatible API, including **GroqCloud**, which provides free-tier access to selected language models.

The chatbot receives aggregated statistics and data-quality information to generate explanations without requiring the complete raw dataset.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Application development and data processing |
| Pandas | Data manipulation and aggregation |
| GeoPandas | Geospatial analysis and spatial joins |
| OSMnx | OpenStreetMap data collection |
| Shapely | Geometric operations |
| Folium | Interactive map generation |
| Streamlit | Web dashboard |
| Streamlit-Folium | Embedding Folium maps |
| Groq API | AI chatbot integration |

## Project Structure

```text
OSM_Berlin_starter_for_students/
├── core/
│   ├── methods.py          # Data processing, spatial analysis, maps
│   ├── chat.py             # AI chatbot functionality
│   └── HelperTools.py      # Helper utilities
│
├── datasets/               # OSM and geographic datasets
│
├── .streamlit/
│   └── secrets.toml        # Private API credentials (not committed)
│
├── main.py                 # Application entry point
├── config.py               # Application configuration
├── download_osm.py         # OSM data collection
├── requirements.txt        # Python dependencies
├── .gitignore
└── README.md
```

## Installation and Setup

### 1. Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/osm-berlin-geovisualization.git
cd osm-berlin-geovisualization
```

Replace `YOUR_USERNAME` with your GitHub username.

### 2. Create a Virtual Environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

For Windows:

```powershell
.venv\Scripts\activate
```

### 3. Install Dependencies

```bash
python -m pip install -r requirements.txt
```

### 4. Download OpenStreetMap Data

To download all configured OSM categories:

```bash
python download_osm.py
```

To download only pharmacies:

```bash
python download_osm.py Pharmacies
```

OSM data is saved in the `datasets/` directory. The supplied Berlin boundary and population datasets are also required.

### 5. Configure the AI Chatbot (Optional)

Create the file:

```text
.streamlit/secrets.toml
```

Add your Groq API key:

```toml
GROQ_API_KEY = "YOUR_GROQ_API_KEY"
```

A free Groq API key can be created at:

https://console.groq.com/keys

Use these settings in the chatbot configuration:

```text
Provider: Custom (OpenAI-compatible)
Model: openai/gpt-oss-20b
Base URL: https://api.groq.com/openai/v1
```

**Security:** Never commit your API key to GitHub. Make sure `.streamlit/secrets.toml` is listed in `.gitignore`.

### 6. Run the Application

```bash
python -m streamlit run main.py
```

Open the dashboard at:

http://localhost:8501

## How to Use the Dashboard

1. Select an OSM data source, such as Pharmacies or Restaurants.
2. Choose a subcategory or display all locations.
3. Select postal-code areas or administrative districts.
4. Choose an indicator: Number, Number per km², or Number per 10,000 residents.
5. Explore the data using the choropleth, heatmap, or point-cluster visualization.
6. View the highest-ranked areas and download aggregated results as CSV.
7. Expand the data quality report to examine data reliability.
8. Optionally, ask the chatbot questions about the selected dataset.

## Example Analysis: Pharmacies in Berlin

During development, the following results were obtained:

| Metric | Result |
|---|---:|
| Berlin postal-code areas | 190 |
| Administrative districts | 12 |
| Pharmacy locations | 673 |
| Pharmacies assigned to PLZ | 673 |
| Postal-code areas without pharmacies | 7 |
| Pharmacy records missing names | 0.45% |
| Potential near-duplicates | 1 |

These figures represent the downloaded OSM snapshot used during development and may change with newer data.

## Methodology

The analytical pipeline consists of five main stages:

1. **Data collection:** Download OSM objects and convert geometries into geographic points.
2. **Data preparation:** Load Berlin boundaries, population data, and locally stored OSM records.
3. **Spatial assignment:** Perform point-in-polygon spatial joins to assign locations to PLZ areas and districts.
4. **Indicator calculation:** Aggregate counts and normalize using geographic area or population.
5. **Visualization and interpretation:** Generate interactive maps, quality reports, and AI-assisted explanations.

Geographic area and distance calculations use a projected coordinate reference system (EPSG:25833). Geographic coordinates are represented using EPSG:4326.

## Limitations

- OpenStreetMap is community-maintained, so some locations or attributes may be missing, incomplete, or outdated.
- Proximity-based duplicate detection identifies possible duplicates but does not confirm them.
- Postal-code boundaries and address tags may not always agree.
- District population estimates use an approximation based on postal-code areas and their geographic centers.
- The number of mapped facilities does not necessarily represent their capacity, service quality, or accessibility.
- AI-generated explanations may contain inaccuracies and should be checked against the calculated results.

## Data Sources and Attribution

- **OpenStreetMap:** Geographic points of interest, © OpenStreetMap contributors.
- **Berlin geographic boundaries:** Postal-code and administrative district polygon datasets supplied with the project.
- **Population data:** Postal-code population dataset supplied with the project.

OpenStreetMap data is made available under the Open Database License (ODbL).

Website: https://www.openstreetmap.org/copyright

## Project Context

Developed as an academic geospatial analysis and visualization project, combining spatial data processing, interactive geographic visualization, data quality assessment, and an LLM-based question-answering interface.

## License

This repository is intended for educational use. Third-party datasets and libraries remain subject to their respective licenses.