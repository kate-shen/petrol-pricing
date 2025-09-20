import streamlit as st
import folium
from streamlit_folium import st_folium, folium_static
from filter_stations import filter_stations
import pandas
import datetime
import numpy as np

st.set_page_config(page_title = "Petrol Prices", layout = "wide")

crow_flies_penalty: float = 1.3

postcode = st.text_input("Postcode", value = "EH8 9YL", max_chars=8, help="Type in a UK postcode.")
filter_distance = st.number_input("Maximum distance (kilometres)", min_value = 2, max_value = 50, value = 10, help = "Maximum distance to petrol station in kilometres.")
fuel_efficiency = st.number_input("Fuel efficiency (mpg)", min_value = 10, max_value = 80, value = 48, help = "The fuel efficiency in miles per gallon of your vehicle.")
fuel_efficiency_kml = fuel_efficiency * 1.60934 / 4.54609
fueling_volume = st.number_input("Fuelling volume (l)", min_value = 5, max_value = 50, value = 30, help = "Estimated petrol refueling in this refueling trip, in litres.")

if st.button("Display", type = "primary"):
    petrol_stations = filter_stations(postcode, filter_distance)
    # Change datetimes to dates only
    for key in petrol_stations: 
        petrol_stations[key]['price_history'] = {}
        for date_entry in petrol_stations[key]['prices']: 
            date = datetime.datetime.strptime(date_entry, "%Y-%m-%d %H:%M:%S").strftime("%Y-%m-%d")
            value = petrol_stations[key]['prices'][date_entry]
            petrol_stations[key]['price_history'][date] = value
        petrol_stations[key].pop('prices')
    # Creating pandas dataframe
    df = pandas.DataFrame(petrol_stations).transpose()
    df.insert(0, 'distance', df.index)
    df = df.reset_index()
    df = df.drop('index', axis=1)
    # Fix road distance and duration units
    df['road distance'] = round(df['road distance'].astype(float) / 1000, 2)
    df['road duration'] = round(df['road duration'].astype(float) / 60, 2)
    # Cost to fuel can be calculated by multiplying fuel volume by price (£/l)
    df["cost to fuel"] = fueling_volume * df["E10 price"] / 100
    # Cost to travel can be defined as distance divided by efficiency (km/l), multiplied by the cost of fuel, then multiplied by 2 for outgoing and return
    try: 
        df["cost to travel"] = (df["road distance"] / fuel_efficiency_kml) * 2 * (df["E10 price"] / 100)
    except: 
        df["cost to travel"] = (df["distance"] * crow_flies_penalty / fuel_efficiency_kml) * 2 * (df["E10 price"] / 100)
    df["cost to travel"] = df["cost to travel"].astype(float).round(2)
    # Total cost is cost to fuel plus cost to travel
    df["total cost"] = df["cost to fuel"] + df["cost to travel"]
    # Split latitude and longitude
    df_locations = pandas.json_normalize(df["location"])
    df = df.drop("location", axis=1)
    df["latitude"] = df_locations["latitude"].astype(float)
    df["longitude"] = df_locations["longitude"].astype(float)
    # Normalise pricing entries into a column per day
    df_price_history = pandas.json_normalize(df["price_history"])
    df = df.drop("price_history", axis=1)
    df = df.join(df_price_history)
    # Create pricing graph (for E10 at the moment)
    df["price_history"] = None
    df = df.astype({'price_history': 'object'})
    for i, row in df.iterrows(): 
        row_price_list: list = []
        for single_date in (datetime.datetime.date(datetime.datetime.now()) - datetime.timedelta(13) + datetime.timedelta(n) for n in range(14)):
            try: 
                day_price = row[str(single_date) + ".E10"]
                if np.isnan(day_price): 
                    day_price = None
            except: 
                day_price = None
            row_price_list.append(day_price)
        # Iterate through price history; if no data at beginning, set to oldest datum
        counter_to_overwrite = 0
        for index, entry in enumerate(row_price_list): 
            if entry == None: 
                counter_to_overwrite += 1
                # print(f"increasing counter to overwrite to {counter_to_overwrite}")
            else: 
                for subtract_index in range(1, counter_to_overwrite + 1): 
                    entry_to_overwrite = index - subtract_index
                    # print(f"overwriting {entry_to_overwrite} entry")
                    counter_to_overwrite = 0
                    row_price_list[entry_to_overwrite] = entry
        df.at[i, 'price_history'] = row_price_list
    # Get dynamic minimum and maximum values
    minimum_current_E10_price = df["E10 price"].min()
    maximum_current_E10_price = df["E10 price"].max()
    # Create dataframe to display data
    st.dataframe(
        df, 
        hide_index = False, 
        column_order = [
            "distance", "road distance", "road duration", "brand", "address", "postcode", "E10 price", "cost to fuel", "cost to travel", "total cost", "price_history"
        ],
        column_config = {
            "distance": "Distance (km)",
            "road distance": "Road distance (km)",
            "road duration": "ETA (min)",
            "brand": "Pump operator", 
            "address": "Address", 
            "postcode": "Postcode", 
            "E10 price": "Price of E10 petrol (p/l)", 
            "cost to fuel": st.column_config.NumberColumn("Refueling (£)", format="£ %.2f"),
            "cost to travel": st.column_config.NumberColumn("Return trip (£)", format="£ %.2f"),
            "total cost": st.column_config.NumberColumn("Total (£)", format="£ %.2f"),
            "latitude": None, 
            "longitude": None, 
            "price_history": st.column_config.LineChartColumn(
                "Prices (last 14 days)", y_min = minimum_current_E10_price, y_max = maximum_current_E10_price
            ),
        },
        width = "stretch"
        )
    # Map time!
    m = folium.Map(
        location = [df.latitude.mean(), df.longitude.mean()], 
        zoom_start = 11, 
        control_scale = True
        )
    for i, row in df.iterrows(): 
        # Location pop-up info
        iframe = folium.IFrame(
            row["brand"] + "<br>" + 
            row["address"] + " " + row["postcode"] + "<br>" + 
            str(row["E10 price"]) + "p/l " + "<br>" + 
            "Total cost: £" + str(row["total cost"])
        )
        popup = folium.Popup(iframe, min_width = 300, max_width = 500)
        icon_number = folium.plugins.BeautifyIcon(
            border_color="#EA4335",
            text_color="#EA4335",
            number=i,
            inner_icon_style="margin-top:0;",
        )
        # Add to map
        folium.Marker(location=[row['latitude'], row['longitude']], popup = popup, icon=icon_number, c = row["postcode"]).add_to(m)
    # CSS style the popup data
    #CSS = "font-size: 16px;" # add more props if needed
    #m.get_root().header.add_child(
    #    folium.Element(f"<style> .leaflet-popup {{{CSS}}}</style>")
    #)
# Render map
    st_data = folium_static(m, width = '80%')