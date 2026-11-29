"""Data processing and Streamlit dashboard for the OSM Berlin assignment.

Part A workflow:
  1. Load Berlin polygons and downloaded OSM CSV files.
  2. Spatially assign each point to a postal code and district.
  3. Calculate counts and population/area-adjusted indicators.
  4. Check the quality of the original OSM data.
  5. Display Folium maps, results and the provided LLM chatbot.

IMPORTANT: OSM downloads happen in download_osm.py, never in this module.
"""

import json
import os

import folium
import geopandas as gpd
import numpy as np
import pandas as pd
import streamlit as st
from branca.colormap import LinearColormap
from folium.plugins import HeatMap, MarkerCluster
from streamlit_folium import st_folium

import core.HelperTools as ht
import core.chat as chat
from config import pdict as CFG


# =============================================================================
# 1. LOAD POLYGONS, OSM POINTS AND POPULATION
# =============================================================================

@st.cache_data

def load_areas(file, key):
    """Load PLZ/district polygon boundaries from a semicolon-separated WKT CSV."""
    df = pd.read_csv(os.path.join("datasets", file), sep=";")

    # WKT is text such as 'POLYGON ((...))'; convert it into real geometry.
    geometry = gpd.GeoSeries.from_wkt(df["geometry"])
    areas = gpd.GeoDataFrame(
        df[[key]].copy(), geometry=geometry, crs=CFG["crs_geo"]
    )

    # A postal code/district must occur only once in the result.
    return areas.dissolve(by=key).reset_index()


@st.cache_data

def load_osm_points(file):
    """Load downloaded POIs as points in geographic coordinates (EPSG:4326)."""
    # OSM files are separated by ';' (population CSV uses ',' instead).
    df = pd.read_csv(
        os.path.join("datasets", file),
        sep=";",
        dtype={"addr:postcode": "string"},  # do not lose leading zeros
    )

    # Coordinate columns must be numbers; drop unusable/missing coordinates.
    df["lat"] = pd.to_numeric(df["lat"], errors="coerce")
    df["lon"] = pd.to_numeric(df["lon"], errors="coerce")
    df = df.dropna(subset=["lat", "lon"]).reset_index(drop=True)

    # GeoPandas expects x=longitude and y=latitude (not the other way round).
    return gpd.GeoDataFrame(
        df,
        geometry=gpd.points_from_xy(df["lon"], df["lat"]),
        crs=CFG["crs_geo"],
    )


@ht.timer
def preprop_resid(dfr):
    """Keep Berlin PLZ population records and standardize their column types."""
    population = dfr[["plz", "einwohner"]].rename(
        columns={"plz": "PLZ", "einwohner": "Einwohner"}
    ).copy()

    # CSV readers may interpret PLZ as either text or numbers.
    # Numeric PLZ is compatible with the provided Berlin polygon CSV.
    population["PLZ"] = pd.to_numeric(population["PLZ"], errors="coerce")
    population["Einwohner"] = pd.to_numeric(
        population["Einwohner"], errors="coerce"
    )

    # Berlin PLZ range used by the professor's original starter code.
    population = population.loc[population["PLZ"].between(10001, 14199)]
    population = population.dropna(subset=["PLZ"])
    population["PLZ"] = population["PLZ"].astype(int)
    return population.reset_index(drop=True)


# =============================================================================
# 2. SPATIAL JOIN AND CATEGORY FILTER
# =============================================================================

def assign_area(gdf_points, gdf_areas, key):
    """Add the containing PLZ or Bezirk to each point via a spatial join.

    An unmatched point receives a missing value in the area column.
    """
    # Remove an existing value for this area key so repeated calls remain safe.
    # Other area keys (e.g. existing PLZ when joining Bezirk) are preserved.
    points = gdf_points.drop(columns=[key, "index_right"], errors="ignore")

    joined = gpd.sjoin(
        points,
        gdf_areas[[key, "geometry"]],
        how="left",             # retain points that do not match an area
        predicate="within",     # point must lie inside the polygon
    )

    # If two polygons overlap, count the original POI only once.
    joined = joined.loc[~joined.index.duplicated(keep="first")]
    return joined.drop(columns="index_right", errors="ignore")


def _split_values(series):
    """Turn an OSM tag like 'italian;pizza' into ['italian', 'pizza']."""
    return (
        series.fillna("")
        .astype(str)
        .str.split(";")
        .apply(lambda items: [item.strip() for item in items if item.strip()])
    )


def category_options(gdf, col, n=10):
    """Return the 10 most common subcategories for the sidebar menu."""

    # Some sources might not have a subcategory column.
    if not col or col not in gdf.columns:
        return []

    # Convert values such as "italian;pizza" into lists.
    values = _split_values(gdf[col])

    # Make each category a separate row.
    values = values.explode().dropna()

    # Find the most frequent categories.
    top_categories = values.value_counts().head(n)

    # Return category names as a list.
    return top_categories.index.tolist()




def filter_category(gdf, col, category):
    """Keep only places containing the selected category."""

    # All means no filtering.
    if category == "All":
        return gdf.copy()

    if not col or col not in gdf.columns:
        return gdf.iloc[0:0].copy()

    # Separate multiple categories stored in one cell.
    values = _split_values(gdf[col])

    # Check whether the selected category is present.
    mask = values.apply(lambda items: category in items)

    # Return only matching locations.
    return gdf.loc[mask].copy()



# =============================================================================
# 3. POPULATION AND INDICATORS
# =============================================================================

def residents_by_area(df_res, gdf_plz, gdf_dis, key):
    """Return residents for each PLZ or an estimated population for each district.

    District approximation: allocate each PLZ's full population to the
    district closest to that PLZ polygon's centroid. PLZ boundaries can cross
    district boundaries, so district population totals are estimates.
    """
    # Begin with ALL Berlin postal-code polygons, including those without data.
    plz_res = gdf_plz[["PLZ", "geometry"]].merge(
        df_res[["PLZ", "Einwohner"]], on="PLZ", how="left"
    )
    if key == "PLZ":
        return plz_res[["PLZ", "Einwohner"]]
    if key != "Bezirk":
        raise ValueError(f"Unsupported area unit: {key}")

    # Measure location and distance in metres, not latitude/longitude degrees.
    plz_metric = plz_res.to_crs(CFG["crs_metric"])
    dis_metric = gdf_dis.to_crs(CFG["crs_metric"])
    centres = plz_metric.copy()
    centres["geometry"] = plz_metric.geometry.centroid

    # Match each PLZ centre with the nearest Berlin district polygon.
    matched = gpd.sjoin_nearest(
        centres,
        dis_metric[["Bezirk", "geometry"]],
        how="left",
    )
    matched = matched.loc[~matched.index.duplicated(keep="first")]

    # Sum all PLZ populations assigned to each district.
    return (
        matched.groupby("Bezirk", as_index=False)["Einwohner"]
        .sum(min_count=1)
    )


def aggregate(gdf_points, gdf_areas, key, indicator, residents):
    """Count POIs per area and calculate the selected indicator.

    Output contains all areas, including areas without any POIs (count = 0).
    """
    counts = gdf_points.groupby(key).size().reset_index(name="count")

    # LEFT merge from polygons ensures zero-count areas are not lost.
    result = gdf_areas.copy().merge(counts, on=key, how="left")
    result["count"] = result["count"].fillna(0).astype(int)

    # EPSG:25833 measures area in m². Divide by 1,000,000 to get km².
    result["area_km2"] = (
        result.to_crs(CFG["crs_metric"]).geometry.area / 1_000_000
    )

    # Combine POI counts with resident counts.
    result = result.merge(
        residents[[key, "Einwohner"]], on=key, how="left"
    )

    if indicator == "Number":
        result["value"] = result["count"].astype(float)

    elif indicator == "Number per km2":
        # Avoid division by zero for an invalid/empty area polygon.
        area = result["area_km2"].replace(0, np.nan)
        result["value"] = result["count"] / area

    elif indicator == "Number per 10,000 residents":
        # Missing or very small populations must not produce misleading rates.
        pop = result["Einwohner"].where(
            result["Einwohner"] >= max(CFG["min_residents"], 1)
        )
        result["value"] = result["count"] / pop * 10_000

    else:
        raise ValueError(f"Unknown indicator: {indicator}")

    return result


# =============================================================================
# 4. DATA QUALITY CHECK
# =============================================================================

def quality_report(gdf_points, gdf_areas, subcat=None):
    """Summarize quality checks for the FULL source (before category filtering)."""
    checks = []
    total = len(gdf_points)

    def add(label, value):
        checks.append({"Check": label, "Result": value})

    def missing_values(series):
        """Find nulls, empty text and strings containing only spaces."""
        return series.isna() | series.astype("string").str.strip().eq("").fillna(False)

    add("Total objects", total)

    # Missing names and missing source-specific categories (brand, cuisine, etc.).
    missing_name = missing_values(gdf_points["name"])
    add("Share without name (%)", round(missing_name.sum() / total * 100, 2) if total else 0)

    if subcat and subcat in gdf_points.columns:
        missing_cat = missing_values(gdf_points[subcat])
        add(
            f"Share without {subcat} (%)",
            round(missing_cat.sum() / total * 100, 2) if total else 0,
        )

    # Check plausible coordinates; this is a broad bounding box, not a boundary.
    valid_coords = (
        gdf_points["lat"].between(*CFG["berlin_lat"])
        & gdf_points["lon"].between(*CFG["berlin_lon"])
    )
    add("Implausible coordinates", int((~valid_coords).sum()))

    # 'Near duplicate' = same nonempty name and distance < configured metres.
    # Skip implausible coordinates before converting to the metric CRS.
    metric = gdf_points.loc[valid_coords].to_crs(CFG["crs_metric"]).copy()
    metric["_name"] = metric["name"].astype("string").str.strip().str.lower()
    metric = metric.loc[metric["_name"].notna() & metric["_name"].ne("")]

    duplicates = 0
    for _, group in metric.groupby("_name"):
        previous_points = []
        for point in group.geometry:
            if any(
                point.distance(other) < CFG["dup_distance_m"]
                for other in previous_points
            ):
                duplicates += 1
            previous_points.append(point)
    add("Near-duplicate objects", duplicates)

    # A missing spatially assigned PLZ indicates an unmatched Berlin PLZ polygon.
    add("Objects outside Berlin PLZ areas", int(gdf_points["PLZ"].isna().sum()))

    # OSM's written addr:postcode is NOT used for the spatial assignment;
    # we only compare it with the spatial PLZ as a quality check.
    postcode = gdf_points.get("addr:postcode", pd.Series(pd.NA, index=gdf_points.index))
    postcode = postcode.astype("string").str.strip()
    spatial_plz = gdf_points["PLZ"].astype("string").str.strip()
    has_postcode = postcode.notna() & postcode.ne("")
    matching = postcode.eq(spatial_plz).fillna(False) & has_postcode
    postcode_count = int(has_postcode.sum())

    add("Share with addr:postcode (%)", round(postcode_count / total * 100, 2) if total else 0)
    add(
        "Matching postal codes (%)",
        round(matching.sum() / postcode_count * 100, 2) if postcode_count else 0,
    )

    all_areas = set(gdf_areas["PLZ"].dropna())
    occupied = set(gdf_points["PLZ"].dropna())
    add("PLZ areas without objects", len(all_areas - occupied))

    return pd.DataFrame(checks, columns=["Check", "Result"])


# =============================================================================
# 5. FOLIUM MAPS
# =============================================================================

def make_map(gdf_points, gdf_agg, maptype, key="PLZ",
             colors=("yellow", "red"), caption="Value"):
    """Create a choropleth, point-density heatmap or marker-cluster map."""
    m = folium.Map(location=[52.52, 13.40], zoom_start=10, tiles="OpenStreetMap")

    if maptype == "Choropleth":
        # Area colours represent the selected indicator (not just POI counts).
        valid = gdf_agg["value"].dropna()
        vmin = float(valid.min()) if not valid.empty else 0.0
        vmax = float(valid.max()) if not valid.empty else 1.0
        if vmin == vmax:
            vmax = vmin + 1.0  # a colour scale requires a nonzero range

        scale = LinearColormap(colors=colors, vmin=vmin, vmax=vmax, caption=caption)

        def style_function(feature):
            value = feature["properties"].get("value")
            return {
                "fillColor": "lightgrey" if value is None else scale(value),
                "color": "white",
                "weight": 1,
                "fillOpacity": 0.7,
            }

        folium.GeoJson(
            gdf_agg.to_json(),
            style_function=style_function,
            tooltip=folium.GeoJsonTooltip(
                fields=[key, "count", "value"],
                aliases=["Area:", "Objects:", f"{caption}:"],
                localize=True,
            ),
        ).add_to(m)
        scale.add_to(m)  # visible legend

    elif maptype == "Heatmap":
        # Ignore out-of-range coordinates; they are still counted in quality.
        plot_points = gdf_points.loc[
            gdf_points["lat"].between(-90, 90)
            & gdf_points["lon"].between(-180, 180)
        ]
        # Folium expects each location in [latitude, longitude] order.
        locations = plot_points[["lat", "lon"]].dropna().values.tolist()
        if locations:
            HeatMap(locations).add_to(m)

    elif maptype == "Point map (clusters)":
        # Nearby markers are combined into clickable clusters.
        cluster = MarkerCluster().add_to(m)
        plot_points = gdf_points.loc[
            gdf_points["lat"].between(-90, 90)
            & gdf_points["lon"].between(-180, 180)
        ]
        for _, point in plot_points.iterrows():
            name = point.get("name")
            if pd.isna(name) or not str(name).strip():
                name = "Unnamed location"
            folium.Marker(
                location=[point["lat"], point["lon"]],
                tooltip=str(name),
            ).add_to(cluster)

    else:
        raise ValueError(f"Unknown map type: {maptype}")

    return m


# =============================================================================
# 6. STREAMLIT DASHBOARD + PROVIDED CHATBOT
# =============================================================================

@st.cache_data(show_spinner="Loading data and assigning areas ...")
def prepare_source(label, pdict):
    """Load and join ONE full OSM source; quality is measured before filtering."""
    cfg = pdict["sources"][label]
    plz = load_areas(pdict["file_plz"], "PLZ")
    dis = load_areas(pdict["file_dis"], "Bezirk")
    pts = load_osm_points(cfg["file"])

    # Two distinct spatial joins; resulting pts contains BOTH PLZ and Bezirk.
    pts = assign_area(pts, plz, "PLZ")
    pts = assign_area(pts, dis, "Bezirk")
    quality = quality_report(pts, plz, cfg["subcat"])
    return pts, plz, dis, quality


def _download_date(pdict, label):
    """Read the download date written by download_osm.py, if available."""
    path = os.path.join("datasets", pdict["file_info"])
    if not os.path.exists(path):
        return "unknown"
    with open(path, encoding="utf-8") as f:
        return json.load(f).get(label, "unknown")


@ht.timer
def make_streamlit_app(pdict, df_residents):
    """Build the interactive Streamlit dashboard and connect the existing chatbot."""
    st.set_page_config(page_title="OpenStreetMap Berlin", layout="wide")
    st.title("OpenStreetMap Berlin: Places and Supply")

    # Menu 1: the source decides which downloaded CSV to load.
    src = st.sidebar.selectbox("Data source", list(pdict["sources"].keys()))
    cfg = pdict["sources"][src]
    if not os.path.exists(os.path.join("datasets", cfg["file"])):
        st.error(f'Missing datasets/{cfg["file"]}. Run: python download_osm.py "{src}"')
        return

    pts, plz, dis, quality = prepare_source(src, pdict)

    # Menu 2: choose the 10 most frequent cuisine/brand/etc. tags.
    subcat = cfg["subcat"]
    options = ["All"] + category_options(pts, subcat, pdict.get("top_n_category", 10))
    cat = st.sidebar.selectbox("Category filter", options, key="cat_" + src)

    # Menus 3-5: geographic unit, statistic and visualization.
    area_label = st.sidebar.selectbox("Area unit", list(pdict["areas"].keys()))
    ind = st.sidebar.selectbox("Indicator", pdict["indicators"])
    mtype = st.sidebar.selectbox("Map type", pdict["maptypes"])

    # Optional menu 6: choose choropleth colours using config.py.
    colors = ("yellow", "red")
    if mtype == "Choropleth" and pdict.get("colorscales"):
        scale_label = st.sidebar.selectbox("Colour scale", list(pdict["colorscales"].keys()))
        colors = pdict["colorscales"][scale_label]

    key = pdict["areas"][area_label]  # 'PLZ' or 'Bezirk'
    areas = plz if key == "PLZ" else dis

    # Filter category values correctly, including multi-value OSM tags.
    pts_f = filter_category(pts, subcat, cat)
    if pts_f.empty:
        st.warning("No locations found for this category.")
        return

    # IMPORTANT: prepare_source already assigned PLZ AND Bezirk.
    # DO NOT spatially join pts_f a second time (duplicate-column error).
    pop_by_area = residents_by_area(df_residents, plz, dis, key)
    agg = aggregate(pts_f, areas, key, ind, pop_by_area)

    # Render one of the three interactive Folium visualizations.
    folium_map = make_map(pts_f, agg, mtype, key=key, colors=colors, caption=ind)
    st_folium(folium_map, width=1000, height=600, returned_objects=[])

    # Key figures are displayed BELOW the map, as in the assignment brief.
    col1, col2, col3 = st.columns(3)
    col1.metric("Objects shown", len(pts_f))
    col2.metric("Areas without objects", int((agg["count"] == 0).sum()))

    ranked = agg.dropna(subset=["value"])
    if ranked.empty:
        col3.metric("Area with highest value", "N/A")
    else:
        top = ranked.loc[ranked["value"].idxmax()]
        col3.metric("Area with highest value", str(top[key]))

    st.caption(
        f'© OpenStreetMap contributors | Downloaded: {_download_date(pdict, src)}'
    )

    # Allow users to inspect/recheck the numbers shown by the map.
    with st.expander("Top 3 areas and data table"):
        table = agg[[key, "count", "area_km2", "Einwohner", "value"]].copy()
        table = table.sort_values("value", ascending=False, na_position="last")
        st.subheader("Top 3 areas")
        st.dataframe(table.head(3))
        st.subheader("All areas")
        st.dataframe(table)
        st.download_button(
            "Download CSV",
            data=table.to_csv(index=False).encode("utf-8"),
            file_name="berlin_osm_results.csv",
            mime="text/csv",
        )

    # Quality always refers to the WHOLE data source, not the category subset.
    with st.expander("Data quality (full source)"):
        st.dataframe(quality)

    # The provided chatbot receives aggregated figures and quality, NOT raw POIs.
    ctx = chat.build_context(src, cat, area_label, ind, mtype, key, pts_f, agg, quality)
    chat.render_chat(ctx, pdict)
