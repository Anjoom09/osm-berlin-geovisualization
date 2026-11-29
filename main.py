"""Entry point for the Berlin OpenStreetMap Streamlit dashboard."""

import os

# Use the project folder as the working directory for relative datasets/ paths.
os.chdir(os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
from core import HelperTools as ht
from core import methods as m1
from config import pdict


@ht.timer
def main():
    """Read population data once and start the Streamlit application."""
    # IMPORTANT: population CSV uses commas, unlike the OSM and polygon CSVs.
    df_residents = pd.read_csv(
        "datasets/" + pdict["file_residents"], sep=",", decimal="."
    )
    # Standardize to the columns PLZ and Einwohner and keep Berlin records.
    df_residents = m1.preprop_resid(df_residents)
    m1.make_streamlit_app(pdict, df_residents)


if __name__ == "__main__":
    main()
